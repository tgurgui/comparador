"""In-memory snapshot of the database for the web server.

The snapshot holds every product with its latest prices per chain and every candidate pair
(no EAN) down to ``SCORE_FLOOR``. Filtering by the user's threshold is then instant. It is
rebuilt when the database file changes (daily run, a merge from the web).

Candidates are only *shown*; nothing is merged without a manual decision.
"""

from __future__ import annotations

import os
import sqlite3
import threading
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from matching.similarity import MIN_SCORE, find_candidates, load_items, normalize

# Lowest threshold the web lets the user choose. Lower values bring mostly noise.
SCORE_FLOOR = 0.4
DEFAULT_THRESHOLD = MIN_SCORE


@dataclass
class Offer:
    """What one chain sells for a product: names as scraped and the latest verified prices."""

    market_id: int
    name: str
    format: str | None
    url: str | None
    sku: str
    ean: str | None
    verified: bool
    date: str | None = None
    price: int | None = None        # cents, lowest of habitual/oferta on the latest day
    unit_price: int | None = None   # cents per kg, l or unit
    price_type: str | None = None
    promo: str | None = None
    club_price: int | None = None   # loyalty-card price (fidelitzacio), not used to compare


@dataclass
class Product:
    id: int
    name: str
    brand: str | None
    ean: str | None
    category: str | None
    unit: str | None
    qty: float | None
    offers: dict[int, Offer] = field(default_factory=dict)
    search_key: str = ""


@dataclass
class Match:
    """A product's offer at one chain: confirmed (same product id) or probable (candidate pair)."""

    product: Product
    offer: Offer
    score: float | None  # None = confirmed (EAN or manual review)


@dataclass
class Row:
    product: Product
    matches: dict[int, Match]  # market_id -> match
    cheapest: int | None = None
    spread: float | None = None  # % between most expensive and cheapest

    @property
    def probable(self) -> bool:
        return any(m.score is not None for m in self.matches.values())


def fold(text: str) -> str:
    """Lowercase, no accents: 'Llet SEMIDESNATADA àcida' -> 'llet semidesnatada acida'."""
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c))


