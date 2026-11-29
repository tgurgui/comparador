"""Bon Preu (Bonpreu i Esclat) — no automated scraper.

Inspecció 2026-11-29: el robots.txt de compraonline.bonpreuesclat.cat prohibeix
/api/, on hi ha tot el catàleg, i les pàgines de producte retornen 403 (CloudFront)
al User-Agent honest del projecte.

Els preus de Bon Preu arriben per importació manual (fitxers HAR que desa l'usuari):
vegeu importers/bonpreu.py.
"""
