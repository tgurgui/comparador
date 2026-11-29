"""Scraper registry. One module per supermarket.

Mercadona and Bon Preu are not here: they are manual imports (importers/)."""

from scrapers.aldi import AldiScraper
from scrapers.ametller import AmetllerScraper
from scrapers.base import Scraper
from scrapers.bonarea import BonareaScraper
from scrapers.consum import ConsumScraper
from scrapers.lidl import LidlScraper

SCRAPERS: dict[str, type[Scraper]] = {
    cls.code: cls
    for cls in (
        ConsumScraper,
        AmetllerScraper,
        LidlScraper,
        AldiScraper,
        BonareaScraper,
    )
}
