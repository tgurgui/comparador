# CLAUDE.md

Instruccions per a Claude en aquest projecte. Llegeix-les abans de fer canvis.

## Objectiu

Comparador de preus de supermercats d'ús personal. El sistema:

1. Consulta cada dia les webs dels supermercats i extreu productes i preus.
2. Guarda les captures originals (HTML o JSON crus) amb data i hora.
3. Emmagatzema les dades normalitzades en una base de dades per analitzar l'evolució dels preus.
4. Compara els preus entre supermercats, emparellant productes equivalents.

Ús personal, no comercial. No es publica ni es redistribueix cap dada.

## Supermercats

Inspecció feta el 2026-11-29 (robots.txt, condicions d'ús i una pàgina de prova per web). Codi postal de referència: **08800**.

| Codi | Supermercat | Estat |
|---|---|---|
| `aldi` | Aldi | **Actiu.** Pàgines de categoria (fulles del sitemap) amb `__NEXT_DATA__`/Algolia: preu i format, sense EAN. Regió península. Condicions: ús privat permès. |
| `ametller` | Ametller Origen | **Actiu** (decisió de l'usuari, ús personal). Categories de primer nivell en castellà, `?page=N` (48/pàgina), `mobify-data`: preu, preu Club, format i EAN. L'avís legal prohibeix l'"extracció total o parcial" sense autorització però permet còpies privades d'ús personal. |
| `mercadona` | Mercadona | **Importació manual** (HAR desat per l'usuari, `importers/mercadona.py`). Scraper no implementable: SPA, les pàgines `/product` no porten preu i les dades vénen de `/api`, prohibit per robots.txt. |
| `consum` | Consum | **Importació manual** (HAR desat per l'usuari sense sessió, `importers/consum.py`), amb EAN i preu d'oferta. Scraper no implementable: SPA sense preus a l'HTML, protegida per Incapsula (antibot); robots.txt prohibeix `/api/`. |
| `bonpreu` | Bon Preu (Bonpreu i Esclat) | **Importació manual** (HAR desat per l'usuari sense sessió, `importers/bonpreu.py`), sense EAN. Scraper no implementable: robots.txt prohibeix `/api/`; les pàgines de producte retornen 403 (CloudFront) al User-Agent honest. |
| `lidl` | Lidl | **Pendent.** La botiga online té preu i EAN al JSON-LD, però és gairebé tota no-alimentació. |
| `bonarea` | BonÀrea | **Pendent d'inspecció.** Sense robots.txt (404). Botiga ASP.NET amb JavaScript que demana codi postal per veure el catàleg. |

Cada supermercat té el seu propi mòdul de scraper i les seves notes en un fitxer propi. Mai no s'ha de barrejar la lògica d'una cadena amb la d'una altra.

Notes per supermercat (mateixa estructura: estat, fonts, camps útils, condicions d'ús, fora d'abast, preguntes obertes, proves pendents):

- [Aldi](aldi.md): actiu; categories amb `__NEXT_DATA__`, sense EAN.
- [Ametller Origen](ametller.md): actiu; categories en castellà amb EAN i preu Club; avís legal restrictiu.
- [Mercadona](mercadona.md): importació manual de HAR; scraper no implementable (SPA, `/api` prohibit).
- [Consum](consum.md): importació manual de HAR, amb EAN; scraper no implementable (SPA, Incapsula, `/api/` prohibit).
- [Bon Preu](bonpreu.md): importació manual de HAR, sense EAN; scraper no implementable (`/api/` prohibit, 403 de CloudFront).
- [Lidl](lidl.md): pendent de decisió (online gairebé només no-alimentació).
- [BonÀrea](bonarea.md): pendent d'inspecció (codi postal i JavaScript).

Quan canviï l'estat d'una cadena, actualitza alhora la taula de dalt i el seu fitxer de notes.

## Stack

- **Llenguatge:** Python 3.11+
- **Peticions HTTP:** `httpx`
- **Parseig HTML:** les dades venen com a JSON incrustat a l'HTML (`__NEXT_DATA__`, `mobify-data`), es llegeixen amb `re` + `json`. Afegir `selectolax` només si cal parsejar HTML de debò.
- **Navegador automatitzat:** `Playwright`, només quan la pàgina necessita JavaScript i no hi ha endpoint JSON
- **Base de dades:** SQLite (fitxer local), amb el mòdul `sqlite3`
- **Anàlisi:** `pandas`
- **Interfície web:** `Flask` + plantilles Jinja (`web/`), servida amb `waitress`. Servei `web` a `docker-compose.yml`.
- **Execució diària:** `cron` (Linux/macOS) o Programador de tasques (Windows)
- **Desplegament:** Docker (`Dockerfile` + `docker-compose.yml`) en un servidor Linux, demanat per l'usuari. Les dades (`db/`, `captures/`, `logs/`, `entrades/`) es munten des de l'amfitrió a `/data`; rutes configurables amb `COMPARADOR_DB`, `COMPARADOR_CAPTURES`, `COMPARADOR_LOGS` i `COMPARADOR_ENTRADES`.
- **Gestió de dependències:** `pyproject.toml` i entorn virtual `.venv`

No introduir ORMs pesats ni colas de tasques (Celery, Redis) sense que ho demani l'usuari. És un projecte petit.

## Estructura del projecte

```
comparador/
├── CLAUDE.md
├── README.md
├── aldi.md, ametller.md, mercadona.md, consum.md, bonpreu.md, lidl.md, bonarea.md   # notes per supermercat
├── pyproject.toml
├── scrapers/
│   ├── base.py          # Fetcher (robots.txt, pauses, reintents, bloquejos), Scraper, captures gzip
│   ├── units.py         # normalització d'unitats, cèntims, preu unitari
│   ├── aldi.py          # actiu
│   ├── ametller.py      # actiu
│   ├── mercadona.py, bonpreu.py, consum.py   # només documenten per què no hi ha scraper
│   └── lidl.py, bonarea.py   # desactivats, amb el motiu
├── importers/
│   ├── base.py          # ManualImporter: llegeix HAR de entrades/<codi>/, filtra, esborra el HAR
│   ├── mercadona.py     # /api/categories i /api/products desats per l'usuari
│   ├── bonpreu.py       # product-pages i lots de /products; elimina els camps de sessió
│   └── consum.py        # /catalog/product (categories, grups, cerca) i fitxes /code/<codi>
├── entrades/            # bústia de les importacions manuals, no es versiona
├── captures/            # captures/<supermercat>/<AAAA-MM-DD>/<nom>.html.gz (crues, comprimides)
├── matching/
│   ├── similarity.py    # candidats sense EAN → cua_revisio
│   ├── vocab.py         # vocabulari català→castellà i marques blanques sense camp de marca
│   └── review.py        # revisió manual interactiva
├── db/
│   ├── schema.sql
│   ├── store.py         # desament, EAN, anomalies
│   └── preus.db         # SQLite, no es versiona
├── analysis/compare.py  # comparativa, històric, canvis
├── web/                 # servidor web: cercador, llindar de coincidència, revisió (python -m web)
│   ├── catalog.py       # instantània en memòria de productes, preus i candidats
│   ├── app.py           # rutes Flask
│   └── templates/
├── tests/fixtures/      # captures reals retallades
├── run_daily.py         # orquestrador
├── run_daily.sh         # embolcall per a cron (màquina de desenvolupament)
├── Dockerfile, docker-compose.yml, .env.example
└── run_docker.sh        # embolcall per a cron al servidor; dades a data/ (fora del contenidor)
```

## Esquema de dades

Definit a `db/schema.sql`.

- `supermercats(id, codi, nom, codi_postal_ref, botiga_ref)`
- `productes(id, nom_canonic, marca, ean, categoria, unitat_base, quantitat_base)`
  - `unitat_base` és `kg` o `l` o `unitat`; `quantitat_base` és el valor normalitzat (per exemple, 500 g = 0,5 kg)
- `mapping(producte_id, supermercat_id, sku, nom_original, ean_original, verificat, format_original, url)`
- `preus(producte_id, supermercat_id, data, preu, preu_unitari, tipus_preu, oferta, font_captura, verificat)`
  - Clau: `(producte_id, supermercat_id, data, tipus_preu)`: un mateix dia hi pot haver preu habitual i preu de fidelització (p. ex. "PRECIO CLUB" d'Ametller).
  - `tipus_preu`: `habitual`, `oferta`, `fidelitzacio`
  - `oferta`: text de la promoció (`2x4€`, `PRECIO CLUB`, `vàlid fins …`) o NULL
  - `preu_unitari`: cèntims per kg, l o unitat, sempre calculat per nosaltres; NULL si el format no s'entén
  - `verificat = 0`: canvi > 50 % respecte del preu anterior del mateix tipus; queda fora de l'anàlisi
- `captures(id, supermercat_id, data, ruta, estat_parser, error, n_productes)` (`estat_parser`: `ok`, `buit`, `error`, `index`)
- `cua_revisio(id, producte_a, producte_b, puntuacio, estat, creat)`: coincidències sense EAN pendents de revisió manual
- `execucions(id, supermercat_id, inici, fi, estat, n_captures, n_preus, error)`: estat de cada cadena a cada execució (`ok`, `parcial`, `error`, `bloquejat`, `desactivat`, `sense_entrades`)

Les dates són ISO 8601. Els imports són en euros, amb dos decimals. Guarda els preus com a enters en cèntims per evitar errors de coma flotant.

## Regles d'scraping (obligatòries)

- **Respectar `robots.txt` i les condicions d'ús** de cada web. Si prohibeixen l'accés automatitzat, no s'implementa el scraper; es documenta a la taula d'estat i es busca una alternativa.
- **Freqüència baixa:** una execució diària per supermercat. Pausa mínima de 2 segons entre peticions del mateix domini. Màxim 3 reintents amb backoff exponencial.
- **User-Agent honest:** identifica el projecte, per exemple `comparador-personal/0.1 (ús personal)`. No falsificar un navegador.
- **Mai evadir proteccions antibot:** no resoldre captchas, no rotar IPs per esquivar bloquejos, no falsificar petjades de navegador ni fer servir proxies per saltar restriccions. Si una web bloqueja l'accés, el scraper s'atura i registra l'error. No s'insisteix.
- **Guardar sempre la captura crua** abans de parsejar. Així es pot re-parsejar sense tornar a visitar la web.
- **No tractar dades personals.** No s'ha de guardar cap compte, cookie, token o dada d'usuari. No es fan servir sessions de compte.
- **No automatitzar l'app de Lidl Plus ni cap compte d'usuari.**
- **Preferir endpoints JSON** que la pròpia web fa servir, si existeixen, abans que Playwright.

## Importacions manuals (obligatòries)

Per a les cadenes que no es poden descarregar automàticament, l'usuari pot navegar per la web amb el seu navegador i desar-ne un HAR a `entrades/<codi>/`. El mòdul `importers/<codi>.py` el llegeix.

- El programa **no fa cap petició** a la web d'aquestes cadenes, ni automatitza el navegador de l'usuari (cap Playwright, cap extensió que navegui sola).
- Només es desen els **cossos de resposta** d'una llista tancada d'URL de producte, com a captures normals. Mai capçaleres, cookies, tokens ni respostes de compte o cistella.
- El cos es desa sense modificar, excepte els camps que depenen de l'usuari (cistella, llistes, historial de compres), que l'importador elimina amb `sanitize` abans de desar.
- L'usuari ha de navegar **sense iniciar sessió**.
- El HAR s'esborra després d'importar-lo. Si no es pot llegir, es deixa i l'execució queda `parcial`.
- Els preus es daten pel moment en què l'usuari va carregar la pàgina (`startedDateTime`), no pel dia de l'execució.
- Aquestes cadenes tindran dies sense dades: l'anàlisi ha d'acceptar els forats. El control d'anomalies compara amb l'últim preu verificat, sigui del dia que sigui.

## Regles de desenvolupament

- Cada scraper ha de tenir fixtures de test a `tests/fixtures/` amb captures reals retallades. Els tests han de passar sense connexió a Internet.
- Els scrapers han de ser tolerants a fallades: un error en una cadena no atura les altres. `run_daily.py` registra l'estat de cada una.
- Els valors anòmals (per exemple, un canvi de preu superior al 50 % en un dia) es marquen com a sospitosos (`verificat = false`) i no entren a l'anàlisi automàticament.
- Els noms es comparen normalitzats: sense accents, plurals ni marques, i amb el català traduït al castellà (`matching/vocab.py`), perquè Bon Preu publica en català i la resta en castellà. Si apareixen parelles òbvies que no s'emparellen, amplia el vocabulari.
- L'emparellament de productes prioritza l'EAN. Per als casos sense EAN, les coincidències dubtoses van a una cua de revisió manual; mai no es confirmen automàticament.
- Les unitats s'han de normalitzar abans de calcular el preu unitari (ml → l, g → kg).
- Escriu codi en anglès (noms de variables, funcions i comentaris), però les interfícies i missatges visibles per a l'usuari poden ser en català.
- Commits petits i descriptius.

## Comandes

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
python run_daily.py                       # execució completa
python run_daily.py --only aldi           # només un supermercat
python run_daily.py --reparse 2026-11-29  # re-parseja captures desades, sense xarxa
python run_daily.py --only mercadona      # importa els HAR de entrades/mercadona/ (igual amb bonpreu i consum)
python -m matching.review                 # revisa coincidències sense EAN
python -m analysis.compare                # productes a 2+ supermercats, el més barat
python -m analysis.compare --cerca leche  # filtra per nom (--tots inclou productes d'una sola cadena)
python -m analysis.compare --historic 123 # evolució d'un producte
python -m analysis.compare --canvis 7     # canvis de preu dels últims 7 dies
python -m web                             # interfície web a http://127.0.0.1:8000
pytest                                    # tests (sense connexió)
```

## Estat actual

- [x] Inspecció inicial de les webs de Bon Preu i BonÀrea (només pàgines d'inici)
- [x] Inspecció de `compraonline.bonpreuesclat.cat`: `/api/` prohibit i 403 → no implementable
- [ ] Inspecció detallada de `bonarea-online.com` (catàleg amb codi postal)
- [x] Inspecció de Mercadona, Consum, Ametller Origen, Lidl i Aldi (2026-11-29)
- [x] Esquema de base de dades (`db/schema.sql`)
- [x] Classe base de scraper
- [x] Scrapers d'Aldi i Ametller Origen, amb fixtures
- [x] Emparellament per EAN + cua de revisió manual per similitud de text
- [x] Orquestrador `run_daily.py` amb registre d'estat per cadena
- [x] Imatge Docker per al servidor Linux, amb les dades en un volum de l'amfitrió
- [x] Importació manual de Mercadona (HAR), validada amb un HAR real i fixtures reals retallades
- [x] Importació manual de Bon Preu (HAR), validada amb HAR reals (Congelats, Frescos, Neteja); condicions d'ús pendents de revisar
- [x] Importació manual de Consum (HAR), validada amb un HAR real (Ofertes en frescos, Nadal, cremes)
- [ ] Programar l'execució diària al crontab (servidor: `run_docker.sh`)
- [x] Interfície web (Flask): cercador, supermercats per producte, llindar de coincidència configurable, revisió
- [ ] Gràfics d'evolució de preus a la web

## Preguntes obertes

- BonÀrea: es pot veure el catàleg amb el codi postal 08800 sense compte i sense JavaScript?
- Lidl: val la pena un scraper per a una botiga online gairebé sense alimentació?
- Ametller: demanar autorització per escrit (l'avís legal prohibeix l'extracció sense permís).
- Aldi no publica EAN: l'emparellament amb altres cadenes depèn sempre de la revisió manual.

## Decisions preses (2026-11-29)

- Catàleg complet, no una llista de la compra.
- Codi postal de referència: 08800.
- Cookies anònimes de sessió permeses **només en memòria** durant l'execució (mai a disc, mai login).
- Ametller s'activa per a ús personal tot i l'avís legal (decisió de l'usuari).
- Ametller es descarrega en castellà perquè els noms es puguin comparar amb les altres cadenes.
- Les captures es desen comprimides amb gzip (≈ 5–10 vegades menys espai); continuen sent crues.
- Mercadona entra per importació manual: l'usuari desa un HAR de la seva navegació i el programa només en llegeix les respostes de producte.
- Bon Preu entra també per importació manual, amb els camps de sessió eliminats de les captures.
- Consum entra per importació manual (2026-11-30): l'usuari desa el HAR; el programa no toca `/api/` ni Incapsula.

- El llindar de coincidència de la web només canvia què es mostra com a *probable*; les fusions continuen sent sempre manuals.

## Execució programada

- **Hora:** cada dia a les **06:00** (hora local de Barcelona).
- **Cron:** `0 6 * * *` (cal definir-lo amb `CRON_TZ=Europe/Madrid` si el servidor no està en hora local).
- **Comanda:** `0 6 * * * /Users/tonigurgui/Documents/DevLibs/comparador/run_daily.sh` (escriu a `logs/cron.log`).
- Cada execució ha de crear les captures del dia i registrar-ne l'estat a la taula `captures`.

## Referències

- Bon Preu: [Document de descobriment de l'API de Bonpreu (pmontp19/bonpreu-cli)](https://github.com/pmontp19/bonpreu-cli/blob/main/docs/bonpreu-api-discovery.md). Només com a referència per entendre les respostes que importem dels HAR; el programa no crida cap endpoint de l'API.

## Com treballar amb Claude en aquest projecte

- Abans de tocar un scraper, llegeix la seva fixture, el seu fitxer de notes (`<codi>.md`) i el seu estat a la taula de supermercats.
- Si una web canvia o bloqueja l'accés, no intentis solucionar-ho esquivant les proteccions: explica l'error i proposa una alternativa.
- Actualitza la secció **Estat actual** quan es completi una tasca.
