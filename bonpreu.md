# Bon Preu (Bonpreu i Esclat) — notes del scraper

Notes específiques de Bon Preu. Les regles generals del projecte són a `CLAUDE.md`.

## Estat

**Importació manual** (`importers/bonpreu.py`), activada el 2026-11-29. El scraper automàtic continua sent **no implementable** (`scrapers/bonpreu.py` només documenta el motiu).

- `robots.txt` de `compraonline.bonpreuesclat.cat` conté `Disallow: /api/`: tots els endpoints de catàleg hi queden **prohibits** per a robots.
- Una pàgina de producte pública (`/products/<slug>/<id>`, permesa pel robots.txt) retorna **403 de CloudFront** ("Request blocked") amb el User-Agent honest del projecte. No es prova amb un User-Agent de navegador.
- El sitemap de productes (`/sitemaps/sitemap-products-part1.xml`) és accessible i llista ~21.700 productes, però sense preus.

## Importació manual (HAR)

L'usuari navega per la botiga amb el seu navegador, **sense iniciar sessió**, i exporta un HAR a `entrades/bonpreu/`. El programa no fa cap petició a la web.

- **URL que es guarden** (llista tancada; la resta es descarta, inclosa la cistella `/api/cart/...`):
  - `GET /api/webproductpagews/v<N>/product-pages?categoryId=<uuid>`: pàgina de categoria. Porta en detall els primers 30 productes; la resta, només com a identificadors (`otherProductIds`). Captura `cat_<uuid[:8]>`, amb `_<pageToken[:8]>` a les pàgines següents. Sense `categoryId` és la pàgina d'ofertes de tota la botiga: `cat_inici`.
  - `GET /api/webproductpagews/v<N>/product-pages/search?q=<terme>`: cerca. Captura `cerca_<terme>`.
  - `PUT /api/webproductpagews/v<N>/products`: detall d'un lot d'identificadors, que la pàgina demana en fer scroll. Com que la URL és sempre la mateixa, el nom de la captura és un hash del cos de la petició: `prod_<sha1[:12]>`.
- **Camps de sessió eliminats** abans de desar la captura: `quantityInBasket`, `basketLines`, `isInShoppingList`, `isVerifiedPurchase` i `maxQuantityReached`. Amb sessió iniciada revelarien la cistella i l'historial de compres. És l'única modificació del cos de la resposta.
- La resta funciona com a Mercadona: el HAR s'esborra després d'importar-lo, els preus es daten per l'hora de cada petició, i si la bústia és buida l'estat és `sense_entrades`.
- Per obtenir tota una categoria cal fer scroll fins al final: cada lot de detalls arriba en una petició `PUT`.

### Camps útils

| Camp | Ús |
|---|---|
| `retailerProductId` | SKU (el número de les URL públiques `/products/<slug>/<id>`) |
| `productId` | UUID intern; no es desa al `mapping` |
| `name`, `brand` | nom (comença amb la marca en majúscules) i marca |
| `price.amount` | preu de l'article (habitual) |
| `type` = `CATCHWEIGHT` | fruita i verdura a pes: `price` és només una estimació per a una peça típica (0,16 € per ~125 g). Es desa `unitPrice` com a preu per 1 kg, amb format `a pes, per kg (peça 70g - 180g)`. |
| `packSizeDescription` | format: `0.4kg`, `6 x 0.15kg`, `4 per paquet` (unitats). Si no n'hi ha (peces, manats, articles de la llar), la quantitat surt del nom ("1 u.") o, si Bon Preu en dona el preu `EACH`, és 1 unitat. Els formats en metres (`30m`) queden sense preu unitari. |
| `unitPrice` | preu unitari de Bon Preu; només per validar el nostre |
| `promotions[].description` | text de la promoció (`2a unitat 50% de descompte`, `Lot estalvi…`, `Abans 2,69€`) a `oferta` |
| `categoryPath` | categoria (dos últims nivells) |

**No hi ha EAN** en cap d'aquestes respostes: l'emparellament amb altres cadenes depèn de la revisió manual.

## Fora d'abast (no implementar)

Aquests punts són incompatibles amb `CLAUDE.md`:

- **Qualsevol petició feta pel programa a `/api/`**: prohibit per robots.txt.
- **Login i sessió de compte** (OpenID Connect, cookies de l'usuari, `VISITORID`, `global_sid`). Els HAR s'han de fer sense sessió iniciada.
- **Reptes de reCAPTCHA** i **tokens del WAF d'AWS** (`aws-waf-token`).
- **Cistella**, reserves de franja, checkout, pagament i comandes.
- **Wallet, fidelització (Guardiola), llistes de compra, preferits i recurrents.**
- **API de l'app mòbil** (`api.bpe.osp.tech`).

Referència de tercers (no verificada, només per entendre l'API): [bonpreu-api-discovery.md (pmontp19/bonpreu-cli)](https://github.com/pmontp19/bonpreu-cli/blob/main/docs/bonpreu-api-discovery.md). No se'n fa servir cap endpoint.

## Preguntes obertes

- Els preus depenen de la zona (`regionId`)? El HAR la porta a algunes peticions, però no a les de producte.
- Hi ha algun lloc on aparegui l'EAN (fitxa de producte)?
- Les condicions d'ús de Bon Preu prohibeixen l'extracció per a ús privat i personal?

## Proves pendents

- [x] Validar l'importador amb un HAR real (2026-11-29, categoria Congelats, 246 productes). El preu unitari propi coincideix amb `unitPrice` de Bon Preu. Fixtures reals retallades i sense camps de sessió a `tests/fixtures/bonpreu/`.
- [x] HARs de Frescos i Neteja de la llar (2026-11-29, 1.339 productes): 0 discrepàncies amb `unitPrice` després de tractar `CATCHWEIGHT` i els articles sense format.
- [x] Begudes, Celler, Làctics i Alimentació (2026-11-29, 2.668 productes, 1.601 per litre): 0 discrepàncies, sense canvis al parser.
- [ ] Obrir una fitxa de producte i comprovar si porta EAN.
- [ ] Revisar les condicions d'ús de Bon Preu.
