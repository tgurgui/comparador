"""Mercadona — desactivat.

Inspecció 2026-11-29: tienda.mercadona.es és una SPA; les pàgines /product només
contenen l'esquelet HTML (sense preu) i les dades es carreguen des de /api, que el
robots.txt prohibeix (Disallow: /api). Implementar-lo exigiria saltar-se robots.txt.
"""

from scrapers.base import DisabledScraper


class MercadonaScraper(DisabledScraper):
    code = "mercadona"
    name = "Mercadona"
    disabled_reason = (
        "robots.txt prohibeix /api i les pàgines de producte no inclouen preus"
    )
