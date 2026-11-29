# Ametller Origen — notes del scraper

Notes específiques d'Ametller Origen. Les regles generals del projecte són a `CLAUDE.md`.

## Estat

**Actiu** (`scrapers/ametller.py`), per decisió de l'usuari (vegeu *Condicions d'ús*). Inspecció feta el 2026-11-29.

- `robots.txt` de `www.ametllerorigen.com` només prohibeix les rutes de cistella i llistes de favorits de l'API (`/mobify/proxy/api/.../baskets` i `.../product-lists`). Les pàgines de categoria estan permeses.
- La web és una PWA de Salesforce Commerce Cloud renderitzada al servidor: les dades vénen a l'HTML. No cal JavaScript ni Playwright.
- No cal cap cookie ni sessió. El preu és únic per a la botiga online (no depèn del codi postal).

## Abast del scraper

Només **catàleg públic, de lectura**: les 21 categories de primer nivell, en **castellà**, paginades.

### Fonts

| Funció | URL | Notes |
|---|---|---|
| Sitemap de categories | `GET https://www.ametllerorigen.com/sitemap_4-category.xml` | 482 URLs (català i castellà). Es desa com a `index_sitemap_categories.xml.gz`. |
| Categoria de primer nivell | `GET https://www.ametllerorigen.com/es/<categoria>` | Inclou els productes de totes les subcategories. 48 productes per pàgina. |
| Pàgines següents | `GET https://www.ametllerorigen.com/es/<categoria>?page=N` | Fins que s'arriba a `productsTotal` o la pàgina ve buida. |

- Es descarrega en **castellà** (`/es/`) perquè els noms es puguin comparar amb les altres cadenes.
- Algunes categories se solapen (`novedades`, `promociones`, `essencials`, `gourmet`…). El mateix producte el mateix dia s'actualitza, no es duplica.
- ~4.000 productes. Unes 100–130 peticions diàries.

### On són les dades

`<script id="mobify-data" type="application/json">` → `__PRELOADED_STATE__.pageProps.categorySeo`:

- `products[]`, `productsTotal`, `page`, `name`, `parentName`.

També hi ha un JSON-LD `ItemList` amb nom, URL, SKU i preu, però amb menys camps.

### Camps útils per a la comparació

- `productId` / `id`: SKU.
- `name`, `brand`.
- `price`: preu **habitual** en euros.
- `unitMeasure` (`KG`, `L`, `ST`) i `unitQuantity`: format normalitzat (0,5 KG = 500 g). Per a fruita per unitats és el pes aproximat (`c_ao_pesoAproximado`).
  - `ST` (de l'alemany *Stück*, "peça") indica que el producte es ven per unitats: lots, packs i cistelles (per exemple, `1 ST` per a "Lote Aperitivo Ametller Origen"). `scrapers/units.py` el converteix a `unitat`, i el preu unitari és el preu per peça.
  - Alguns productes no tenen ni `unitMeasure` ni `unitQuantity` (codornius, cistella de verdura, manats d'herbes). Llavors s'intenta llegir el format del nom; si no s'hi troba, `preu_unitari` queda NULL (81 productes el 2026-11-29).
- `pricePerUnit`: preu per kg o litre de la web. No es fa servir: el preu unitari sempre el calculem nosaltres.
- `ean`: **sí que hi és**. Els codis que comencen per `2` (codis interns de pes variable) es descarten per a l'emparellament.
- `slugUrl`: URL del producte.

### Promocions i tipus de preu

- `productPromotions[].calloutMsg`: text HTML de la promoció (`2x4€`, `PRECIO CLUB`).
- `productPromotions[].promotionalPrice`: si existeix, es desa com una fila de preu a part:
  - `PRECIO CLUB` / `PREU CLUB` → `tipus_preu = fidelitzacio` (preu amb targeta Club).
  - Qualsevol altre → `tipus_preu = oferta`.
- Promocions de quantitat sense preu unitari (`2x4€`, `3x3,99€`) → es guarden com a text a `preus.oferta` de la fila habitual.
- `c_isSale` només indica que hi ha alguna promoció.

## Condicions d'ús

L'[avís legal](https://www.ametllerorigen.com/ca/content/avislegal) prohibeix "la reproducció, distribució, […] extracció, reutilització o qualsevol altra forma d'explotació total o parcial dels continguts del lloc web sense l'autorització prèvia i per escrit", però permet "fer-ne còpies privades, sempre que sigui per a ús personal, lícit i no comercial".

L'usuari ha decidit activar-lo per a ús personal (2026-11-29). Queda pendent demanar autorització per escrit. Si Ametller ho denega o bloqueja l'accés, el scraper es desactiva.

## Fora d'abast (no implementar)

- Cistella, llistes de favorits, compte de client i checkout (rutes `/mobify/proxy/api/...` de client).
- Crides directes a l'API de Salesforce (`/mobify/proxy/api/...`, `/s/ametller/dw/shop/...`), encara que el navegador les faci servir.
- Pàgines de detall de producte una per una: les categories ja contenen totes les dades.

## Preguntes obertes

- Els preus de la botiga online coincideixen amb els de les botigues físiques?
- Cal tractar els lots i packs (`c_isPack`, categoria `lotes-ahorro`) d'una manera especial?

## Proves pendents

- [x] Verificar estructura i paginació (2026-11-29).
- [x] Fixture retallada a `tests/fixtures/ametller/`.
- [ ] Demanar autorització per escrit a Ametller Origen.
