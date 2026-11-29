"""Consum — desactivat.

Inspecció 2026-11-29: tienda.consum.es és una SPA sense preus a l'HTML, protegida per
Imperva Incapsula (antibot), i el robots.txt prohibeix /api/.
"""

from scrapers.base import DisabledScraper


class ConsumScraper(DisabledScraper):
    code = "consum"
    name = "Consum"
    disabled_reason = (
        "SPA protegida per Incapsula; robots.txt prohibeix /api/"
    )
