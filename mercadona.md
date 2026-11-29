# Mercadona — notes del scraper

Notes específiques de Mercadona. Les regles generals del projecte són a `CLAUDE.md`.

## Estat

**No implementable** (`scrapers/mercadona.py` és un mòdul desactivat). Inspecció feta el 2026-11-29.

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

## Abast del scraper

Cap, mentre el robots.txt prohibeixi `/api`.

### Fonts revisades

| Funció | URL | Resultat |
|---|---|---|
| robots.txt | `https://tienda.mercadona.es/robots.txt` | Prohibeix `/api` i tot excepte `/`, `/product` i el sitemap. |
| Sitemap | `https://tienda.mercadona.es/sitemap.xml` | Accessible. 4.454 URLs de producte, sense preus. |
| Pàgina de producte | `https://tienda.mercadona.es/product/<id>/<slug>` | Permesa, però sense dades (SPA). |
| Web corporativa | `https://www.mercadona.es/robots.txt` | Permet tot, però no té catàleg amb preus. |

### Camps útils (si algun dia fos possible)

- L'identificador numèric de la URL del sitemap (`/product/<id>/`) seria el SKU.

## Fora d'abast (no implementar)

- Qualsevol endpoint sota `/api` (categories, productes, cerca): prohibit per robots.txt.
- Playwright per renderitzar la SPA: depèn de `/api`.
- Canvi de codi postal o magatzem (`wh`) a través de l'API.

## Preguntes obertes

- Mercadona publica alguna font oberta de preus o un acord per a ús personal?
- Si el robots.txt canvia i permet `/api`, cal revisar també les condicions d'ús abans d'implementar res.

## Proves pendents

- [ ] Tornar a revisar el robots.txt periòdicament (per exemple, cada trimestre).
