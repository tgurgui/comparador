from datetime import date

from analysis.compare import comparison
from db.store import ensure_supermarket, store_products
from matching.review import merge
from matching.similarity import (
    _Item, compatible_quantity, find_candidates, normalize, product_tokens, queue_candidates, score,
)
from scrapers.aldi import AldiScraper
from scrapers.ametller import AmetllerScraper
from scrapers.base import ScrapedProduct
from scrapers.units import Quantity

DAY = date(2026, 11, 29)


def test_normalize_strips_accents_quantities_and_stopwords():
    assert normalize("Leche fresca entera A2 1,5L") == ["leche", "fresca", "entera", "a2"]
    # Plurals are stemmed on both sides.
    assert normalize("Bebida de almendras MYVAY®") == ["bebida", "almendra", "myvay"]


def test_catalan_names_meet_spanish_names():
    assert normalize("Oli d'oliva verge extra") == normalize("Aceite de oliva virgen extra")
    assert normalize("Llet sencera") == normalize("Leche entera")
    assert normalize("Galetes maria") == normalize("Galletas María")
    assert normalize("Vi negre DO Rioja") == normalize("Vino tinto DO Rioja")
    assert normalize("Refresc de cola en llauna Km0") == normalize("Refresco de cola lata")


def test_private_labels_are_ignored():
    # Mercadona's data has no brand field, so its own labels are removed from the name.
    assert normalize("Pan de molde integral Hacendado") == ["pan", "molde", "integral"]
    assert normalize("Gel de ducha Bosque Verde") == normalize("Gel de ducha")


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


def test_candidate_limit_is_per_other_chain():
    tokens = normalize("Leche entera")
    a = _Item(1, tokens, "l", 1.0, frozenset({1}))
    # Four near-identical products at chain 2 and a weaker one at chain 3.
    others = [_Item(10 + i, tokens, "l", 1.0, frozenset({2})) for i in range(4)]
    weaker = _Item(20, normalize("Leche entera fresca"), "l", 1.0, frozenset({3}))
    pairs = find_candidates([a, *others, weaker], 0.5, max_per_product=3)
    partners = {b for x, b, _ in pairs if x == 1}
    # Chain 3 is not crowded out by chain 2. (All four of chain 2 stay: for each of them,
    # product 1 is the best partner at chain 1.)
    assert 20 in partners
