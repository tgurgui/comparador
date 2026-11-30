"""Find likely equivalent products without EAN and queue them for manual review."""

from __future__ import annotations

import re
import sqlite3
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from difflib import SequenceMatcher
from datetime import datetime

from matching.vocab import CA_ES, CA_STOPWORDS, PRIVATE_LABELS

MIN_SCORE = 0.6
# Best candidates kept per product and per other chain.
MAX_CANDIDATES_PER_PRODUCT = 3
QUANTITY_TOLERANCE = 0.15
# Tokens that appear in more than this many products are useless for blocking.
MAX_TOKEN_FREQUENCY = 300

_STOPWORDS = {
    "de", "del", "la", "el", "los", "las", "y", "con", "sin", "en", "al", "a", "para", "por",
    "d", "l", "i", "amb", "sense", "els", "les", "per",
    "pack", "unidad", "unidades", "ud", "uds", "bandeja", "botella", "brick", "lata", "bolsa",
    "tarro", "safata", "unitat", "x",
} | CA_STOPWORDS
_QTY_RE = re.compile(r"\b\d+(?:[.,]\d+)?\s*(?:kg|g|gr|l|cl|ml|u|uds?)\b")


def _stem(token: str) -> str:
    """Drop a final plural "s" so "galletas" and "galleta" (or "galetes") meet."""
    return token[:-1] if len(token) > 3 and token.endswith("s") else token


_VOCAB = {_stem(k): _stem(v) for k, v in CA_ES.items()}
_PRIVATE_LABEL_RE = re.compile(r"\b(?:" + "|".join(PRIVATE_LABELS) + r")\b")


def normalize(text: str) -> list[str]:
    """Comparable tokens: no accents, quantities, stopwords, private labels or plurals.

    Catalan words are translated to Spanish (``CA_ES``) so both languages share tokens.
    """
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = _QTY_RE.sub(" ", text)
    text = _PRIVATE_LABEL_RE.sub(" ", text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    tokens = []
    for t in text.split():
        if t in _STOPWORDS or t.isdigit() or len(t) <= 1:
            continue
        t = _stem(t)
        t = _VOCAB.get(t, t)
        if t:
            tokens.append(t)
    return tokens


def score(a: list[str], b: list[str], min_score: float = 0.0) -> float:
    """Blend of token Jaccard, overlap coefficient and character similarity, in [0, 1].

    Pairs that cannot reach ``min_score`` return early with a lower value (below ``min_score``).
    """
    if not a or not b:
        return 0.0
    sa, sb = set(a), set(b)
    common = len(sa & sb)
    jaccard = common / len(sa | sb)
    overlap = common / min(len(sa), len(sb))
    tokens = 0.4 * jaccard + 0.3 * overlap
    if tokens + 0.3 < min_score:
        return tokens  # below min_score whatever the characters say
    matcher = SequenceMatcher(None, " ".join(sorted(sa)), " ".join(sorted(sb)))
    if tokens + 0.3 * matcher.quick_ratio() < min_score:
        return tokens  # quick_ratio is an upper bound of ratio
    return round(tokens + 0.3 * matcher.ratio(), 4)


def product_tokens(name: str, brand: str | None) -> list[str]:
    """Name tokens without the brand: private labels differ between chains."""
    brand_tokens = set(normalize(brand)) if brand else set()
    tokens = [t for t in normalize(name) if t not in brand_tokens]
    return tokens or normalize(name)


def compatible_quantity(
    unit_a: str | None, qty_a: float | None, unit_b: str | None, qty_b: float | None
) -> bool:
    if unit_a is None or unit_b is None:
        return unit_a == unit_b
    if unit_a != unit_b:
        return False
    if not qty_a or not qty_b:
        return True
    return abs(qty_a - qty_b) / max(qty_a, qty_b) <= QUANTITY_TOLERANCE


@dataclass
class _Item:
    id: int
    tokens: list[str]
    unit: str | None
    qty: float | None
    markets: frozenset[int]


def load_items(conn: sqlite3.Connection) -> list[_Item]:
    rows = conn.execute(
        """
        SELECT p.id, p.nom_canonic, p.marca, p.unitat_base, p.quantitat_base,
               GROUP_CONCAT(DISTINCT m.supermercat_id) AS markets
        FROM productes p JOIN mapping m ON m.producte_id = p.id
        GROUP BY p.id
        """
    ).fetchall()
    return [
        _Item(
            r["id"],
            product_tokens(r["nom_canonic"], r["marca"]),
            r["unitat_base"],
            r["quantitat_base"],
            frozenset(int(x) for x in r["markets"].split(",")),
        )
        for r in rows
    ]


def find_candidates(
    items: list[_Item], min_score: float = MIN_SCORE, max_per_product: int = MAX_CANDIDATES_PER_PRODUCT
) -> list[tuple[int, int, float]]:
    index: dict[str, list[int]] = defaultdict(list)
    for i, item in enumerate(items):
        for tok in set(item.tokens):
            index[tok].append(i)

    # For each product, its candidates per other chain (a merged product counts as its set of chains).
    best: dict[tuple[int, frozenset[int]], list[tuple[float, tuple[int, int]]]] = defaultdict(list)
    seen: set[tuple[int, int]] = set()
    for tok, members in index.items():
        if len(members) > MAX_TOKEN_FREQUENCY:
            continue
        for x in range(len(members)):
            for y in range(x + 1, len(members)):
                a, b = items[members[x]], items[members[y]]
                if a.markets & b.markets:
                    continue  # same chain: never the same product
                key = (min(a.id, b.id), max(a.id, b.id))
                if key in seen:
                    continue
                seen.add(key)
                if not compatible_quantity(a.unit, a.qty, b.unit, b.qty):
                    continue
                s = score(a.tokens, b.tokens, min_score)
                if s >= min_score:
                    best[(a.id, b.markets)].append((s, key))
                    best[(b.id, a.markets)].append((s, key))
    # Keep a pair if it is among the best for either of its products at the other's chain.
    kept: dict[tuple[int, int], float] = {}
    for cands in best.values():
        for s, key in sorted(cands, reverse=True)[:max_per_product]:
            kept[key] = s
    return [(a, b, s) for (a, b), s in kept.items()]


def queue_candidates(conn: sqlite3.Connection) -> int:
    """Add new candidate pairs to ``cua_revisio``. Returns how many were added."""
    pairs = find_candidates(load_items(conn))
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    before = conn.total_changes
    conn.executemany(
        """
        INSERT OR IGNORE INTO cua_revisio (producte_a, producte_b, puntuacio, creat)
        VALUES (?, ?, ?, ?)
        """,
        [(a, b, s, now) for a, b, s in pairs],
    )
    conn.commit()
    return conn.total_changes - before
