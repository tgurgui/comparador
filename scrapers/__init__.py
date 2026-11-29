"""Scraper registry. One module per supermarket.

Mercadona is not here: it is a manual import (importers/mercadona.py)."""

from scrapers.aldi import AldiScraper
from scrapers.ametller import AmetllerScraper
from scrapers.base import Scraper
from scrapers.bonarea import BonareaScraper
from scrapers.bonpreu import BonpreuScraper
from scrapers.consum import ConsumScraper
from scrapers.lidl import LidlScraper

SCRAPERS: dict[str, type[Scraper]] = {
    cls.code: cls
    for cls in (
        ConsumScraper,
        AmetllerScraper,
        LidlScraper,
        AldiScraper,
        BonpreuScraper,
        BonareaScraper,
    )
}
