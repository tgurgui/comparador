import json
from datetime import date

import pytest

from importers.mercadona import MercadonaImporter, capture_name
from run_daily import run_one
from scrapers.units import Quantity, unit_price_cents
from tests.conftest import fixture_text

DAY = date(2026, 11, 29)
WATER = fixture_text("mercadona", "category_156_agua.json")
LAMB = fixture_text("mercadona", "category_42_conejo_cordero.json")
GUM = fixture_text("mercadona", "category_95_chicles.json")
PRODUCT = fixture_text("mercadona", "product_28039.json")
FISH = fixture_text("mercadona", "category_31_pescado.json")
API = "https://tienda.mercadona.es/api"


def parse(text):
    return {p.sku: p for p in MercadonaImporter(None, None, DAY).parse(text)}


def test_category_listing():
    products = parse(WATER)
    assert set(products) == {"28039", "26992", "27350", "28185"}
    water = products["28039"]
    assert water.name == "Agua mineral grande Font Agudes"
    assert water.price_cents == 95
    assert water.quantity == Quantity("l", 8.0)
    assert water.pack_size == "Garrafa 8 l"
    assert water.category == "Agua > Agua sin gas"
    assert water.ean is None  # listings carry no EAN
    assert water.price_type == "habitual"
    assert water.promotion is None
    assert water.url.endswith("/product/28039/agua-mineral-grande-font-agudes-mineralizacion-debil-garrafa")


def test_pack_size():
    assert parse(WATER)["26992"].pack_size == "6 x 1.5 l"
    vichy = parse(WATER)["28185"]
    assert vichy.pack_size == "Pack-6 6 x 0.3 l"
    assert vichy.quantity == Quantity("l", 1.8)


def test_previous_price_even_without_price_decreased_flag():
    font_vella = parse(WATER)["27350"]
    assert font_vella.price_cents == 402
    assert font_vella.price_type == "habitual"
    assert font_vella.promotion == "abans 4.44 €"


def test_approximate_weight_is_marked():
    lamb = parse(LAMB)["21810"]
    assert lamb.pack_size == "Bandeja ~0.29 kg"
    assert lamb.quantity == Quantity("kg", 0.29)


def test_bulk_items_use_price_per_kg():
    fish = parse(FISH)
    # unit_price is the 0.2 kg portion (1.79 €); the comparable price is per kg.
    anchovy = fish["81661.1"]
    assert (anchovy.price_cents, anchovy.quantity) == (895, Quantity("kg", 1.0))
    assert anchovy.pack_size == "Granel per kg"
    # Without unit_size, unit_price is meaningless (787.05 €): it must not be used.
    assert fish["81745"].price_cents == 795


@pytest.mark.parametrize("text", [WATER, LAMB, GUM, PRODUCT, FISH])
def test_unit_price_matches_mercadona_reference(text):
    """Our own unit price agrees with Mercadona's reference price (per kg/L or per 100 g)."""
    data = json.loads(text)
    items = [data] if "price_instructions" in data else [
        i for sub in data["categories"] for i in sub["products"]]
    products = parse(text)
    for item in items:
        pi = item["price_instructions"]
        per = 10 if pi["reference_format"] == "100 g" else 1
        reference = float(pi["reference_price"]) * 100 * per
        ours = unit_price_cents(products[item["id"]].price_cents, products[item["id"]].quantity)
        assert abs(ours - reference) <= 0.01 * reference + 1, item["display_name"]


def test_product_detail_has_ean_and_brand():
    water = parse(PRODUCT)["28039"]
    assert water.ean == "8413334015015"
    assert water.brand == "Font Agudes"
    assert water.category == "Agua > Agua sin gas"  # same levels as the listing


def test_only_allow_listed_urls_are_kept():
    assert capture_name(f"{API}/categories/156/?lang=es&wh=4030") == "cat_156_wh-4030"
    assert capture_name(f"{API}/products/28039/?lang=es&wh=4030") == "prod_28039_wh-4030"
    assert capture_name(f"{API}/products/28039/xselling/?lang=es&wh=4030&exclude=") is None
    assert capture_name(f"{API}/customers/me/") is None
    assert capture_name(f"{API}/categories/?lang=es&wh=4030") is None
    assert capture_name("https://featureflags.mercadona.es/api/frontend/") is None
    assert capture_name("https://example.com/api/categories/72/") is None


def _entry(url, body, when="2026-11-28T20:15:00.000Z", status=200):
    return {
        "startedDateTime": when,
        "request": {"url": url, "headers": [{"name": "Cookie", "value": "session=SECRET"}]},
        "response": {
            "status": status,
            "headers": [{"name": "Set-Cookie", "value": "token=SECRET"}],
            "content": {"mimeType": "application/json", "text": body},
        },
    }


def write_har(inbox, entries, name="mercadona.har"):
    folder = inbox / "mercadona"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text(json.dumps({"log": {"version": "1.2", "entries": entries}}), encoding="utf-8")
    return path


def test_import_har_end_to_end(db, tmp_path):
    inbox, captures = tmp_path / "entrades", tmp_path / "captures"
    har = write_har(inbox, [
        _entry(f"{API}/categories/156/?lang=es&wh=4030", WATER),
        _entry(f"{API}/products/28039/?lang=es&wh=4030", PRODUCT),
        _entry(f"{API}/customers/me/", '{"email": "user@example.com"}'),
        _entry(f"{API}/categories/99/?lang=es&wh=4030", "error", status=500),
    ])
    assert run_one(db, MercadonaImporter, None, captures, DAY, inbox_root=inbox) == "ok"

    assert not har.exists()  # the HAR (headers, cookies) is deleted after import
    saved = sorted(p.name for p in captures.rglob("*.gz"))
    assert saved == ["cat_156_wh-4030.json.gz", "prod_28039_wh-4030.json.gz"]
    raw = b"".join(p.read_bytes() for p in captures.rglob("*.gz"))
    assert b"SECRET" not in raw and b"user@example.com" not in raw

    # Dated by when the page was loaded (local time), not by the run date.
    days = {r[0] for r in db.execute("SELECT DISTINCT data FROM preus")}
    assert days == {"2026-11-28"}
    assert db.execute("SELECT COUNT(DISTINCT producte_id) FROM preus").fetchone()[0] == 4
    ean = db.execute("SELECT p.ean FROM productes p JOIN mapping m ON m.producte_id = p.id WHERE m.sku = '28039'")
    assert ean.fetchone()[0] == "8413334015015"  # the detail page adds the EAN to the listed product


def test_empty_inbox_is_not_an_error(db, tmp_path):
    status = run_one(db, MercadonaImporter, None, tmp_path / "captures", DAY, inbox_root=tmp_path / "entrades")
    assert status == "sense_entrades"


def test_invalid_har_is_left_in_place(db, tmp_path):
    inbox = tmp_path / "entrades"
    (inbox / "mercadona").mkdir(parents=True)
    bad = inbox / "mercadona" / "trencat.har"
    bad.write_text("no és json", encoding="utf-8")
    assert run_one(db, MercadonaImporter, None, tmp_path / "captures", DAY, inbox_root=inbox) == "parcial"
    assert bad.exists()