class Catalog:
    def __init__(self, conn: sqlite3.Connection, pairs: list[tuple[int, int, float]] | None = None):
        """``pairs``: candidate pairs from ``find_candidates`` (computed here if not given)."""
        self.markets: dict[int, sqlite3.Row] = {}
        self.products: dict[int, Product] = {}
        self.candidates: dict[int, list[tuple[float, int]]] = defaultdict(list)
        self.latest_date: str | None = None
        self._load(conn, pairs)

    def _load(self, conn: sqlite3.Connection, pairs: list[tuple[int, int, float]] | None) -> None:
        self.markets = {
            r["id"]: r
            for r in conn.execute(
                "SELECT * FROM supermercats WHERE id IN (SELECT DISTINCT supermercat_id FROM mapping) ORDER BY nom"
            )
        }
        for r in conn.execute(
            """
            SELECT p.*, m.supermercat_id, m.sku, m.nom_original, m.ean_original, m.verificat,
                   m.format_original, m.url
            FROM productes p JOIN mapping m ON m.producte_id = p.id
            """
        ):
            prod = self.products.get(r["id"])
            if prod is None:
                prod = self.products[r["id"]] = Product(
                    r["id"], r["nom_canonic"], r["marca"], r["ean"], r["categoria"],
                    r["unitat_base"], r["quantitat_base"],
                )
            prod.offers[r["supermercat_id"]] = Offer(
                r["supermercat_id"], r["nom_original"], r["format_original"], r["url"], r["sku"],
                r["ean_original"], bool(r["verificat"]),
            )
        for prod in self.products.values():
            parts = [prod.name, prod.brand or "", prod.ean or ""]
            parts += [o.name for o in prod.offers.values()]
            text = " ".join(parts)
            # Raw words plus their normalized (Catalan -> Spanish, singular) forms, so that
            # "llet" finds "leche" and "aceite" finds "oli".
            prod.search_key = fold(text) + " | " + " ".join(normalize(text))

        # Latest verified prices of each product at each chain.
        for r in conn.execute(
            """
            WITH latest AS (
                SELECT producte_id, supermercat_id, MAX(data) AS data
                FROM preus WHERE verificat = 1 GROUP BY producte_id, supermercat_id
            )
            SELECT pr.* FROM preus pr JOIN latest l USING (producte_id, supermercat_id, data)
            WHERE pr.verificat = 1
            """
        ):
            prod = self.products.get(r["producte_id"])
            offer = prod.offers.get(r["supermercat_id"]) if prod else None
            if offer is None:
                continue
            offer.date = r["data"]
            if r["tipus_preu"] == "fidelitzacio":
                offer.club_price = r["preu"]
            elif offer.price is None or r["preu"] < offer.price:
                offer.price, offer.unit_price = r["preu"], r["preu_unitari"]
                offer.price_type, offer.promo = r["tipus_preu"], r["oferta"]
        self.latest_date = conn.execute("SELECT MAX(data) FROM preus").fetchone()[0]

        rejected = {
            (r[0], r[1])
            for r in conn.execute("SELECT producte_a, producte_b FROM cua_revisio WHERE estat = 'rebutjat'")
        }
        if pairs is None:
            pairs = find_candidates(load_items(conn), SCORE_FLOOR)
        for a, b, s in pairs:
            if (min(a, b), max(a, b)) in rejected or a not in self.products or b not in self.products:
                continue
            if self.products[a].offers.keys() & self.products[b].offers.keys():
                continue  # same chain on both sides (possible after a merge)
            self.candidates[a].append((s, b))
            self.candidates[b].append((s, a))
        for lst in self.candidates.values():
            lst.sort(reverse=True)

    # --- queries -------------------------------------------------------------------------

    def row(self, product: Product, threshold: float | None) -> Row:
        """Confirmed offers plus, for each other chain, the best candidate above ``threshold``."""
        matches = {mid: Match(product, o, None) for mid, o in product.offers.items()}
        if threshold is not None:
            for s, other_id in self.candidates.get(product.id, []):
                if s < threshold:
                    break
                other = self.products[other_id]
                for mid, o in other.offers.items():
                    if mid not in matches:
                        matches[mid] = Match(other, o, s)
        row = Row(product, dict(sorted(matches.items(), key=lambda kv: self.markets[kv[0]]["nom"])))
        _rank(row)
        return row

    def search(
        self,
        query: str = "",
        threshold: float | None = DEFAULT_THRESHOLD,
        markets: set[int] | None = None,
        min_markets: int = 1,
        sort: str = "nom",
    ) -> list[Row]:
        terms = _query_terms(query)
        rows: list[Row] = []
        for prod in self.products.values():
            if terms and not all(_matches(alts, prod.search_key) for alts in terms):
                continue
            row = self.row(prod, threshold)
            if len(row.matches) < min_markets:
                continue
            if markets and not markets.issubset(row.matches):
                continue
            rows.append(row)

        if sort == "diferencia":
            rows.sort(key=lambda r: (r.spread is None, -(r.spread or 0), fold(r.product.name)))
        elif sort == "preu":
            rows.sort(key=lambda r: (_best_price(r) is None, _best_price(r) or 0, fold(r.product.name)))
        else:
            rows.sort(key=lambda r: fold(r.product.name))

        # A probable pair shows up from both sides; keep only the first row that shows it.
        shown: set[int] = set()
        result = []
        for row in rows:
            if row.product.id in shown:
                continue
            result.append(row)
            shown.update(m.product.id for m in row.matches.values() if m.score is not None)
        return result

    def pairs(self, threshold: float, query: str = "") -> list[tuple[float, Product, Product]]:
        """Candidate pairs above ``threshold``, best first: the manual review list."""
        terms = _query_terms(query)
        out = []
        for a_id, lst in self.candidates.items():
            for s, b_id in lst:
                if s < threshold:
                    break
                if a_id > b_id:
                    continue
                a, b = self.products[a_id], self.products[b_id]
                if terms and not all(_matches(alts, a.search_key + b.search_key) for alts in terms):
                    continue
                out.append((s, a, b))
        out.sort(key=lambda x: (-x[0], fold(x[1].name)))
        return out


