"""Scraper registry. One module per supermarket.

Mercadona, Bon Preu and Consum are not here: they are manual imports (importers/)."""

from scrapers.aldi import AldiScraper
from scrapers.ametller import AmetllerScraper
from scrapers.base import Scraper
from scrapers.bonarea import BonareaScraper
from scrapers.lidl import LidlScraper

SCRAPERS: dict[str, type[Scraper]] = {
    cls.code: cls
    for cls in (
        AmetllerScraper,
        LidlScraper,
        AldiScraper,
        BonareaScraper,
    )
}
