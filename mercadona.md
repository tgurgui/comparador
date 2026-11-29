# Mercadona — notes del scraper

Notes específiques de Mercadona. Les regles generals del projecte són a `CLAUDE.md`.

## Estat

**Importació manual** (`importers/mercadona.py`), activada el 2026-11-29. El scraper automàtic continua sent **no implementable** (`scrapers/mercadona.py` només documenta el motiu).

- `robots.txt` de `tienda.mercadona.es`:
  ```
  Allow: /$
  Allow: /product
  Allow: /sitemap.xml
  Disallow: /
  Disallow: /api
  ```
- La botiga és una SPA (aplicació de JavaScript). Una pàgina de producte permesa, per exemple `/product/10005/chocolate-liquido-taza-hacendado-brick`, retorna només un esquelet HTML de ~950 bytes **sense nom ni preu**.
- Les dades es carreguen des de `/api`, que el robots.txt prohibeix. Fer servir Playwright tampoc és una sortida: el navegador cridaria igualment `/api`.

## Importació manual (HAR)

L'usuari navega per la botiga amb el seu navegador i exporta un HAR a `entrades/mercadona/`. El programa no fa cap petició a la web: el robots.txt regula els robots, no la navegació d'una persona. L'ús és privat i personal.

- **URL que es guarden** (llista tancada, la resta es descarta):
  - `/api/categories/<id>/?lang=es&wh=<magatzem>`: categoria amb subcategories i productes (preu i format, sense EAN).
  - `/api/products/<id>/?lang=es&wh=<magatzem>`: fitxa d'un producte (afegeix l'EAN).
- Només es desa el **cos de la resposta**, sense modificar, com a captura `cat_<id>_wh-<magatzem>.json.gz` o `prod_<id>_wh-<magatzem>.json.gz`. Les capçaleres, cookies i tokens no es desen mai.
- El HAR **s'esborra** un cop desades les captures. Si no es pot llegir, es deixa on és i l'execució queda `parcial`.
- Els preus es daten pel `startedDateTime` de cada petició (hora local), no pel dia de l'execució.
- Bústia buida: estat `sense_entrades` a `execucions`, que no és cap error.

### Camps útils

| Camp | Ús |
|---|---|
| `id` | SKU (el mateix que a `/product/<id>/`) |
| `display_name` | nom |
| `price_instructions.unit_price` | preu de l'article (habitual) |
| `price_instructions.unit_size` + `size_format` | quantitat i unitat → preu unitari propi |
| `is_pack`, `pack_size`, `total_units`, `packaging` | text del format (`6 x 1.5 l`) |
| `approx_size` | pes aproximat (safates de carn): el format es marca amb `~` |
| `selling_method` = 1 + `bulk_price` | venda a granel (peix, marisc): el preu és `bulk_price` per 1 kg. `unit_price` no es fa servir: és el preu de la ració mínima (0,2 kg) o, sense `unit_size`, un valor sense sentit (Morralla: 787,05 € per 7,95 €/kg). |
| `previous_unit_price` | si és més alt que l'actual, text `abans X €` a `oferta` (el preu continua sent `habitual`). `price_decreased` no es fa servir: al HAR real sempre és `false`. |
| `ean` (només a la fitxa) | EAN; s'ignoren els codis interns que comencen per 2 |
| `brand` (només a la fitxa) | marca |
| `share_url` | URL del producte |
| `wh` (paràmetre de l'URL) | magatzem: els preus depenen del codi postal |

## Fora d'abast (no implementar)

- Qualsevol petició feta pel programa a `/api` (categories, productes, cerca): prohibit per robots.txt.
- Playwright o qualsevol automatització del navegador de l'usuari: seria accés automatitzat.
- Canvi de codi postal o magatzem des del programa.
- Guardar el HAR complet, capçaleres o cookies.

## Preguntes obertes

- Mercadona publica alguna font oberta de preus o un acord per a ús personal?
- La cerca (Algolia) també retorna productes amb preu: val la pena acceptar-ne les respostes?
- Els llistats no porten EAN i els noms no porten la mida ("Aceite de oliva 0,4º Hacendado" de 1 l i de 5 l). L'emparellament depèn de la revisió manual, o d'obrir la fitxa dels productes que interessin.
- Si el robots.txt canvia i permet `/api`, cal revisar també les condicions d'ús abans d'implementar res.

## Proves pendents

- [x] Validar el parser amb un HAR real (2026-11-29, `wh=4030` per al 08800, 15 categories, 457 productes). El preu unitari propi coincideix amb el `reference_price` de Mercadona tret d'arrodoniments i d'una dada incoherent seva (Aliño Knorr, `unit_size` 0,16 l). Les fixtures són respostes reals retallades.
- [x] Productes a granel (`selling_method` = 1): segon HAR (73 categories, 2.355 productes), 9 de peix i marisc. Corregit: preu per kg.
- [ ] 32 productes amb `selling_method` 0 no porten `unit_size` (marisc congelat en paquet, peces): queden sense preu unitari. Es podria llegir el pes de la fitxa del producte.
- [ ] Tornar a revisar el robots.txt periòdicament (per exemple, cada trimestre).