def _query_terms(query: str) -> list[set[str]]:
    """Each query word with its normalized forms; a product must match every word (any form)."""
    return [{word, *normalize(word)} for word in fold(query).split()]


def _matches(alternatives: set[str], key: str) -> bool:
    return any(alt in key for alt in alternatives)


def _comparable(row: Row) -> dict[int, int]:
    """Price per market used to compare: unit price if every offer has one, else shelf price."""
    offers = {mid: m.offer for mid, m in row.matches.items() if m.offer.price is not None}
    if offers and all(o.unit_price for o in offers.values()):
        return {mid: o.unit_price for mid, o in offers.items()}
    return {mid: o.price for mid, o in offers.items()}


def _rank(row: Row) -> None:
    prices = _comparable(row)
    if len(prices) >= 2:
        row.cheapest = min(prices, key=prices.get)
        row.spread = round((max(prices.values()) / min(prices.values()) - 1) * 100, 1)


def _best_price(row: Row) -> int | None:
    prices = [m.offer.price for m in row.matches.values() if m.offer.price is not None]
    return min(prices) if prices else None


class CatalogCache:
    """One snapshot per version of the database file; rebuilt lazily, thread-safe.

    Candidate pairs are the slow part (seconds), so they are kept apart and recomputed only
    when the catalogue itself changes (new products after the daily run). Decisions made on
    the web reload prices and products, but reuse the pairs (``merged`` keeps them in step).
    """

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self._lock = threading.Lock()
        self._key: tuple | None = None
        self._catalog: Catalog | None = None
        self._pairs: list[tuple[int, int, float]] | None = None
        self._pairs_key: tuple | None = None

    def _file_key(self) -> tuple:
        try:
            st = os.stat(self.db_path)
            return (st.st_mtime_ns, st.st_size)
        except FileNotFoundError:
            return (0, 0)

    @staticmethod
    def _catalogue_key(conn: sqlite3.Connection) -> tuple:
        """Changes when products or their chains change (new items, merges)."""
        return tuple(conn.execute(
            "SELECT COUNT(*), TOTAL(producte_id), TOTAL(producte_id * supermercat_id), MAX(rowid) FROM mapping"
        ).fetchone())

    def get(self, conn: sqlite3.Connection) -> Catalog:
        with self._lock:
            key = self._file_key()
            if self._catalog is None or key != self._key:
                catalogue_key = self._catalogue_key(conn)
                if self._pairs is None or catalogue_key != self._pairs_key:
                    self._pairs = find_candidates(load_items(conn), SCORE_FLOOR)
                    self._pairs_key = catalogue_key
                self._catalog = Catalog(conn, self._pairs)
                self._key = key
            return self._catalog

    def merged(self, conn: sqlite3.Connection, keep: int, drop: int) -> None:
        """After merging ``drop`` into ``keep``: move its candidate pairs instead of recomputing.

        Scores stay those of the original product; the next full recompute refines them.
        """
        with self._lock:
            if self._pairs is not None:
                moved: dict[tuple[int, int], float] = {}
                for a, b, s in self._pairs:
                    a, b = (keep if a == drop else a), (keep if b == drop else b)
                    if a == b:
                        continue
                    k = (min(a, b), max(a, b))
                    moved[k] = max(s, moved.get(k, 0.0))
                self._pairs = [(a, b, s) for (a, b), s in moved.items()]
                self._pairs_key = self._catalogue_key(conn)
            self._catalog = None

    def invalidate(self) -> None:
        with self._lock:
            self._catalog = None
