"""Ametller Origen (ametllerorigen.com).

Category pages are server-rendered by a Salesforce PWA. The product list lives in
``<script id="mobify-data">`` → ``__PRELOADED_STATE__.pageProps.categorySeo``,
48 products per page (``?page=N``), with price, unit and EAN.

Note: the site's legal notice forbids "extracció … total o parcial" without
written permission while allowing private copies for personal, non-commercial
use. The user decided to enable this scraper for personal use (2026-11-29).
"""

from __future__ import annotations

import html as html_lib
import json
import logging
import re
from collections.abc import Iterator
from pathlib import Path

from scrapers.base import ScrapedProduct, Scraper, ScraperError
from scrapers.units import Quantity, convert, parse_pack_size, to_cents

log = logging.getLogger(__name__)

BASE_URL = "https://www.ametllerorigen.com"
SITEMAP_URL = f"{BASE_URL}/sitemap_4-category.xml"
MAX_PAGES_PER_CATEGORY = 100

_STATE_RE = re.compile(r'<script id="mobify-data"[^>]*>(.*?)</script>', re.S)
# Spanish pages: product names then match the other (Spanish-language) chains.
_TOP_LEVEL_RE = re.compile(r"<loc>\s*(https://www\.ametllerorigen\.com/es/[^/<\s]+)\s*</loc>")
_TAG_RE = re.compile(r"<[^>]+>")


def top_level_category_urls(sitemap_xml: str) -> list[str]:
    """Top-level Spanish category pages; each one lists all its sub-categories' products."""
    return sorted(set(_TOP_LEVEL_RE.findall(sitemap_xml)))


def category_listing(html: str) -> dict:
    m = _STATE_RE.search(html)
    if not m:
        raise ScraperError("No s'ha trobat mobify-data a la pàgina d'Ametller")
    state = json.loads(m.group(1)).get("__PRELOADED_STATE__") or {}
    listing = (state.get("pageProps") or {}).get("categorySeo")
    if not listing or not listing.get("found", True):
        raise ScraperError("La pàgina d'Ametller no conté cap llistat de categoria")
    return listing


def _clean_ean(raw: str | None) -> str | None:
    """Keep only global GTINs. Codes starting with 2 are in-store (weighted) codes."""
    if not raw:
        return None
    ean = raw.strip()
    if not ean.isdigit() or len(ean) not in (8, 12, 13, 14) or ean.startswith("2"):
        return None
    return ean


def _quantity(item: dict) -> Quantity | None:
    unit, amount = item.get("unitMeasure"), item.get("unitQuantity")
    if unit and isinstance(amount, (int, float)) and amount > 0:
        q = convert(float(amount), unit)
        if q:
            return q
    return parse_pack_size(item.get("name"))


def _promotions(item: dict) -> tuple[str | None, list[tuple[str, int, str | None]]]:
    """Promotion text for the regular price row, plus separate promotional prices.

    ``price`` is always the regular price. A promotion with ``promotionalPrice`` is
    stored as its own row: "PRECIO CLUB"/"PREU CLUB" is the loyalty-card price
    (fidelitzacio), anything else an offer. Multi-buy deals ("2x4€") have no unit
    price and are kept as text only.
    """
    texts, extra = [], []
    for promo in item.get("productPromotions") or []:
        msg = html_lib.unescape(_TAG_RE.sub("", promo.get("calloutMsg") or "")).strip() or None
        promo_price = promo.get("promotionalPrice")
        if isinstance(promo_price, (int, float)) and promo_price > 0:
            kind = "fidelitzacio" if msg and "club" in msg.lower() else "oferta"
            extra.append((kind, to_cents(promo_price), msg))
        elif msg:
            texts.append(msg)
    return ("; ".join(texts) or None), extra


def parse_products(items: list[dict], category: str | None = None) -> list[ScrapedProduct]:
    products = []
    for item in items:
        sku = item.get("productId") or item.get("id")
        price = item.get("price")
        if not sku or price is None:
            continue
        quantity = _quantity(item)
        promotion, extra_prices = _promotions(item)
        pack = None
        if item.get("unitMeasure") and item.get("unitQuantity"):
            pack = f"{item['unitQuantity']} {item['unitMeasure']}"
        products.append(
            ScrapedProduct(
                sku=str(sku),
                name=(item.get("name") or item.get("productName") or "").strip(),
                price_cents=to_cents(price),
                quantity=quantity,
                pack_size=pack,
                ean=_clean_ean(item.get("ean")),
                brand=item.get("brand"),
                category=category,
                url=item.get("slugUrl"),
                price_type="habitual",
                promotion=promotion,
                extra_prices=extra_prices,
            )
        )
    return products


class AmetllerScraper(Scraper):
    code = "ametller"
    name = "Ametller Origen"
    postal_code_ref = "08800"
    store_ref = "botiga online (preu únic)"

    def collect(self) -> Iterator[Path]:
        sitemap = self.fetch(SITEMAP_URL)
        yield self.save_capture("index_sitemap_categories", sitemap.content, ext="xml")
        urls = top_level_category_urls(sitemap.text)
        if not urls:
            raise ScraperError("El sitemap d'Ametller no conté cap categoria")
        log.info("Ametller: %d categories", len(urls))
        for url in urls:
            slug = url.rsplit("/", 1)[1]
            seen = 0
            for page in range(1, MAX_PAGES_PER_CATEGORY + 1):
                resp = self.fetch_page(url if page == 1 else f"{url}?page={page}")
                if resp is None:
                    break
                yield self.save_capture(f"cat_{slug}_p{page:03d}", resp.content)
                try:
                    listing = category_listing(resp.text)
                except (ScraperError, ValueError):
                    break  # recorded as a parser error when the capture is parsed
                n = len(listing.get("products") or [])
                seen += n
                total = listing.get("productsTotal") or 0
                if n == 0 or seen >= total:
                    break

    def parse(self, content: str) -> list[ScrapedProduct]:
        listing = category_listing(content)
        category = listing.get("name")
        if listing.get("parentName"):
            category = f"{listing['parentName']} > {category}"
        return parse_products(listing.get("products") or [], category)
