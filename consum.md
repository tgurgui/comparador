# Consum — notes del scraper

Notes específiques de Consum. Les regles generals del projecte són a `CLAUDE.md`.

## Estat

**Importació manual** (`importers/consum.py`), activada el 2026-11-30 i validada amb un HAR real. El scraper automàtic continua sent **no implementable** (`scrapers/consum.py` només documenta el motiu). Inspecció feta el 2026-11-29:

- `robots.txt` de `tienda.consum.es` permet les pàgines de producte (`/es/p/...`) però prohibeix `/api/`, `/labels/`, `*/s/`, `*/modal` i les rutes privades.
- La botiga és una SPA d'Angular: una pàgina de producte, per exemple `/es/p/estropajos-salvaunas/7170426`, retorna l'HTML base **sense preu** (cap `€` a la pàgina).
- La pàgina carrega `/_Incapsula_Resource`: la web està protegida per **Imperva Incapsula**, un sistema antibot. Les regles del projecte no permeten esquivar-lo.
- Les dades vénen de `/api/`, prohibit per robots.txt.

## Importació manual (HAR)

L'usuari navega per la botiga amb el seu navegador, **sense iniciar sessió**, i exporta un HAR a `entrades/consum/`. El programa no fa cap petició a la web: el robots.txt regula els robots, no la navegació d'una persona, i el repte d'Incapsula el resol el navegador de l'usuari en una visita normal. L'ús és privat i personal.

- **URL que es guarden** (llista tancada, la resta es descarta):
  - `/api/rest/V1.0/catalog/product?categories=<id>&offset=<n>&limit=<n>&orderById=<n>`: una pàgina d'una categoria (20 productes). També `groups=<codi>` (grups de campanya) i `q=<text>` (cerca).
  - `/api/rest/V1.0/catalog/product/code/<codi>`: fitxa d'un producte.
- Només es desa el **cos de la resposta**, sense modificar, com a captura `cat_<id>_o<offset>_l<limit>_ord<ordre>.json.gz`, `grup_<codi>_…`, `cerca_<text>_…` o `prod_<codi>.json.gz`. L'ordre i la mida de pàgina formen part del nom perquè el mateix `offset` amb un altre ordre conté altres productes.
- No s'ha trobat cap camp que depengui de l'usuari en aquestes respostes (`coupons` és buit sense sessió); no cal `sanitize`. Les cookies d'Incapsula (`visid_incap_*`, `incap_ses_*`) només són a les capçaleres, que no es desen.
- El HAR **s'esborra** un cop desades les captures. El navegador repeteix algunes peticions amb el cos buit: es descarten.
- Els preus es daten pel `startedDateTime` de cada petició (hora local).

### Camps útils

| Camp | Ús |
|---|---|
| `code` | SKU (el mateix que a `/p/<slug>/<codi>`) |
| `ean` | EAN (també a les pàgines de categoria); s'ignoren els codis interns que comencen per 2 |
| `productData.name` | nom |
| `productData.description` | nom + mida (`Crema de Carxofes 300 Gr`): la mida és el que segueix el nom |
| `productData.brand.name` | marca (buida en fruita i verdura) |
| `productData.format` | format de les peces a preu aproximat (`Peça preu aprox.`, `Safata 300 g aprox.`) |
| `productData.url` | URL del producte |
| `priceData.prices[id=PRICE].value.centAmount` | preu habitual, **en euros** malgrat el nom |
| `priceData.prices[id=OFFER_PRICE]` | preu d'oferta → fila `oferta`, amb el text de `offers[].shortDescription` i la data `offers[].to` (`Ara més barat (fins 16/12/2026)`) |
| `…value.centUnitAmount` + `priceData.unitPriceUnitType` | preu de referència per `1 Kg`, `1 L`, `100 Gr`, `100 ml`, `1 U` o `1 Lv` (rentada); serveix per comprovar el preu unitari propi |
| `productType` | 1: envasat (preu de l'article). 2: a pes (`priceUnitType` `kg`): el preu ja és per kg. 3: peça a preu aproximat: es desa `centUnitAmount` per 1 kg, perquè el que es paga és pes × €/kg |
| mida `33 Lv` (detergents) | rentades: es compten com a unitats, de manera que el preu unitari és per rentada, com el de Consum |
| `offers[promotionType=2]` | "Acumules en el teu xec regal" (Mundo Consum): no és un preu, només text a la fila habitual |
| `categories[type=0]` | categoria de la botiga; les de `type` 1 són col·leccions de campanya ("Ofertes en frescos") |

Validació amb HAR reals (2026-11-30):

- Primer HAR, en valencià: 135 productes ("Ofertes en frescos", dolços de Nadal, cremes). El preu unitari propi coincideix amb el de Consum en 134; l'altre no porta la mida enlloc (`Xoriço extra Duroc`) i queda sense preu unitari.
- Dos HAR més, en castellà: 243 productes de grups de campanya i "Ofertes en frescos", amb begudes, drogueria i neteja. El preu unitari coincideix en tots 243.

## Fora d'abast (no implementar)

- Qualsevol petició feta pel programa a `/api/`: prohibit per robots.txt.
- Resoldre o esquivar el repte d'Incapsula (cookies `visid_incap_*`, `incap_ses_*`, scripts de petjada).
- Playwright o qualsevol automatització del navegador de l'usuari.
- Compte de client, Mundo Consum, cupons i ofertes personalitzades.
- Guardar el HAR complet, capçaleres o cookies.

## Preguntes obertes

- L'idioma de les respostes depèn de la versió de la web (`/es/` o `/vl/`), no de l'URL de l'API. Cal navegar per `/es/`. El primer HAR es va desar en valencià: aquests productes es mantenen amb el nom canònic en valencià (el vocabulari català→castellà els cobreix), i `nom_original` passa al castellà quan el producte torna a aparèixer en un HAR en castellà.
- Els preus depenen del codi postal o de la botiga? Les URL de l'API no en porten cap; si n'hi ha, va en una galeta.
- Consum publica algun fullet o catàleg obert amb preus?

## Proves pendents

- [x] Importar un HAR real (2026-11-30).
- [x] Un HAR amb begudes, drogueria i neteja (`1 L`, `100 ml`, `1 U`, `1 Lv`).
- [ ] Tornar a revisar el robots.txt periòdicament.
