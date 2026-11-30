# Fixtures de Consum

Respostes reals de `tienda.consum.es/api/rest/V1.0/catalog` (2026-11-30), extretes
d'un HAR desat per l'usuari (navegació en valencià) i retallades: pocs productes,
`filters` buit, una sola imatge i sense `attributeGroups`. Només el cos de la
resposta: sense capçaleres ni cookies.

- `category_2812_ofertes_frescos.json`: pàgina de la categoria "Ofertes en frescos"
  (`/catalog/product?categories=2812`): peces a preu aproximat (`productType` 3),
  embotit a pes (`productType` 2), pack `2 x 90 Gr`, ofertes (`OFFER_PRICE`), una
  promoció de xec regal i un producte sense mida a la descripció.
- `product_7483886.json`: fitxa d'un producte (`/catalog/product/code/7483886`).
- `products_es_unitats.json`: productes en castellà (navegació per `/es/`) agafats de
  diverses pàgines de grups i categories del segon HAR (2026-11-30), amb preu de
  referència per `100 ml`, `100 Gr`, `1 U`, `1 L` i rentades (`33 Lv`, `1 Lv`).
