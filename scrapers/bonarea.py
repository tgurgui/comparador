"""BonÀrea — desactivat.

Inspecció 2026-11-29: bonarea-online.com no té robots.txt (404). La botiga és una
aplicació ASP.NET amb JavaScript que demana codi postal abans de mostrar el catàleg.
Pendent d'inspecció detallada (codi postal 08800, sense compte d'usuari).
"""

from scrapers.base import DisabledScraper


class BonareaScraper(DisabledScraper):
    code = "bonarea"
    name = "BonÀrea"
    disabled_reason = (
        "pendent d'inspecció: el catàleg demana codi postal i JavaScript"
    )
