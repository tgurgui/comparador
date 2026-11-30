"""Manual importers: chains fed by files the user saved from their own browser."""

from importers.base import ManualImporter
from importers.bonpreu import BonpreuImporter
from importers.consum import ConsumImporter
from importers.mercadona import MercadonaImporter

IMPORTERS: dict[str, type[ManualImporter]] = {cls.code: cls for cls in (MercadonaImporter, BonpreuImporter, ConsumImporter)}
