# Bon Preu (Bonpreu i Esclat) — notes del scraper

Notes específiques de Bon Preu. Les regles generals del projecte són a `CLAUDE.md`.

## Estat

**No implementable (inspecció 2026-11-29).**

- `robots.txt` de `compraonline.bonpreuesclat.cat` conté `Disallow: /api/`: tots els endpoints de catàleg de sota queden **prohibits**.
- Una pàgina de producte pública (`/products/<slug>/<id>`, permesa pel robots.txt) retorna **403 de CloudFront** ("Request blocked") amb el User-Agent honest del projecte. No es prova amb un User-Agent de navegador.
- El sitemap de productes (`/sitemaps/sitemap-products-part1.xml`) és accessible i llista ~21.700 productes, però sense preus.
- Alternativa: demanar permís a Bon Preu o esperar una font oberta de preus.

Notes anteriors:

- Inspecció inicial feta (només pàgines d'inici públiques).
- Document de referència de tercers: [bonpreu-api-discovery.md (pmontp19/bonpreu-cli)](https://github.com/pmontp19/bonpreu-cli/blob/main/docs/bonpreu-api-discovery.md). **Notes no verificades**; els endpoints poden canviar. Ha de ser revisat contra les condicions d'ús de Bon Preu abans d'implementar res.
- Cap endpoint no ha estat provat en viu des del projecte.

## Abast del scraper

Només **catàleg públic, de lectura**: cerca, detall de productes i arbre de categories. Sense compte d'usuari, sense cookies de sessió i sense accions de compra.

### Endpoints de catàleg (candidats)

Segons la referència, funcionen amb cookies anònimes i el token CSRF de la pàgina d'inici.

| Funció | Mètode i ruta | Notes |
|---|---|---|
| Cerca de productes | `GET /api/webproductpagews/v6/product-pages/search?q=<terme>&maxPageSize=300&maxProductsToDecorate=30&tag=web` | Retorna `productGroups[].decoratedProducts[]`. |
| Detall en lot | `PUT /api/webproductpagews/v6/products` amb cos `[uuid, ...]` | Retorna nom, marca, format, preu, preu per kg (`unitPrice`). |
| Arbre de categories | `GET /api/webproductpagews/v1/categories?decoration=false&categoryDepth=4` | Retorna `categoryId` (UUID), `retailerCategoryId` i fills. |
| Productes relacionats | `GET /api/webproductpagews/v5/products/related?retailerProductId=<numèric>` | Retorna UUIDs. Opcional. |

Capçaleres habituals: `x-csrf-token` (UUID), `ecom-request-source: web`, `User-Agent` honest del projecte.

### Token CSRF

- Es llegeix de `window.__INITIAL_STATE__.session.csrf.token` a l'HTML de la pàgina d'inici.
- Rota dins de la sessió. Si un `PUT` o `POST` falla amb 403, el scraper s'atura i ho registra; no s'insisteix ni es reintenta en bucle.

### Camps útils per a la comparació

- `retailerProductId` (numèric) i `productId` (UUID): cal guardar els dos al `mapping`.
- `packSizeDescription`: format original (per exemple, `0.5kg`), per normalitzar.
- `unitPrice.price` amb `unit`: preu per kg o litre, ja calculat per la web.
- **EAN:** no apareix als exemples de la referència. Cal comprovar si algun endpoint l'inclou.

## Fora d'abast (no implementar)

Aquests punts són incompatibles amb `CLAUDE.md`:

- **Login i sessió de compte** (OpenID Connect, cookies de l'usuari, `VISITORID`, `global_sid`).
- **Reptes de reCAPTCHA** (inclosa la proposta de resolució amb serveis de tercers).
- **Gestió de tokens del WAF d'AWS** (`aws-waf-token`).
- **Mutacions de carret**, reserves de franja, checkout, pagament (Braintree / 3DS) i comandes.
- **Wallet, fidelització (Guardiola), llistes de compra, preferits i recurrents.**
- **API de l'app mòbil** (`api.bpe.osp.tech`, refresh tokens, tokens de dispositiu), obtinguda per descompilació de l'APK.
- **Instant shop** (`/api/cart/v2/instant-shop`).

## Preguntes obertes

- La cerca anònima accepta un `regionId`? Els preus i la disponibilitat depenen de la zona de lliurament.
- Quina zona o botiga de referència fem servir? (El document usa una regió concreta; no és obligatori coincidir-hi.)
- Hi ha un endpoint de catàleg que retorni l'EAN?
- Les condicions d'ús de Bon Preu permeten l'accés automatitzat a aquests endpoints? (Irrellevant mentre el robots.txt els prohibeixi.)

## Proves pendents

- [ ] Una sola cerca manual des de l'ordinador de l'usuari, per verificar la resposta JSON.
- [ ] Comprovar si la resposta inclou EAN o altres identificadors estables.
- [ ] Comprovar què passa sense cookies de sessió (el mateix JSON que amb el navegador).
- [ ] Revisar les condicions d'ús de Bon Preu.
- [ ] Fixture de test amb una resposta real retallada a `tests/fixtures/bonpreu/`.
