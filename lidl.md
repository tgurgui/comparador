# Lidl — notes del scraper

Notes específiques de Lidl. Les regles generals del projecte són a `CLAUDE.md`.

## Estat

**Pendent de decisió** (`scrapers/lidl.py` és un mòdul desactivat). Inspecció feta el 2026-11-29.

- `robots.txt` de `www.lidl.es` permet les pàgines de producte (`/p/...`) i prohibeix la cerca (`*search?q=*`), la paginació per `offset`, alguns paràmetres (`id=`, `pageId=`, `sort=`…) i `/user-api/*`.
- Les pàgines de producte són HTML amb un JSON-LD `Product` que inclou **preu i EAN** (`gtin13`). Tècnicament és fàcil.
- Problema: la botiga online és **gairebé tota no-alimentació** (bricolatge, llar, electrònica, roba). Al sitemap de productes (7.803 URLs), paraules com "leche" o "aceite" surten sobretot en electrodomèstics ("espumador de leche", "bomba de aceite").
- Els aliments del supermercat només apareixen als fullets d'ofertes setmanals.

## Abast del scraper (si s'activa)

Només **catàleg públic, de lectura**.

### Fonts

| Funció | URL | Notes |
|---|---|---|
| Índex de sitemaps | `GET https://www.lidl.es/static/sitemap.xml` | |
| Sitemap de productes | `GET https://www.lidl.es/p/export/ES/es/product_sitemap.xml.gz` | ~7.800 productes, comprimit amb gzip. |
| Pàgina de producte | `GET https://www.lidl.es/p/<slug>/p<sku>` | JSON-LD amb preu i EAN. Una petició per producte (~4,5 h al dia amb pauses de 2 s). |

### Camps útils per a la comparació

- JSON-LD `Product`: `sku`, `gtin13` (llista), `name`, `offers.price`, `offers.priceCurrency`.
- El format (mida, pes) caldria extreure'l del nom o de la descripció.

## Fora d'abast (no implementar)

- **App Lidl Plus** i qualsevol compte d'usuari (prohibit explícitament per `CLAUDE.md`).
- Cupons i preus Lidl Plus.
- `/user-api/*`, cerca i paginació amb paràmetres prohibits per robots.txt.
- Extracció de preus de les imatges o PDFs del fullet.

## Preguntes obertes

- Val la pena seguir productes de no-alimentació? Si només interessa l'alimentació, Lidl no aporta res ara mateix.
- Lidl publica el catàleg d'alimentació amb preus en alguna pàgina HTML permesa?
- Cal revisar les condicions d'ús de lidl.es abans d'activar-lo.

## Proves pendents

- [ ] Revisar les condicions d'ús de Lidl.
- [ ] Decidir si s'implementa (només no-alimentació).
- [ ] Si s'implementa: fixture amb una pàgina de producte real a `tests/fixtures/lidl/`.
