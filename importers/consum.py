"""Consum — manual import from HAR files saved by the user.

tienda.consum.es cannot be scraped (an Angular SPA behind Imperva Incapsula, and
robots.txt forbids /api/; see consum.md). The user browses the shop in their own
browser, without logging in, and exports a HAR. We keep these JSON responses, which
the page itself loaded:

- ``GET /api/rest/V1.0/catalog/product?categories=…&offset=…`` — a page of a
  category (also ``groups=…`` for campaign groups, ``q=…`` for a search);
- ``GET /api/rest/V1.0/catalog/product/code/<code>`` — one product detail.

Both carry the same product objects, with EAN. No per-user fields were found in
them (``coupons`` is empty for an anonymous visitor), so nothing is removed.

Checked against a real HAR (2026-11-30, 135 products: fresh offers, Christmas
sweets, soups):

- ``priceData.prices[].value.centAmount`` is in **euros**, despite its name;
  ``centUnitAmount`` is the price per ``unitPriceUnitType`` ("1 Kg").
- ``PRICE`` is the regular price; ``OFFER_PRICE``, when present, the offer price
  ("Ara més barat", until ``offers[].to``).
- ``productType`` 1: packaged; the size is the end of ``description``
  ("Crema de Carxofes 300 Gr"). 2: sold by weight (``priceUnitType`` "kg"), the
  price is per kg. 3: a piece at an approximate price ("Peça preu aprox."): what is
  paid is weight × €/kg, so the stored price is ``centUnitAmount`` per 1 kg.
- Detergents give their size in washes ("33 Lv", unit price per "1 Lv"): counted
  as units, so the unit price is per wash, as Consum shows it.
- Offers with ``promotionType`` 2 ("Acumules en el teu xec regal") are a Mundo
  Consum reward, not a price: text only.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from urllib.parse import parse_qs, urlsplit

from importers.base import ManualImporter
from scrapers.base import ScrapedProduct, ScraperError
from scrapers.units import Quantity, parse_pack_size, to_cents

API_HOST = "tienda.consum.es"
_LIST_RE = re.compile(r"^/api/rest/V1\.0/catalog/product/?$")
_DETAIL_RE = re.compile(r"^/api/rest/V1\.0/catalog/product/code/(\d+)/?$")

WEIGHED_TYPES = {2, 3}
_WASHES_RE = re.compile(r"(\d+)\s*lv\b", re.IGNORECASE)
LOYALTY_PROMOTION_TYPE = 2


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "x"


def capture_name(url: str) -> str | None:
    parts = urlsplit(url)
    if parts.netloc != API_HOST:
        return None
    if m := _DETAIL_RE.match(parts.path):
        return f"prod_{m.group(1)}"
    if not _LIST_RE.match(parts.path):
        return None
    query = {k: v[0] for k, v in parse_qs(parts.query).items()}
    if query.get("categories"):
        prefix = f"cat_{_slug(query['categories'])}"
    elif query.get("groups"):
        prefix = f"grup_{_slug(query['groups'])}"
    elif query.get("q"):
        prefix = f"cerca_{_slug(query['q'])}"
    else:
        prefix = "llista"
    # The same offset with another order or page size holds other products.
    return (
        f"{prefix}_o{_slug(query.get('offset', '0'))}"
        f"_l{_slug(query.get('limit', 'x'))}_ord{_slug(query.get('orderById', 'x'))}"
    )


def _clean_ean(raw: object) -> str | None:
    """Keep only global GTINs. Codes starting with 2 are in-store (weighted) codes."""
    ean = str(raw or "").strip()
    if not ean.isdigit() or len(ean) not in (8, 12, 13, 14) or ean.startswith("2"):
        return None
    return ean


def _euros(value: object) -> float | None:
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def _prices(price_data: dict) -> dict[str, dict]:
    return {p.get("id"): p.get("value") or {} for p in price_data.get("prices") or []}


def _local_date(raw: str | None) -> str | None:
    try:
        return datetime.fromisoformat((raw or "").replace("Z", "+00:00")).astimezone().strftime("%d/%m/%Y")
    except ValueError:
        return None


def _offer_text(offers: list[dict]) -> str | None:
    for offer in offers:
        if offer.get("promotionType") != LOYALTY_PROMOTION_TYPE:
            text = (offer.get("shortDescription") or "oferta").strip()
            until = _local_date(offer.get("to"))
            return f"{text} (fins {until})" if until else text
    return None


def _loyalty_text(offers: list[dict]) -> str | None:
    texts = []
    for offer in offers:
        if offer.get("promotionType") == LOYALTY_PROMOTION_TYPE:
            amount = _euros(offer.get("amount"))
            text = (offer.get("shortDescription") or "").strip()
            texts.append(f"{text}: {amount:.2f} €" if amount else text)
    return "; ".join(t for t in texts if t) or None


def _size_text(data: dict) -> str | None:
    """The size at the end of the description: "Crema de Carxofes 300 Gr" → "300 Gr"."""
    name, description = (data.get("name") or "").strip(), (data.get("description") or "").strip()
    if description.startswith(name):
        return description[len(name):].strip(" -.") or None
    return None


def _quantity(size: str | None, name: str) -> Quantity | None:
    if size and (m := _WASHES_RE.search(size)):
        return Quantity("unitat", float(m.group(1)))
    return parse_pack_size(size) or parse_pack_size(name)


def _category(item: dict) -> str | None:
    # type 0: shop categories; type 1: campaign collections ("Ofertes en frescos").
    names = [c.get("name") for c in item.get("categories") or [] if c.get("type") == 0 and c.get("name")]
    return names[0] if names else None


def parse_product(item: dict) -> ScrapedProduct | None:
    if item.get("type") not in (None, "product"):
        return None
    data, price_data = item.get("productData") or {}, item.get("priceData") or {}
    sku, name = item.get("code"), (data.get("name") or "").strip()
    prices = _prices(price_data)
    regular, offer = prices.get("PRICE") or {}, prices.get("OFFER_PRICE") or {}
    offers = item.get("offers") or []
    if item.get("productType") in WEIGHED_TYPES:
        # Price per kg (unitPriceUnitType "1 Kg"): what is paid depends on the weight.
        quantity = parse_pack_size(price_data.get("unitPriceUnitType")) or Quantity("kg", 1.0)
        key = "centUnitAmount"
        fmt = (data.get("format") or "").strip()
        pack = "a pes, per kg" + (f" ({fmt})" if fmt else "")
    else:
        size = _size_text(data)
        quantity = _quantity(size, name)
        key, pack = "centAmount", size
    price = _euros(regular.get(key))
    if not sku or price is None:
        return None
    extra = []
    offer_price = _euros(offer.get(key))
    if offer_price and offer_price < price:
        extra.append(("oferta", to_cents(offer_price), _offer_text(offers) or "oferta"))
    brand = ((data.get("brand") or {}).get("name") or "").strip() or None
    return ScrapedProduct(
        sku=str(sku),
        name=name,
        price_cents=to_cents(price),
        quantity=quantity,
        pack_size=pack,
        ean=_clean_ean(item.get("ean")),
        brand=brand,
        category=_category(item),
        url=data.get("url"),
        price_type="habitual",
        promotion=_loyalty_text(offers),
        extra_prices=extra,
    )


def parse_response(data: dict) -> list[ScrapedProduct]:
    if isinstance(data, dict) and "products" in data:  # category page, group or search
        items = data["products"] or []
    elif isinstance(data, dict) and "priceData" in data:  # product detail
        items = [data]
    else:
        raise ScraperError("Resposta de Consum sense productes")
    products, seen = [], set()
    for item in items:
        p = parse_product(item)
        if p and p.sku not in seen:
            seen.add(p.sku)
            products.append(p)
    return products


class ConsumImporter(ManualImporter):
    code = "consum"
    name = "Consum"
    postal_code_ref = "08800"
    store_ref = "botiga online (importació manual, HAR)"

    def capture_name(self, entry: dict) -> str | None:
        return capture_name((entry.get("request") or {}).get("url") or "")

    def parse(self, content: str) -> list[ScrapedProduct]:
        return parse_response(json.loads(content))
