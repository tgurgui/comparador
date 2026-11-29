# Fixtures de Bon Preu

Respostes reals de `compraonline.bonpreuesclat.cat/api/webproductpagews` (2026-11-29,
categoria Congelats), extretes d'un HAR desat per l'usuari, passades per `sanitize`
(sense camps de sessió) i retallades: pocs productes i sense `image`/`images`.

- `category_congelats.json`: pàgina de categoria (`product-pages`), amb promocions.
- `products_batch.json`: lot de detalls (`PUT /products`), amb pack `6 x 0.15kg` i `4 per paquet`.
- `products_frescos.json`: fruita i verdura a pes (`CATCHWEIGHT`), manat i articles sense format, i un rotlle de film en metres (sense preu unitari).
- `products_begudes.json`: begudes i beguda vegetal en litres (`0.33L`, `2 x 1.25L`, `6 x 1L`), amb rebaixes.
