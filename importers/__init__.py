"""Manual importers: chains fed by files the user saved from their own browser."""

from importers.base import ManualImporter

IMPORTERS: dict[str, type[ManualImporter]] = {}
