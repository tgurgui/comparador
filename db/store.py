"""Persistence helpers. Plain sqlite3, no ORM."""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterable
from datetime import date, datetime
from pathlib import Path

from scrapers.base import ScrapedProduct, Scraper
from scrapers.units import unit_price_cents

DB_DIR = Path(__file__).resolve().parent
# COMPARADOR_DB lets Docker keep the database on a host volume.
DEFAULT_DB_PATH = Path(os.environ.get("COMPARADOR_DB") or DB_DIR / "preus.db")
SCHEMA_PATH = DB_DIR / "schema.sql"

# A day-to-day change larger than this marks the price as suspicious.
ANOMALY_THRESHOLD = 0.5


def connect(path: Path | str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    return conn


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def ensure_supermarket(conn: sqlite3.Connection, scraper: type[Scraper] | Scraper) -> int:
    conn.execute(
        """
        INSERT INTO supermercats (codi, nom, codi_postal_ref, botiga_ref) VALUES (?, ?, ?, ?)
        ON CONFLICT (codi) DO UPDATE SET
            nom = excluded.nom,
            codi_postal_ref = excluded.codi_postal_ref,
            botiga_ref = excluded.botiga_ref
        """,
        (scraper.code, scraper.name, scraper.postal_code_ref, scraper.store_ref),
    )
    row = conn.execute("SELECT id FROM supermercats WHERE codi = ?", (scraper.code,)).fetchone()
    return row["id"]


def record_capture(
    conn: sqlite3.Connection,
    supermarket_id: int,
    path: Path,
    taken_at: str,
    status: str,
    error: str | None = None,
    n_products: int = 0,
) -> int:
    conn.execute(
        """
        INSERT INTO captures (supermercat_id, data, ruta, estat_parser, error, n_productes)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT (ruta) DO UPDATE SET
            data = excluded.data,
            estat_parser = excluded.estat_parser,
            error = excluded.error,
            n_productes = excluded.n_productes
        """,
        (supermarket_id, taken_at, str(path), status, error, n_products),
    )
    return conn.execute("SELECT id FROM captures WHERE ruta = ?", (str(path),)).fetchone()["id"]


def _product_for(conn: sqlite3.Connection, supermarket_id: int, p: ScrapedProduct) -> int:
    """Find or create the canonical product for a scraped item. EAN has priority."""
    row = conn.execute(
        "SELECT producte_id FROM mapping WHERE supermercat_id = ? AND sku = ?",
        (supermarket_id, p.sku),
    ).fetchone()
    if row:
        product_id = row["producte_id"]
        conn.execute(
            """
            UPDATE mapping SET nom_original = ?, ean_original = COALESCE(?, ean_original),
                format_original = ?, url = ?
            WHERE supermercat_id = ? AND sku = ?
            """,
            (p.name, p.ean, p.pack_size, p.url, supermarket_id, p.sku),
        )
        if p.ean:  # an EAN that showed up later
            conn.execute(
                """
                UPDATE productes SET ean = ?
                WHERE id = ? AND ean IS NULL
                  AND NOT EXISTS (SELECT 1 FROM productes WHERE ean = ?)
                """,
                (p.ean, product_id, p.ean),
            )
        return product_id

    product_id = None
    if p.ean:
        found = conn.execute("SELECT id FROM productes WHERE ean = ?", (p.ean,)).fetchone()
        if found:
            product_id = found["id"]
    if product_id is None:
        cur = conn.execute(
            """
            INSERT INTO productes (nom_canonic, marca, ean, categoria, unitat_base, quantitat_base)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                p.name,
                p.brand,
                p.ean,
                p.category,
                p.quantity.unit if p.quantity else None,
                p.quantity.amount if p.quantity else None,
            ),
        )
        product_id = cur.lastrowid
    conn.execute(
        """
        INSERT INTO mapping (producte_id, supermercat_id, sku, nom_original, ean_original,
                             verificat, format_original, url)
        VALUES (?, ?, ?, ?, ?, 1, ?, ?)
        """,
        (product_id, supermarket_id, p.sku, p.name, p.ean, p.pack_size, p.url),
    )
    return product_id


def _is_suspicious(
    conn: sqlite3.Connection, product_id: int, supermarket_id: int, day: str, price_type: str, price: int
) -> bool:
    """True if the price moved more than 50 % since the last verified price of the same type."""
    prev = conn.execute(
        """
        SELECT preu FROM preus
        WHERE producte_id = ? AND supermercat_id = ? AND tipus_preu = ? AND data < ? AND verificat = 1
        ORDER BY data DESC LIMIT 1
        """,
        (product_id, supermarket_id, price_type, day),
    ).fetchone()
    if not prev or prev["preu"] <= 0:
        return False
    return abs(price - prev["preu"]) / prev["preu"] > ANOMALY_THRESHOLD


def _write_price(
    conn: sqlite3.Connection,
    product_id: int,
    supermarket_id: int,
    day: str,
    price_type: str,
    price: int,
    unit_price: int | None,
    promotion: str | None,
    capture_id: int | None,
) -> None:
    suspicious = _is_suspicious(conn, product_id, supermarket_id, day, price_type, price)
    conn.execute(
        """
        INSERT INTO preus (producte_id, supermercat_id, data, preu, preu_unitari, tipus_preu,
                           oferta, font_captura, verificat)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT (producte_id, supermercat_id, data, tipus_preu) DO UPDATE SET
            preu = excluded.preu,
            preu_unitari = excluded.preu_unitari,
            oferta = excluded.oferta,
            font_captura = excluded.font_captura,
            verificat = excluded.verificat
        """,
        (
            product_id,
            supermarket_id,
            day,
            price,
            unit_price,
            price_type,
            promotion,
            capture_id,
            0 if suspicious else 1,
        ),
    )


def store_products(
    conn: sqlite3.Connection,
    supermarket_id: int,
    day: date,
    products: Iterable[ScrapedProduct],
    capture_id: int | None,
) -> int:
    """Upsert products and today's prices. Returns the number of prices written."""
    day_iso = day.isoformat()
    n = 0
    for p in products:
        product_id = _product_for(conn, supermarket_id, p)
        prices = [(p.price_type, p.price_cents, p.promotion), *p.extra_prices]
        for price_type, cents, promotion in prices:
            _write_price(
                conn,
                product_id,
                supermarket_id,
                day_iso,
                price_type,
                cents,
                unit_price_cents(cents, p.quantity),
                promotion,
                capture_id,
            )
            n += 1
    return n


def start_run(conn: sqlite3.Connection, supermarket_id: int) -> int:
    cur = conn.execute(
        "INSERT INTO execucions (supermercat_id, inici, estat) VALUES (?, ?, 'en curs')",
        (supermarket_id, now_iso()),
    )
    conn.commit()
    return cur.lastrowid


def finish_run(
    conn: sqlite3.Connection,
    run_id: int,
    status: str,
    n_captures: int,
    n_prices: int,
    error: str | None = None,
) -> None:
    conn.execute(
        """
        UPDATE execucions SET fi = ?, estat = ?, n_captures = ?, n_preus = ?, error = ?
        WHERE id = ?
        """,
        (now_iso(), status, n_captures, n_prices, error, run_id),
    )
    conn.commit()
