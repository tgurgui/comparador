from datetime import date

from db.store import ensure_supermarket, store_products
from scrapers.aldi import AldiScraper
from scrapers.ametller import AmetllerScraper
from scrapers.base import ScrapedProduct
from scrapers.units import Quantity

DAY1 = date(2026, 11, 28)
DAY2 = date(2026, 11, 29)


def product(sku="1", price=100, ean=None, name="Leche entera 1 l", extra=None):
    return ScrapedProduct(
        sku=sku, name=name, price_cents=price, quantity=Quantity("l", 1.0), pack_size="1 l",
        ean=ean, extra_prices=extra or [],
    )


def test_store_creates_product_mapping_and_price(db):
    sid = ensure_supermarket(db, AldiScraper)
    assert store_products(db, sid, DAY1, [product(price=105)], None) == 1
    row = db.execute("SELECT * FROM preus").fetchone()
    assert (row["data"], row["preu"], row["preu_unitari"], row["tipus_preu"], row["verificat"]) == (
        "2026-11-28", 105, 105, "habitual", 1)
    m = db.execute("SELECT * FROM mapping").fetchone()
    assert (m["sku"], m["nom_original"], m["verificat"]) == ("1", "Leche entera 1 l", 1)
    p = db.execute("SELECT * FROM productes").fetchone()
    assert (p["unitat_base"], p["quantitat_base"]) == ("l", 1.0)


def test_supermarket_reference_postal_code(db):
    sid = ensure_supermarket(db, AmetllerScraper)
    row = db.execute("SELECT * FROM supermercats WHERE id = ?", (sid,)).fetchone()
    assert (row["codi"], row["codi_postal_ref"]) == ("ametller", "08800")


def test_same_sku_reuses_product(db):
    sid = ensure_supermarket(db, AldiScraper)
    store_products(db, sid, DAY1, [product()], None)
    store_products(db, sid, DAY2, [product(price=110)], None)
    assert db.execute("SELECT COUNT(*) FROM productes").fetchone()[0] == 1
    assert db.execute("SELECT COUNT(*) FROM preus").fetchone()[0] == 2


def test_same_ean_in_two_chains_shares_product(db):
    a = ensure_supermarket(db, AldiScraper)
    b = ensure_supermarket(db, AmetllerScraper)
    store_products(db, a, DAY1, [product(sku="A1", ean="8410000000001")], None)
    store_products(db, b, DAY1, [product(sku="B9", ean="8410000000001", name="Llet sencera")], None)
    assert db.execute("SELECT COUNT(*) FROM productes").fetchone()[0] == 1
    assert db.execute("SELECT COUNT(DISTINCT producte_id) FROM mapping").fetchone()[0] == 1


def test_price_jump_over_50_percent_is_suspicious(db):
    sid = ensure_supermarket(db, AldiScraper)
    store_products(db, sid, DAY1, [product(price=100)], None)
    store_products(db, sid, DAY2, [product(price=151)], None)
    rows = db.execute("SELECT data, verificat FROM preus ORDER BY data").fetchall()
    assert [tuple(r) for r in rows] == [("2026-11-28", 1), ("2026-11-29", 0)]


def test_price_change_under_50_percent_is_fine(db):
    sid = ensure_supermarket(db, AldiScraper)
    store_products(db, sid, DAY1, [product(price=100)], None)
    store_products(db, sid, DAY2, [product(price=149)], None)
    assert db.execute("SELECT MIN(verificat) FROM preus").fetchone()[0] == 1


def test_loyalty_price_stored_as_separate_row(db):
    sid = ensure_supermarket(db, AmetllerScraper)
    p = product(price=240, extra=[("fidelitzacio", 189, "PRECIO CLUB")])
    assert store_products(db, sid, DAY1, [p], None) == 2
    rows = db.execute("SELECT tipus_preu, preu, oferta FROM preus ORDER BY tipus_preu").fetchall()
    assert [tuple(r) for r in rows] == [("fidelitzacio", 189, "PRECIO CLUB"), ("habitual", 240, None)]


def test_same_product_twice_same_day_is_upserted(db):
    sid = ensure_supermarket(db, AmetllerScraper)
    store_products(db, sid, DAY1, [product()], None)
    store_products(db, sid, DAY1, [product()], None)  # listed in two categories
    assert db.execute("SELECT COUNT(*) FROM preus").fetchone()[0] == 1
