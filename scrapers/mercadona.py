"""Mercadona — no automated scraper.

Inspecció 2026-11-29: tienda.mercadona.es és una SPA; les pàgines /product només
contenen l'esquelet HTML (sense preu) i les dades es carreguen des de /api, que el
robots.txt prohibeix (Disallow: /api). Implementar-lo exigiria saltar-se robots.txt.

Els preus de Mercadona arriben per importació manual (fitxers HAR que desa l'usuari):
vegeu importers/mercadona.py.
"""
