"""Bon Preu — desactivat.

Inspecció 2026-11-29: robots.txt prohibeix /api/ (les APIs de bonpreu.md queden fora)
i les pàgines de producte retornen 403 de CloudFront al nostre User-Agent honest.
No es falsifica el navegador. Vegeu bonpreu.md.
"""

from scrapers.base import DisabledScraper


class BonpreuScraper(DisabledScraper):
    code = "bonpreu"
    name = "Bon Preu"
    disabled_reason = (
        "robots.txt prohibeix /api/ i CloudFront retorna 403 a les pàgines de producte"
    )
