# Consum — notes del scraper

Notes específiques de Consum. Les regles generals del projecte són a `CLAUDE.md`.

## Estat

**No implementable** (`scrapers/consum.py` és un mòdul desactivat). Inspecció feta el 2026-11-29.

- `robots.txt` de `tienda.consum.es` permet les pàgines de producte (`/es/p/...`) però prohibeix `/api/`, `/labels/`, `*/s/`, `*/modal` i les rutes privades.
- La botiga és una SPA d'Angular: una pàgina de producte, per exemple `/es/p/estropajos-salvaunas/7170426`, retorna l'HTML base **sense preu** (cap `€` a la pàgina).
- La pàgina carrega `/_Incapsula_Resource`: la web està protegida per **Imperva Incapsula**, un sistema antibot. Les regles del projecte no permeten esquivar-lo.
- Les dades vénen de `/api/`, prohibit per robots.txt.

## Abast del scraper

Cap.

### Fonts revisades

| Funció | URL | Resultat |
|---|---|---|
| robots.txt | `https://tienda.consum.es/robots.txt` | `Disallow: /api/`. |
| Sitemap | `https://tienda.consum.es/sitemap.xml` | Accessible. `sitemap_product_es.xml` té ~9.500 productes (i una versió en valencià), sense preus. |
| Pàgina de producte | `https://tienda.consum.es/es/p/<slug>/<id>` | Permesa, però sense dades (SPA + Incapsula). |

### Camps útils (si algun dia fos possible)

- L'identificador numèric al final de la URL (`/7170426`) seria el SKU.

## Fora d'abast (no implementar)

- Qualsevol endpoint sota `/api/`: prohibit per robots.txt.
- Resoldre o esquivar el repte d'Incapsula (cookies `visid_incap_*`, `incap_ses_*`, scripts de petjada).
- Playwright per renderitzar la SPA: dependria de `/api/` i del repte antibot.
- Compte de client, Mundo Consum i ofertes personalitzades.

## Preguntes obertes

- Consum publica algun fullet o catàleg obert amb preus?

## Proves pendents

- [ ] Tornar a revisar el robots.txt periòdicament.
