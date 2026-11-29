"""Find likely equivalent products without EAN and queue them for manual review."""

from __future__ import annotations

import re
import sqlite3
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from difflib import SequenceMatcher
from datetime import datetime

MIN_SCORE = 0.6
MAX_CANDIDATES_PER_PRODUCT = 3
QUANTITY_TOLERANCE = 0.15
# Tokens that appear in more than this many products are useless for blocking.
MAX_TOKEN_FREQUENCY = 300

_STOPWORDS = {
    "de", "del", "la", "el", "los", "las", "y", "con", "sin", "en", "al", "a", "para", "por",
    "d", "l", "i", "amb", "sense", "els", "les", "per",
    "pack", "unidad", "unidades", "ud", "uds", "bandeja", "botella", "brick", "lata", "bolsa",
    "tarro", "safata", "unitat", "x",
}
_QTY_RE = re.compile(r"\b\d+(?:[.,]\d+)?\s*(?:kg|g|gr|l|cl|ml|u|uds?)\b")


def normalize(text: str) -> list[str]:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = _QTY_RE.sub(" ", text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return [t for t in text.split() if t not in _STOPWORDS and not t.isdigit() and len(t) > 1]


def score(a: list[str], b: list[str]) -> float:
    """Blend of token Jaccard, overlap coefficient and character similarity, in [0, 1]."""
    if not a or not b:
        return 0.0
    sa, sb = set(a), set(b)
    common = len(sa & sb)
    jaccard = common / len(sa | sb)
    overlap = common / min(len(sa), len(sb))
    chars = SequenceMatcher(None, " ".join(sorted(sa)), " ".join(sorted(sb))).ratio()
    return round(0.4 * jaccard + 0.3 * overlap + 0.3 * chars, 4)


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


def find_candidates(items: list[_Item], min_score: float = MIN_SCORE) -> list[tuple[int, int, float]]:
    index: dict[str, list[int]] = defaultdict(list)
    for i, item in enumerate(items):
        for tok in set(item.tokens):
            index[tok].append(i)

    best: dict[int, list[tuple[float, int]]] = defaultdict(list)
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
                s = score(a.tokens, b.tokens)
                if s >= min_score:
                    best[key[0]].append((s, key[1]))
    pairs = []
    for a_id, cands in best.items():
        for s, b_id in sorted(cands, reverse=True)[:MAX_CANDIDATES_PER_PRODUCT]:
            pairs.append((a_id, b_id, s))
    return pairs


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
