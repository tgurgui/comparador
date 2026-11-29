"""Lidl — desactivat.

Inspecció 2026-11-29: el catàleg online (lidl.es/p/...) té preu i EAN al JSON-LD, però és
gairebé tot no-alimentació (bricolatge, llar...). Els aliments només surten als fullets
d'ofertes. Pendent de decidir si val la pena.
"""

from scrapers.base import DisabledScraper


class LidlScraper(DisabledScraper):
    code = "lidl"
    name = "Lidl"
    disabled_reason = (
        "pendent: la botiga online és gairebé tota no-alimentació"
    )
