import json
from datetime import date

import pytest

from importers.consum import ConsumImporter, capture_name
from run_daily import run_one
from scrapers.units import Quantity, unit_price_cents
from tests.conftest import fixture_text

DAY = date(2026, 11, 30)
FRESH = fixture_text("consum", "category_2812_ofertes_frescos.json")
PRODUCT = fixture_text("consum", "product_7483886.json")
UNITS = fixture_text("consum", "products_es_unitats.json")
API = "https://tienda.consum.es/api/rest/V1.0"


def parse(text):
    return {p.sku: p for p in ConsumImporter(None, None, DAY).parse(text)}


def test_product_detail():
    torro = parse(PRODUCT)["7483886"]
    assert torro.name == "Torró Praliné Sabor Crispetes Risi"
    assert torro.price_cents == 499  # centAmount is in euros
    assert torro.quantity == Quantity("kg", 0.14)
    assert torro.pack_size == "140 Gr"
    assert torro.ean == "8410223878362"
    assert torro.brand == "EL ALMENDRO"
    assert torro.category == "Torrons"
    assert torro.url.endswith("/p/torro-praline-sabor-crispetes-risi/7483886")
    assert (torro.price_type, torro.promotion, torro.extra_prices) == ("habitual", None, [])


def test_offer_price_is_a_separate_row():
    pack = parse(FRESH)["7002132"]
    assert pack.quantity == Quantity("kg", 0.18)  # 2 x 90 Gr
    assert pack.price_cents == 315
    assert pack.extra_prices == [("oferta", 279, "Ara més barat (fins 16/12/2026)")]
    assert pack.category == "Assortiments"  # not the campaign collection


def test_piece_at_approximate_price_uses_price_per_kg():
    apple = parse(FRESH)["1934884"]
    assert (apple.price_cents, apple.quantity) == (225, Quantity("kg", 1.0))  # not 0.54 € a piece
    assert apple.pack_size == "a pes, per kg (Peça preu aprox.)"
    assert apple.extra_prices[0][:2] == ("oferta", 199)


def test_sold_by_weight():
    salami = parse(FRESH)["7110976"]
    assert (salami.price_cents, salami.quantity) == (1250, Quantity("kg", 1.0))
    assert salami.pack_size == "a pes, per kg"


def test_gift_voucher_reward_is_text_only():
    tomato = parse(FRESH)["7218167"]
    assert tomato.price_cents == 220
    assert tomato.promotion == "Acumules en el teu xec regal: 0.25 €"
    assert tomato.extra_prices == []


def test_missing_size_gives_no_unit_price():
    assert parse(FRESH)["7190759"].quantity is None


def test_washes_and_counts_are_units():
    products = parse(UNITS)
    assert products["7427334"].quantity == Quantity("unitat", 33.0)  # "33 Lv": washes
    assert products["7363158"].quantity == Quantity("unitat", 20.0)  # "20 U"
    assert products["7285930"].quantity == Quantity("l", 0.38)
    assert products["113050"].quantity == Quantity("l", 0.33)  # "0,33 L"
    assert products["7363158"].name == "Café Intenso 20 Cápsulas"  # browsed in /es/


@pytest.mark.parametrize("text", [FRESH, UNITS, PRODUCT])
def test_unit_price_matches_consum_reference(text):
    """Our unit price agrees with Consum's, which is per 1 kg/L, 100 g/ml, 1 U or 1 Lv."""
    data = json.loads(text)
    products = parse(text)
    for item in data.get("products", [data]):
        p = products[item["code"]]
        if p.quantity is None:
            continue
        price_data = item["priceData"]
        per = 0.1 if price_data["unitPriceUnitType"] in ("100 ml", "100 Gr") else 1
        regular = next(x for x in price_data["prices"] if x["id"] == "PRICE")
        reference = regular["value"]["centUnitAmount"] * 100 / per
        ours = unit_price_cents(p.price_cents, p.quantity)
        assert abs(ours - reference) <= 0.01 * reference + 1 / per, p.name


def test_only_allow_listed_urls_are_kept():
    page = f"{API}/catalog/product?page=2&limit=20&offset=19&orderById=5&categories=2812&includeFilters=true"
    assert capture_name(page) == "cat_2812_o19_l20_ord5"
    assert capture_name(f"{API}/catalog/product?limit=1&categories=2812&includeFilters=true") == "cat_2812_o0_l1_ordx"
    assert capture_name(f"{API}/catalog/product?limit=20&orderById=7&groups=NOVHORNO26") == "grup_novhorno26_o0_l20_ord7"
    assert capture_name(f"{API}/catalog/product/code/7483886") == "prod_7483886"
    assert capture_name(f"{API}/catalog/group") is None
    assert capture_name(f"{API}/catalog/orders?isLogged=false") is None
    assert capture_name(f"{API}/landing/menu/list") is None
    assert capture_name("https://tienda.consum.es/site/api/V1.0/cms/static-content/publigrid") is None
    assert capture_name("https://example.com/api/rest/V1.0/catalog/product/code/1") is None


def _entry(url, body, when="2026-11-30T19:56:16.267Z", status=200):
    return {
        "startedDateTime": when,
        "request": {"url": url, "headers": [{"name": "Cookie", "value": "incap_ses_1=SECRET"}]},
        "response": {
            "status": status,
            "headers": [{"name": "Set-Cookie", "value": "visid_incap_1=SECRET"}],
            "content": {"mimeType": "application/json", "text": body},
        },
    }


def test_import_har_end_to_end(db, tmp_path):
    inbox, captures = tmp_path / "entrades", tmp_path / "captures"
    (inbox / "consum").mkdir(parents=True)
    har = inbox / "consum" / "tienda.consum.es.har"
    har.write_text(json.dumps({"log": {"entries": [
        _entry(f"{API}/catalog/product?page=1&limit=20&offset=0&orderById=5&categories=2812", FRESH),
        _entry(f"{API}/catalog/product/code/7483886", PRODUCT),
        _entry(f"{API}/catalog/product/code/7483886", ""),  # repeated request without body
        _entry(f"{API}/catalog/orders?isLogged=false", "[]"),
    ]}}), encoding="utf-8")
    assert run_one(db, ConsumImporter, None, captures, DAY, inbox_root=inbox) == "ok"

    assert not har.exists()
    saved = sorted(p.name for p in captures.rglob("*.gz"))
    assert saved == ["cat_2812_o0_l20_ord5.json.gz", "prod_7483886.json.gz"]
    assert b"SECRET" not in b"".join(p.read_bytes() for p in captures.rglob("*.gz"))
    assert db.execute("SELECT COUNT(DISTINCT producte_id) FROM preus").fetchone()[0] == 8
    kinds = dict(db.execute("SELECT tipus_preu, COUNT(*) FROM preus GROUP BY tipus_preu").fetchall())
    assert kinds == {"habitual": 8, "oferta": 6}
