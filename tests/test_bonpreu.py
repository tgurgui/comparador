import gzip
import json
from datetime import date

import pytest

from importers.bonpreu import PERSONAL_KEYS, BonpreuImporter, _quantity, capture_name, sanitize
from run_daily import run_one
from scrapers.units import Quantity, unit_price_cents
from tests.conftest import fixture_text

DAY = date(2026, 11, 29)
CATEGORY = fixture_text("bonpreu", "category_congelats.json")
BATCH = fixture_text("bonpreu", "products_batch.json")
FRESH = fixture_text("bonpreu", "products_frescos.json")
DRINKS = fixture_text("bonpreu", "products_begudes.json")
API = "https://www.compraonline.bonpreuesclat.cat/api"


def parse(text):
    return {p.sku: p for p in BonpreuImporter(None, None, DAY).parse(text)}


def test_category_page():
    products = parse(CATEGORY)
    assert set(products) == {"07967", "28679"}
    prawns = products["07967"]
    assert prawns.name == "PESCAR Gamba llagostinera N.2"
    assert prawns.brand == "PESCAR"
    assert prawns.price_cents == 2199
    assert prawns.quantity == Quantity("kg", 2.0)
    assert prawns.pack_size == "2kg"
    assert prawns.ean is None
    assert prawns.price_type == "habitual"
    assert prawns.promotion == "Lot estalvi a 21,99 euros/lot. Clica aquí"
    assert products["28679"].category == "Congelats > Pizzes i paninis"


def test_product_batch_and_counted_items():
    products = parse(BATCH)
    assert products["26126"].quantity == Quantity("kg", 0.9)  # 6 x 0.15kg
    assert products["88176"].quantity == Quantity("unitat", 4.0)  # 4 per paquet


def test_catchweight_produce_is_priced_per_kg():
    carrot = parse(FRESH)["07304"]
    # "price" (0.16 €) is only an estimate for a typical piece; the real price is per kg.
    assert (carrot.price_cents, carrot.quantity) == (125, Quantity("kg", 1.0))
    assert carrot.pack_size == "a pes, per kg (peça 70g - 180g)"
    assert carrot.promotion == "Abans 1,45€/kg"


def test_items_without_format():
    fresh = parse(FRESH)
    assert fresh["09091"].quantity == Quantity("unitat", 1.0)  # "Calçots Km0 manat", priced EACH
    assert fresh["69834"].quantity == Quantity("unitat", 1.0)  # mop
    assert fresh["20538"].quantity is None  # 30 m of film: no length unit in the schema


def test_litre_packs():
    drinks = parse(DRINKS)
    cola = drinks["58783"]
    assert (cola.price_cents, cola.quantity) == (316, Quantity("l", 2.5))  # "2 x 1.25L"
    assert cola.promotion == "Abans 3,76€"
    assert cola.category == "Refrescos > Packs de refrescos"
    assert drinks["00374"].quantity == Quantity("l", 0.33)
    assert drinks["39277"].quantity == Quantity("l", 6.0)


def test_count_formats():
    assert _quantity("4 x 1 per paquet") == Quantity("unitat", 4.0)
    assert _quantity("12 per paquet") == Quantity("unitat", 12.0)
    assert _quantity("0.5kg") == Quantity("kg", 0.5)


@pytest.mark.parametrize("text", [CATEGORY, BATCH, DRINKS])
def test_unit_price_matches_bonpreu(text):
    data = json.loads(text)
    items = data.get("products") or [i for g in data["productGroups"] for i in g["decoratedProducts"]]
    products = parse(text)
    for item in items:
        p = products[item["retailerProductId"]]
        reference = float(item["unitPrice"]["price"]["amount"]) * 100
        assert abs(unit_price_cents(p.price_cents, p.quantity) - reference) <= 0.01 * reference + 2, p.name


def test_capture_names():
    assert capture_name(f"{API}/webproductpagews/v6/product-pages?categoryId=79a52e84-e446&maxPageSize=300") == "cat_79a52e84"
    assert capture_name(f"{API}/webproductpagews/v6/product-pages?tag=web&maxPageSize=300") == "cat_inici"
    assert capture_name(f"{API}/webproductpagews/v6/product-pages?categoryId=130716f2-79&pageToken=f27c62ad-1") == "cat_130716f2_f27c62ad"
    assert capture_name(f"{API}/webproductpagews/v6/product-pages/search?q=llet%20sencera") == "cerca_llet-sencera"
    body = '["980068bd","8581e5a2"]'
    name = capture_name(f"{API}/webproductpagews/v6/products", "PUT", body)
    assert name.startswith("prod_") and name == capture_name(f"{API}/webproductpagews/v6/products", "PUT", body)
    assert capture_name(f"{API}/webproductpagews/v6/products", "GET") is None
    assert capture_name(f"{API}/cart/v1/carts/active") is None
    assert capture_name(f"{API}/webproductpagews/v1/categories?categoryDepth=4") is None
    assert capture_name("https://example.com/api/webproductpagews/v6/product-pages?categoryId=x") is None


def test_sanitize_removes_per_user_fields():
    raw = {"products": [{"retailerProductId": "1", "quantityInBasket": 3, "isVerifiedPurchase": True,
                         "basketLines": [{"x": 1}], "isInShoppingList": True, "name": "Llet"}]}
    clean = json.loads(sanitize(json.dumps(raw).encode()))
    assert clean == {"products": [{"retailerProductId": "1", "name": "Llet"}]}


def test_import_har_end_to_end(db, tmp_path):
    inbox, captures = tmp_path / "entrades", tmp_path / "captures"
    item = json.loads(CATEGORY)["productGroups"][0]["decoratedProducts"][0]
    item = {**item, "quantityInBasket": 2, "isVerifiedPurchase": True}
    entries = [
        {"startedDateTime": "2026-11-29T21:24:57Z",
         "request": {"method": "GET", "url": f"{API}/webproductpagews/v6/product-pages?categoryId=79a52e84-e446",
                     "headers": [{"name": "Cookie", "value": "global_sid=SECRET"}]},
         "response": {"status": 200, "content": {"text": json.dumps({"productGroups": [{"decoratedProducts": [item]}]})}}},
        {"startedDateTime": "2026-11-29T21:25:01Z",
         "request": {"method": "PUT", "url": f"{API}/webproductpagews/v6/products",
                     "postData": {"text": '["a","b"]'}},
         "response": {"status": 200, "content": {"text": BATCH}}},
        {"startedDateTime": "2026-11-29T21:24:57Z",
         "request": {"method": "GET", "url": f"{API}/cart/v1/carts/active"},
         "response": {"status": 200, "content": {"text": '{"cartId": "PRIVATE"}'}}},
    ]
    folder = inbox / "bonpreu"
    folder.mkdir(parents=True)
    har = folder / "bonpreu.har"
    har.write_text(json.dumps({"log": {"entries": entries}}), encoding="utf-8")

    assert run_one(db, BonpreuImporter, None, captures, DAY, inbox_root=inbox) == "ok"
    assert not har.exists()
    saved = list(captures.rglob("*.gz"))
    assert len(saved) == 2  # the cart response is discarded
    text = "".join(gzip.decompress(p.read_bytes()).decode() for p in saved)
    assert "SECRET" not in text and "PRIVATE" not in text
    assert not any(k in text for k in PERSONAL_KEYS)
    assert db.execute("SELECT COUNT(DISTINCT producte_id) FROM preus").fetchone()[0] == 3
