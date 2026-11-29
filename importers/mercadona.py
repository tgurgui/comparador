"""Mercadona — manual import from HAR files saved by the user.

tienda.mercadona.es cannot be scraped (robots.txt forbids /api, the pages are an
SPA without prices; see mercadona.md). Instead the user browses the shop in their
own browser and exports a HAR. We keep only these JSON responses, which the page
itself loaded:

- ``/api/categories/<id>/`` — one category with its sub-categories and products
  (price and format, no EAN);
- ``/api/products/<id>/`` — one product detail page (adds the EAN).

Prices depend on the warehouse (``wh`` query parameter, chosen by postal code);
it is kept in the capture name.

Checked against a real HAR (2026-11-29, wh=4030, 457 products): ``price_decreased``
is always false, even when ``previous_unit_price`` holds the old price, so only
the prices are compared.
"""

from __future__ import annotations

import json
import re
from urllib.parse import parse_qs, urlsplit

from importers.base import ManualImporter
from scrapers.base import ScrapedProduct, ScraperError
from scrapers.units import Quantity, convert, parse_pack_size, to_cents

API_HOST = "tienda.mercadona.es"
_CATEGORY_RE = re.compile(r"^/api/categories/(\d+)/?$")
_PRODUCT_RE = re.compile(r"^/api/products/(\d+)/?$")


def capture_name(url: str) -> str | None:
    parts = urlsplit(url)
    if parts.netloc != API_HOST:
        return None
    wh = parse_qs(parts.query).get("wh", ["nd"])[0]
    if m := _CATEGORY_RE.match(parts.path):
        return f"cat_{m.group(1)}_wh-{wh}"
    if m := _PRODUCT_RE.match(parts.path):
        return f"prod_{m.group(1)}_wh-{wh}"
    return None


def _clean_ean(raw: object) -> str | None:
    """Keep only global GTINs. Codes starting with 2 are in-store (weighted) codes."""
    ean = str(raw or "").strip()
    if not ean.isdigit() or len(ean) not in (8, 12, 13, 14) or ean.startswith("2"):
        return None
    return ean


def _num(value: object) -> float | None:
    try:
        n = float(str(value).strip())
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def _quantity(pi: dict, name: str) -> Quantity | None:
    size, unit = _num(pi.get("unit_size")), pi.get("size_format")
    if size and unit:
        q = convert(size, unit)
        if q:
            return q
    return parse_pack_size(name)


def _pack_size(item: dict, pi: dict) -> str | None:
    unit = pi.get("size_format") or ""
    size, per_unit, units = _num(pi.get("unit_size")), _num(pi.get("pack_size")), pi.get("total_units")
    if pi.get("is_pack") and per_unit and units:
        text = f"{units} x {per_unit:g} {unit}"
    elif size:
        text = f"{size:g} {unit}"
    else:
        text = ""
    if text and pi.get("approx_size"):  # weighed items: the price is for an approximate weight
        text = f"~{text}"
    text = " ".join(t for t in (item.get("packaging"), text.strip()) if t)
    return text or None


def _bulk_product(item: dict, pi: dict, name: str) -> tuple[float, Quantity, str] | None:
    """Sold by weight (selling_method 1): the price is ``bulk_price`` per kg (or l).

    ``unit_price`` is then the price of the minimum portion (0.2 kg) or, without
    ``unit_size``, a meaningless figure (787.05 € for 7.95 €/kg), so it is not used.
    """
    price, unit = _num(pi.get("bulk_price")), pi.get("size_format")
    quantity = convert(1.0, unit) if unit else None
    if price is None or quantity is None:
        return None
    pack = " ".join(t for t in (item.get("packaging"), f"per {unit}") if t)
    return price, quantity, pack


def parse_product(item: dict, category: str | None = None) -> ScrapedProduct | None:
    pi = item.get("price_instructions") or {}
    sku = item.get("id")
    name = (item.get("display_name") or "").strip()
    promotion = None
    if pi.get("selling_method") == 1:
        bulk = _bulk_product(item, pi, name)
        if not sku or bulk is None:
            return None
        price, quantity, pack = bulk
    else:
        price = _num(pi.get("unit_price"))
        if not sku or price is None:
            return None
        quantity, pack = _quantity(pi, name), _pack_size(item, pi)
        previous = _num(pi.get("previous_unit_price"))
        if previous and previous > price:
            promotion = f"abans {previous:.2f} €"
    return ScrapedProduct(
        sku=str(sku),
        name=name,
        price_cents=to_cents(f"{price:.2f}"),
        quantity=quantity,
        pack_size=pack,
        ean=_clean_ean(item.get("ean")),
        brand=item.get("brand") or (item.get("details") or {}).get("brand"),
        category=category,
        url=item.get("share_url"),
        promotion=promotion,
    )


def _detail_category(item: dict) -> str | None:
    """The two deepest levels, as in a category listing ("Agua > Agua sin gas")."""
    names, level = [], item.get("categories") or []
    while level:
        names.append(level[0].get("name"))
        level = level[0].get("categories") or []
    return " > ".join(n for n in names[-2:] if n) or None


def parse_response(data: dict) -> list[ScrapedProduct]:
    if "price_instructions" in data:  # product detail
        p = parse_product(data, _detail_category(data))
        return [p] if p else []
    if "categories" in data:  # category listing
        products = []
        for sub in data["categories"] or []:
            category = " > ".join(n for n in (data.get("name"), sub.get("name")) if n) or None
            for item in sub.get("products") or []:
                p = parse_product(item, category)
                if p:
                    products.append(p)
        return products
    raise ScraperError("Resposta de Mercadona sense productes ni categories")


class MercadonaImporter(ManualImporter):
    code = "mercadona"
    name = "Mercadona"
    postal_code_ref = "08800"
    store_ref = "botiga online (importació manual, HAR)"

    def capture_name(self, entry: dict) -> str | None:
        return capture_name((entry.get("request") or {}).get("url") or "")

    def parse(self, content: str) -> list[ScrapedProduct]:
        return parse_response(json.loads(content))
