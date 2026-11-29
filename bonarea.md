# BonÀrea — notes del scraper

Notes específiques de BonÀrea. Les regles generals del projecte són a `CLAUDE.md`.

## Estat

**Pendent d'inspecció detallada** (`scrapers/bonarea.py` és un mòdul desactivat). Primera revisió feta el 2026-11-29.

- `https://www.bonarea-online.com/robots.txt` retorna **404**: no hi ha robots.txt, i per tant no hi ha restriccions declarades.
- La botiga és una aplicació ASP.NET amb jQuery. La pàgina `/ca/shop/shopping` mostra la capçalera i el formulari de codi postal, però **cap producte amb preu**.
- El formulari demana un codi postal de 5 xifres ("El codi postal es obligatori") abans de mostrar el catàleg. Probablement fixa una cookie de sessió anònima.
- Les crides AJAX per carregar el catàleg no apareixen de manera evident a `compra.min.js`. Cal més inspecció.
- També existeix `bonarea-foodservice.com` (per a professionals), fora de l'abast.

## Abast del scraper (previst)

Només **catàleg públic, de lectura**, amb el codi postal de referència **08800**, sense compte d'usuari. Les cookies anònimes de sessió s'accepten només en memòria (decisió de l'usuari, 2026-11-29).

### Fonts a investigar

| Funció | URL | Notes |
|---|---|---|
| Pàgina de compra | `GET https://www.bonarea-online.com/ca/shop/shopping` | Sense productes fins que s'indica el codi postal. |
| Selecció de codi postal | formulari `action="shopping"` amb `__RequestVerificationToken` | Pendent de veure si funciona sense JavaScript. |
| Compra ràpida | `/ca/shop/QuickPurchase` | Pendent de revisar. |
| Productes | (desconegut) | Els elements `articleId` (`13*9086`) suggereixen un identificador intern. |

### Camps útils per a la comparació

Pendent. Cal comprovar si hi ha EAN, format i preu per kg.

## Condicions d'ús

Pendent de revisar l'avís legal de bonarea-online.com.

## Fora d'abast (no implementar)

- Login, registre, recuperació de contrasenya i qualsevol compte d'usuari.
- Cistella, comanda, "Finalitzar la compra" i punts de recollida.
- bonarea-foodservice.com (professionals).
- Si cal JavaScript i no hi ha cap ruta HTML, Playwright només és acceptable si no implica esquivar cap protecció.

## Preguntes obertes

- Es pot fixar el codi postal amb una sola petició `POST` anònima i navegar el catàleg després?
- Hi ha un sitemap de productes? (No n'hi ha cap enllaçat, perquè no hi ha robots.txt.)
- Els preus depenen del codi postal o són únics?
- Les condicions d'ús permeten l'accés automatitzat?

## Proves pendents

- [ ] Inspeccionar manualment al navegador les peticions que fa la botiga després d'introduir el codi postal.
- [ ] Revisar l'avís legal.
- [ ] Fixture amb una pàgina real retallada a `tests/fixtures/bonarea/`.
