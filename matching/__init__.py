"""Product matching across supermarkets.

1. EAN: identical EANs share one canonical product automatically (db/store.py).
2. No EAN: similar names with compatible formats go to a manual review queue
   (``cua_revisio``). They are never confirmed automatically.
"""
