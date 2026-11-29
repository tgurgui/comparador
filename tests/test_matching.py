from datetime import date

from analysis.compare import comparison
from db.store import ensure_supermarket, store_products
from matching.review import merge
from matching.similarity import compatible_quantity, normalize, product_tokens, queue_candidates, score
from scrapers.aldi import AldiScraper
from scrapers.ametller import AmetllerScraper
from scrapers.base import ScrapedProduct
from scrapers.units import Quantity

DAY = date(2026, 11, 29)


def test_normalize_strips_accents_quantities_and_stopwords():
    assert normalize("Leche fresca entera A2 Llet Llet 1,5L") == ["leche", "fresca", "entera", "a2", "llet", "llet"]
    assert normalize("Bebida de almendras MYVAY®") == ["bebida", "almendras", "myvay"]


def test_score_orders_similarity():
    a = normalize("Leche entera MILSANI®")
    assert score(a, normalize("Leche entera Hacendado")) > score(a, normalize("Queso rallado"))


def test_brand_is_ignored():
    assert product_tokens("Leche entera MILSANI®", "MILSANI®") == ["leche", "entera"]
    assert product_tokens("Leche entera Ametller Origen 1L", "AMETLLER ORIGEN") == ["leche", "entera"]


def test_compatible_quantity():
    assert compatible_quantity("l", 1.0, "l", 1.1)
    assert not compatible_quantity("l", 1.0, "l", 1.5)
    assert not compatible_quantity("l", 1.0, "kg", 1.0)


def _setup(db):
    a = ensure_supermarket(db, AldiScraper)
    b = ensure_supermarket(db, AmetllerScraper)
    store_products(db, a, DAY, [
        ScrapedProduct("A1", "Leche entera MILSANI®", 99, Quantity("l", 1.0), brand="MILSANI®"),
        ScrapedProduct("A2", "Queso rallado MILSANI®", 150, Quantity("kg", 0.2), brand="MILSANI®"),
    ], None)
    store_products(db, b, DAY, [
        ScrapedProduct("B1", "Leche entera Ametller Origen 1L", 129, Quantity("l", 1.0), ean="8436554500000",
                       brand="AMETLLER ORIGEN"),
        ScrapedProduct("B2", "Leche entera pack", 600, Quantity("l", 6.0)),
    ], None)
    return a, b


def test_candidates_go_to_review_queue_never_auto_merged(db):
    _setup(db)
    assert queue_candidates(db) == 1
    row = db.execute("SELECT * FROM cua_revisio").fetchone()
    assert row["estat"] == "pendent"
    # Nothing merged automatically.
    assert db.execute("SELECT COUNT(DISTINCT producte_id) FROM mapping").fetchone()[0] == 4
    # Running again does not duplicate suggestions.
    assert queue_candidates(db) == 0


def test_accepting_a_match_merges_products(db):
    _setup(db)
    queue_candidates(db)
    row = db.execute("SELECT * FROM cua_revisio").fetchone()
    db.execute("UPDATE cua_revisio SET estat = 'acceptat' WHERE id = ?", (row["id"],))
    merge(db, row["producte_a"], row["producte_b"])
    table = comparison(db)
    assert len(table) == 1
    assert table.iloc[0]["mes_barat"] == "aldi"
    assert table.iloc[0]["aldi"] == 0.99
    assert table.iloc[0]["ametller"] == 1.29
    # The EAN moved to the kept product.
    assert db.execute("SELECT ean FROM productes WHERE id = ?", (row["producte_a"],)).fetchone()[0] == "8436554500000"
