# Comparador de preus de supermercats

Eina d'ús personal i no comercial que cada dia descarrega els preus del catàleg públic d'alguns supermercats, els guarda en una base de dades SQLite i permet comparar-los i seguir-ne l'evolució. No es publica ni es redistribueix cap dada.

Les regles del projecte (robots.txt, pauses, User-Agent honest, cap evasió de proteccions) són a [CLAUDE.md](CLAUDE.md).

## Supermercats

| Supermercat | Estat | Notes |
|---|---|---|
| Aldi | ✅ Actiu | [aldi.md](aldi.md) |
| Ametller Origen | ✅ Actiu | [ametller.md](ametller.md) |
| Mercadona | ✋ Importació manual (HAR desat per l'usuari); scraper no implementable | [mercadona.md](mercadona.md) |
| Consum | ✋ Importació manual (HAR desat per l'usuari, sense sessió); scraper no implementable | [consum.md](consum.md) |
| Bon Preu | ✋ Importació manual (HAR desat per l'usuari, sense sessió); scraper no implementable | [bonpreu.md](bonpreu.md) |
| Lidl | ⏸️ Pendent: la botiga online és gairebé tota no-alimentació | [lidl.md](lidl.md) |
| BonÀrea | ⏸️ Pendent d'inspecció | [bonarea.md](bonarea.md) |

Codi postal de referència: **08800**.

## Instal·lació

Cal Python 3.11 o posterior.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Ús

### Execució diària

```bash
python run_daily.py                       # tots els supermercats actius
python run_daily.py --only aldi           # només un
python run_daily.py --reparse 2026-11-29  # torna a llegir les captures d'un dia, sense connexió
```

Cada execució:

1. Comprova el `robots.txt` de cada web.
2. Descarrega les pàgines de categoria, amb un mínim de 2 segons entre peticions.
3. Desa cada resposta crua i comprimida a `captures/<supermercat>/<AAAA-MM-DD>/`.
4. Extreu els productes i guarda els preus a `db/preus.db`.
5. Afegeix possibles coincidències entre supermercats a la cua de revisió.
6. Registra l'estat de cada supermercat a la taula `execucions` i a `logs/run_daily.log`.

Si una web bloqueja l'accés (403, 429 o pàgina antibot), el scraper d'aquella cadena s'atura sense reintentar i les altres continuen.

### Importació manual (Mercadona, Bon Preu i Consum)

Mercadona, Bon Preu i Consum no es poden descarregar automàticament (vegeu [mercadona.md](mercadona.md), [bonpreu.md](bonpreu.md) i [consum.md](consum.md)). En lloc d'això, navegues tu per la botiga amb el teu navegador i el programa llegeix el que has desat. No fa cap petició a la web.

1. Obre `https://tienda.mercadona.es`, `https://www.compraonline.bonpreuesclat.cat` o `https://tienda.consum.es/es/` **sense iniciar sessió** i, si te'l demana, entra el codi postal **08800**.
2. Obre les eines de desenvolupador (F12 o ⌥⌘I) → pestanya **Network** (Xarxa). Escriu `api` al filtre.
3. Navega per les categories que vulguis. A Mercadona, cada categoria carrega els preus de totes les seves subcategories, i la fitxa d'un producte n'aporta l'EAN. A Bon Preu cal fer scroll fins al final de la categoria: els productes es carreguen a mesura que baixes. A Consum, cada pàgina de la categoria (20 productes) és una petició: passa totes les pàgines; millor la versió en castellà (`/es/`).
4. Desa el HAR: a Chrome, botó de fletxa avall ("Export HAR"); a Firefox, clic dret → "Desa-ho tot com a HAR".
5. Deixa el fitxer `.har` a `entrades/mercadona/`, `entrades/bonpreu/` o `entrades/consum/` (al servidor, `data/entrades/...`). No el posis a `captures/`: allà només hi van les respostes ja filtrades.
6. `python run_daily.py --only mercadona` (o `--only bonpreu`, `--only consum`), o espera l'execució diària.

Del HAR només es guarden les respostes de producte, sense capçaleres ni cookies, com a captures normals. A Bon Preu, a més, s'eliminen els camps que depenen de l'usuari (cistella, llistes, compres). Després **el fitxer HAR s'esborra**, perquè conté dades de sessió. Els preus queden datats el dia en què vas obrir les pàgines. Si la bústia és buida, l'execució es registra com a `sense_entrades`, que no és cap error.

### Programar-la cada dia a les 06:00

```bash
crontab -e
```

Afegeix:

```
CRON_TZ=Europe/Madrid
0 6 * * * /Users/tonigurgui/Documents/DevLibs/comparador/run_daily.sh
```

La sortida s'escriu a `logs/cron.log`. A macOS, potser cal donar a `cron` accés complet al disc (Configuració del sistema → Privadesa i seguretat).

### Revisar coincidències

Els productes amb el mateix EAN s'emparellen sols. Els altres (per exemple, Aldi no publica EAN) es proposen per similitud de nom i format, i **mai no es confirmen automàticament**:

```bash
python -m matching.review           # interactiu: [s]í / [n]o / [o]mitir / [q] sortir
python -m matching.review --llista  # només llistar
```

### Consultar preus

```bash
python -m analysis.compare                  # productes presents a 2+ supermercats i el més barat
python -m analysis.compare --cerca leche    # filtrar per nom
python -m analysis.compare --tots --cerca leche   # incloure productes d'un sol supermercat
python -m analysis.compare --historic 123   # evolució del preu d'un producte
python -m analysis.compare --canvis 7       # canvis de preu dels últims 7 dies
```

La comparativa fa servir el preu que pot pagar tothom (habitual o oferta). Els preus de targeta de fidelització (per exemple, "PRECIO CLUB" d'Ametller) es guarden a part i no hi entren. Els preus marcats com a sospitosos (canvi de més del 50 % en un dia) tampoc no hi entren.

## Interfície web

```bash
python -m web                 # http://127.0.0.1:8000
python -m web --debug         # servidor de desenvolupament (recarrega el codi)
```

- **Cercador:** cerca per nom, marca o EAN (sense distingir accents ni majúscules), en català o en castellà: `llet` també troba *leche*, i `aceite` troba *oli*. Filtra per supermercat (productes presents a tots els marcats) i per productes a 2+ supermercats; ordena per nom, diferència de preu o preu. Cada fila mostra a quins supermercats es ven, el preu, el preu per kg/l i la promoció, i marca el més barat (per preu unitari quan tots el tenen).
- **Llindar de coincidència** (a la capçalera, de 0,40 a 1,00; per defecte 0,60): puntuació mínima de similitud del nom perquè un producte d'una altra cadena sense EAN comú es mostri com a *probable* (insígnia discontínua amb la puntuació). Es recorda en una galeta. Només canvia què es mostra: **no fusiona res**. Com que només Ametller publica EAN, la comparació entre Aldi, Mercadona i Bon Preu depèn sempre d'aquestes coincidències.
- **Fitxa de producte:** on es ven, nom i format a cada web, preus actuals (habitual, oferta, Club), possibles equivalents per sobre del llindar i històric de preus.
- **Revisió d'emparellaments:** les parelles per sobre del llindar, amb els botons *Mateix producte* (fusiona, com `matching.review`) i *Són diferents* (no es torna a suggerir).

Sense contrasenya el servidor no demana autenticació: per defecte només escolta a `127.0.0.1`. Si l'obres a la xarxa, defineix `COMPARADOR_WEB_PASSWORD` (i opcionalment `COMPARADOR_WEB_USER`, per defecte `comparador`) per activar l'autenticació HTTP bàsica. Com que no és HTTPS, no l'exposis a Internet.

## Execució amb Docker (servidor Linux)

Per executar el comparador en una altra màquina. El codi va dins la imatge; les dades queden **fora del contenidor**, en una carpeta del servidor (per defecte `./data`):

```
data/
├── db/preus.db     # base de dades SQLite
├── captures/       # captures crues gzip, per supermercat i dia
├── entrades/       # bústia de les importacions manuals (HAR de Mercadona)
└── logs/           # run_daily.log i cron.log
```

Instal·lació (cal Docker amb el connector `docker compose`):

```bash
git clone <repositori> comparador && cd comparador
cp .env.example .env      # ajusta COMPARADOR_DATA i posa-hi el resultat de `id -u` i `id -g`
docker compose build
./run_docker.sh --only aldi   # prova
```

L'usuari que executa `run_docker.sh` ha de poder fer servir Docker (grup `docker`).

Execució diària a les 06:00 (`crontab -e` al servidor):

```
CRON_TZ=Europe/Madrid
0 6 * * * /ruta/al/comparador/run_docker.sh
```

`CRON_TZ` funciona amb `cronie` (Fedora, Arch, RHEL). A Debian/Ubuntu el `cron` no l'entén: posa el servidor en hora de Barcelona (`sudo timedatectl set-timezone Europe/Madrid`) o ajusta l'hora del crontab. Dins el contenidor la zona horària ja és `Europe/Madrid`.

Altres comandes:

```bash
docker compose run --rm comparador python -m analysis.compare --cerca leche
docker compose run --rm comparador python -m matching.review      # interactiu
docker compose run --rm comparador python run_daily.py --reparse 2026-11-29
```

Servidor web (servei `web`, sempre engegat i reiniciat amb el servidor):

```bash
docker compose up -d web      # http://127.0.0.1:8000 al servidor
```

Per defecte només és accessible des del mateix servidor (túnel: `ssh -L 8000:localhost:8000 servidor`). Per obrir-lo a la xarxa local, posa `COMPARADOR_WEB_ADDR=0.0.0.0` i una `COMPARADOR_WEB_PASSWORD` a `.env`. El port es canvia amb `COMPARADOR_WEB_PORT`.

Actualitzar el codi: `git pull && docker compose build && docker compose up -d web`.

**Còpies de seguretat:** n'hi ha prou de copiar la carpeta de dades. Per copiar la base de dades sense risc mentre una execució escriu, fes servir `sqlite3 data/db/preus.db ".backup preus-$(date +%F).db"`. Les captures només creixen (un directori per dia), així que `rsync` és suficient.

## Dades

Base de dades SQLite a `db/preus.db` (esquema a [db/schema.sql](db/schema.sql)):

| Taula | Contingut |
|---|---|
| `supermercats` | Cadenes, codi postal i botiga de referència |
| `productes` | Producte canònic: nom, marca, EAN, unitat i quantitat normalitzades |
| `mapping` | SKU, nom i format originals de cada producte a cada cadena |
| `preus` | Un preu per producte, cadena, dia i tipus (`habitual`, `oferta`, `fidelitzacio`), en cèntims, amb preu per kg/l |
| `captures` | Cada fitxer descarregat i el resultat del parseig |
| `cua_revisio` | Coincidències pendents de revisió manual |
| `execucions` | Estat de cada cadena a cada execució |

Els imports es guarden en cèntims (enters). El preu unitari el calculem sempre nosaltres, després de normalitzar les unitats (g → kg, ml → l).

## Estructura

```
scrapers/      un mòdul per supermercat + base.py (descàrrega) i units.py (unitats)
importers/     importacions manuals (fitxers desats per l'usuari), sense xarxa
matching/      emparellament per similitud i revisió manual
db/            esquema i desament
analysis/      consultes amb pandas
tests/         tests sense connexió, amb fixtures de captures reals retallades
captures/      captures crues (no es versionen)
entrades/      bústia de les importacions manuals (no es versiona)
logs/          registres (no es versionen)
```

## Tests

```bash
pytest
```

No fan cap petició a Internet: les descàrregues se simulen amb `httpx.MockTransport` i fixtures reals retallades a `tests/fixtures/`.

## Afegir un supermercat

1. Inspecciona `robots.txt`, les condicions d'ús i una pàgina de prova. Documenta-ho a `<codi>.md` amb la mateixa estructura que els altres fitxers de notes.
2. Si no es pot fer sense saltar-se cap regla, deixa'l com a `DisabledScraper` amb el motiu.
3. Si es pot, crea `scrapers/<codi>.py` amb una subclasse de `Scraper` (`collect()` descarrega i desa; `parse()` extreu, sense xarxa) i registra-la a `scrapers/__init__.py`.
4. Afegeix una fixture retallada a `tests/fixtures/<codi>/` i els tests corresponents.
5. Actualitza la taula de [CLAUDE.md](CLAUDE.md) i la d'aquest README.
