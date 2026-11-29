"""Scraper registry. One module per supermarket."""

from scrapers.aldi import AldiScraper
from scrapers.ametller import AmetllerScraper
from scrapers.base import Scraper
from scrapers.bonarea import BonareaScraper
from scrapers.bonpreu import BonpreuScraper
from scrapers.consum import ConsumScraper
from scrapers.lidl import LidlScraper
from scrapers.mercadona import MercadonaScraper

SCRAPERS: dict[str, type[Scraper]] = {
    cls.code: cls
    for cls in (
        MercadonaScraper,
        ConsumScraper,
        AmetllerScraper,
        LidlScraper,
        AldiScraper,
        BonpreuScraper,
        BonareaScraper,
    )
}
