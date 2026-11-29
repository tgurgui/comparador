"""Bon Preu (Bonpreu i Esclat) — manual import from HAR files saved by the user.

compraonline.bonpreuesclat.cat cannot be scraped (robots.txt forbids /api/ and
product pages answer 403 to our User-Agent; see bonpreu.md). The user browses the
shop in their own browser, without logging in, and exports a HAR. We keep these
JSON responses, which the page itself loaded:

- ``GET /api/webproductpagews/v<N>/product-pages?categoryId=…`` — a category page:
  the first products in full, the rest only as ids;
- ``GET /api/webproductpagews/v<N>/product-pages/search?q=…`` — a search;
- ``PUT /api/webproductpagews/v<N>/products`` — details for a batch of ids (the
  page requests them while scrolling; the body is the list of ids).

Each product carries per-user fields (basket, shopping list, "verified purchase"),
which ``sanitize`` removes before the capture is saved.

Checked against real HARs (2026-11-29, ~1,500 products: frozen food, fresh produce,
household): the unit price we compute agrees with Bon Preu's ``unitPrice``. No EAN
in these responses.

- ``CATCHWEIGHT`` items (fruit and vegetables sold by weight): ``price`` is only an
  estimate for a typical piece (0.16 € for ~125 g); what is paid is weight × €/kg,
  so the stored price is ``unitPrice`` per 1 kg.
- Items without ``packSizeDescription`` (single pieces, bunches, household goods)
  take the quantity from the name ("1 u.") or, if Bon Preu prices them ``EACH``,
  count as one unit.
- Lengths (film, foil: ``30m``) have no base unit in the schema: no unit price.
"""

from __future__ import annotations

import hashlib
import json
import re
from urllib.parse import parse_qs, urlsplit

from importers.base import ManualImporter
from scrapers.base import ScrapedProduct, ScraperError
from scrapers.units import Quantity, parse_pack_size, to_cents

API_HOST = "www.compraonline.bonpreuesclat.cat"
_PAGES_RE = re.compile(r"^/api/webproductpagews/v\d+/product-pages(/search)?/?$")
_PRODUCTS_RE = re.compile(r"^/api/webproductpagews/v\d+/products/?$")

# Per-user fields: never stored (basket contents, lists, purchase history).
PERSONAL_KEYS = frozenset(
    {"quantityInBasket", "basketLines", "isInShoppingList", "isVerifiedPurchase", "maxQuantityReached"}
)

# "4 per paquet", "4 x 1 per paquet": counted items.
_COUNT_RE = re.compile(r"^\s*(\d+)(?:\s*x\s*(\d+))?\s+per paquet\b", re.IGNORECASE)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "x"


def capture_name(url: str, method: str = "GET", request_body: str | None = None) -> str | None:
    parts = urlsplit(url)
    if parts.netloc != API_HOST:
        return None
    query = parse_qs(parts.query)
    if m := _PAGES_RE.match(parts.path):
        if m.group(1):  # search
            return f"cerca_{_slug(query.get('q', [''])[0])}"
        category = query.get("categoryId", [""])[0][:8] or "inici"  # no category: shop-wide offers
        page = query.get("pageToken", [""])[0]
        return f"cat_{category}" + (f"_{page[:8]}" if page else "")
    if _PRODUCTS_RE.match(parts.path) and method == "PUT" and request_body:
        return f"prod_{hashlib.sha1(request_body.encode('utf-8')).hexdigest()[:12]}"
    return None


def _strip_personal(value):
    if isinstance(value, dict):
        return {k: _strip_personal(v) for k, v in value.items() if k not in PERSONAL_KEYS}
    if isinstance(value, list):
        return [_strip_personal(v) for v in value]
    return value


def sanitize(body: bytes) -> bytes:
    data = _strip_personal(json.loads(body))
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _quantity(pack: str | None) -> Quantity | None:
    if pack and (m := _COUNT_RE.match(pack)):
        return Quantity("unitat", float(int(m.group(1)) * int(m.group(2) or 1)))
    return parse_pack_size(pack)


def _amount(value: object) -> str | None:
    amount = (value or {}).get("amount") if isinstance(value, dict) else None
    try:
        return amount if amount is not None and float(amount) > 0 else None
    except (TypeError, ValueError):
        return None


def _unit_name(item: dict) -> str | None:
    return (item.get("unitPrice") or {}).get("unitName")


def parse_product(item: dict) -> ScrapedProduct | None:
    sku, name = item.get("retailerProductId"), (item.get("name") or "").strip()
    pack = item.get("packSizeDescription")
    if item.get("type") == "CATCHWEIGHT" and _unit_name(item) == "PER_1KG":
        price = _amount((item.get("unitPrice") or {}).get("price"))
        quantity = Quantity("kg", 1.0)
        pack = "a pes, per kg" + (f" (peça {pack})" if pack else "")
    else:
        price = _amount(item.get("price"))
        quantity = _quantity(pack) or parse_pack_size(name)
        if quantity is None and _unit_name(item) == "EACH":
            quantity = Quantity("unitat", 1.0)
    if not sku or price is None:
        return None
    promos = [p.get("description", "").strip() for p in item.get("promotions") or []]
    path = [c for c in item.get("categoryPath") or [] if c]
    return ScrapedProduct(
        sku=str(sku),
        name=name,
        price_cents=to_cents(price),
        quantity=quantity,
        pack_size=pack,
        ean=None,  # not in the catalogue responses
        brand=item.get("brand"),
        category=" > ".join(path[-2:]) or None,
        promotion="; ".join(p for p in promos if p) or None,
    )


def parse_response(data: dict) -> list[ScrapedProduct]:
    if "productGroups" in data:  # category page or search
        items = [i for g in data["productGroups"] or [] for i in g.get("decoratedProducts") or []]
    elif "products" in data:  # batch of details
        items = data["products"] or []
    else:
        raise ScraperError("Resposta de Bon Preu sense productes")
    products, seen = [], set()
    for item in items:
        p = parse_product(item)
        if p and p.sku not in seen:
            seen.add(p.sku)
            products.append(p)
    return products


class BonpreuImporter(ManualImporter):
    code = "bonpreu"
    name = "Bon Preu (Bonpreu i Esclat)"
    postal_code_ref = "08800"
    store_ref = "botiga online (importació manual, HAR)"

    def capture_name(self, entry: dict) -> str | None:
        request = entry.get("request") or {}
        body = (request.get("postData") or {}).get("text")
        return capture_name(request.get("url") or "", request.get("method") or "GET", body)

    def sanitize(self, body: bytes) -> bytes:
        return sanitize(body)

    def parse(self, content: str) -> list[ScrapedProduct]:
        return parse_response(json.loads(content))
