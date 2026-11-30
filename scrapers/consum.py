"""Consum — no automated scraper.

Inspecció 2026-11-29: tienda.consum.es és una SPA d'Angular sense preus a l'HTML,
protegida per Imperva Incapsula (antibot), i el robots.txt prohibeix /api/, d'on
vénen les dades. Implementar-lo exigiria saltar-se robots.txt i l'antibot.

Els preus de Consum arriben per importació manual (fitxers HAR que desa l'usuari):
vegeu importers/consum.py.
"""
