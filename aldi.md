# Aldi — notes del scraper

Notes específiques d'Aldi. Les regles generals del projecte són a `CLAUDE.md`.

## Estat

**Actiu** (`scrapers/aldi.py`). Inspecció feta el 2026-11-29.

- `robots.txt` de `www.aldi.es` només prohibeix pàgines regionals (`/can/`, `/bal/`), `/mds/` i URLs amb filtres (`/*?*filters`). Les pàgines de categoria i de producte estan permeses.
- Les pàgines es generen al servidor (Next.js): els productes i preus ja vénen a l'HTML. No cal JavaScript ni Playwright.
- No cal cap cookie ni sessió.

## Abast del scraper

Només **catàleg públic, de lectura**: pàgines de categoria finals ("fulles") llistades al sitemap.

### Fonts

| Funció | URL | Notes |
|---|---|---|
| Sitemap de pàgines | `GET https://www.aldi.es/sitemaps/.aldi-nord-sitemap-pages.xml` | 172 URLs sota `/productos/`. Es desa com a `index_sitemap_pages.xml.gz`. |
| Categoria final | `GET https://www.aldi.es/productos/<seccio>/<subcategoria>.html` | Fins a 1000 productes per pàgina (`hitsPerPage: 1000`). |
| Sitemap de productes | `https://www.aldi.es/sitemaps/.aldi-nord-sitemap-products.xml` | ~3.100 productes. No es fa servir: les categories ja contenen els preus. |

- Les categories de primer nivell (`/productos/despensa.html`) **no** contenen productes; només les fulles. El scraper descarta les URLs que tenen subcategories.
- Se salta la secció `marcas` (repeteix productes d'altres categories). Total: ~134 peticions diàries, ~5 minuts amb les pauses.
- Si una categoria tingués més d'una pàgina (`nbPages > 1`), es registra com a avís a `execucions.error`; ara mateix no passa.

### On són les dades

`<script id="__NEXT_DATA__">` → `props.pageProps.algoliaState.initialResults.<índex>.results[0].hits[]`

L'índex conté la regió: `..._es_es_pen_...` (`pen` = península).

### Camps útils per a la comparació

- `objectID`: SKU (es guarda a `mapping.sku`).
- `name` i `brandName`: el nom guardat és `"<name> <brandName>"`; la marca també va a `productes.marca`.
- `salesUnit`: format en text (`1 l unidad`, `340 g unidad`, `pack de 6 x 200 ml`). Es normalitza amb `scrapers/units.py`.
- `currentPrice.priceValue`: preu en euros. `validFrom` / `validUntil`: segons Unix.
- `hierarchicalCategories.lvlN`: categoria (`Lácteos y huevos > Leche y bebidas vegetales`).
- `productSlug`: per construir l'URL `https://www.aldi.es/producto/<slug>.html`.
- **EAN:** no apareix enlloc (ni a la categoria, ni al JSON-LD, ni al detall). L'emparellament amb altres cadenes sempre passa per la cua de revisió manual.

### Tipus de preu

- Preus amb validesa llarga (anys) → `habitual`.
- Validesa inferior a 60 dies → `oferta`, amb el text `vàlid fins AAAA-MM-DD`.
- Productes sense `currentPrice` (sobretot fruita i verdura a granel) s'ignoren.

## Condicions d'ús

La [nota legal](https://www.aldi.es/nota-legal.html) diu que l'ús ha de ser "con fines privados" i prohibeix l'explotació comercial i la redistribució. No prohibeix explícitament l'accés automatitzat. És compatible amb l'ús personal del projecte.

## Fora d'abast (no implementar)

- Pàgines regionals de Balears i Canàries (`/bal/`, `/can/`): prohibides per robots.txt.
- URLs de cerca o filtres (`?filters`, `?jobId=`): prohibides per robots.txt.
- Fullet d'ofertes en PDF o imatges.
- Qualsevol crida directa a l'API d'Algolia: tot i que el navegador la fa servir, el scraper només llegeix l'HTML.

## Preguntes obertes

- Els preus de la península coincideixen amb els de les botigues de Catalunya? La nota al peu diu que alguns preus no s'apliquen a Catalunya per l'impost sobre begudes ensucrades.
- Les ofertes setmanals apareixen a les categories normals o només al fullet?

## Proves pendents

- [x] Verificar que les fulles contenen preus (2026-11-29).
- [x] Fixture retallada a `tests/fixtures/aldi/`.
- [ ] Comprovar al cap d'una setmana que el criteri d'`oferta` (validesa < 60 dies) encerta.
