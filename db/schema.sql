-- Esquema del comparador de preus. Imports en cèntims (enters), dates ISO 8601.

CREATE TABLE IF NOT EXISTS supermercats (
    id              INTEGER PRIMARY KEY,
    codi            TEXT NOT NULL UNIQUE,
    nom             TEXT NOT NULL,
    codi_postal_ref TEXT,
    botiga_ref      TEXT
);

CREATE TABLE IF NOT EXISTS productes (
    id             INTEGER PRIMARY KEY,
    nom_canonic    TEXT NOT NULL,
    marca          TEXT,
    ean            TEXT UNIQUE,
    categoria      TEXT,
    unitat_base    TEXT CHECK (unitat_base IN ('kg', 'l', 'unitat')),
    quantitat_base REAL            -- quantitat del format en unitat_base (500 g -> 0.5)
);

CREATE TABLE IF NOT EXISTS mapping (
    producte_id    INTEGER NOT NULL REFERENCES productes(id),
    supermercat_id INTEGER NOT NULL REFERENCES supermercats(id),
    sku            TEXT NOT NULL,
    nom_original   TEXT NOT NULL,
    ean_original   TEXT,
    verificat      INTEGER NOT NULL DEFAULT 0,  -- 1 quan l'emparellament s'ha confirmat (EAN o revisió manual)
    format_original TEXT,
    url            TEXT,
    PRIMARY KEY (supermercat_id, sku)
);
CREATE INDEX IF NOT EXISTS idx_mapping_producte ON mapping(producte_id);

CREATE TABLE IF NOT EXISTS captures (
    id             INTEGER PRIMARY KEY,
    supermercat_id INTEGER NOT NULL REFERENCES supermercats(id),
    data           TEXT NOT NULL,       -- data i hora ISO 8601 de la descàrrega
    ruta           TEXT NOT NULL UNIQUE,
    estat_parser   TEXT NOT NULL,       -- ok, buit, error, index
    error          TEXT,
    n_productes    INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS preus (
    producte_id    INTEGER NOT NULL REFERENCES productes(id),
    supermercat_id INTEGER NOT NULL REFERENCES supermercats(id),
    data           TEXT NOT NULL,       -- AAAA-MM-DD
    preu           INTEGER NOT NULL,    -- cèntims
    preu_unitari   INTEGER,             -- cèntims per kg, l o unitat; NULL si el format no es pot interpretar
    tipus_preu     TEXT NOT NULL CHECK (tipus_preu IN ('habitual', 'oferta', 'fidelitzacio')),
    oferta         TEXT,                -- text de la promoció (p. ex. "2x4€", "PRECIO CLUB"), o NULL
    font_captura   INTEGER REFERENCES captures(id),
    verificat      INTEGER NOT NULL DEFAULT 1,  -- 0 = valor sospitós (canvi > 50 %), fora de l'anàlisi
    PRIMARY KEY (producte_id, supermercat_id, data, tipus_preu)
);

-- Coincidències dubtoses entre supermercats (sense EAN). Mai no es confirmen automàticament.
CREATE TABLE IF NOT EXISTS cua_revisio (
    id          INTEGER PRIMARY KEY,
    producte_a  INTEGER NOT NULL REFERENCES productes(id),
    producte_b  INTEGER NOT NULL REFERENCES productes(id),
    puntuacio   REAL NOT NULL,
    estat       TEXT NOT NULL DEFAULT 'pendent' CHECK (estat IN ('pendent', 'acceptat', 'rebutjat')),
    creat       TEXT NOT NULL,
    UNIQUE (producte_a, producte_b)
);

-- Registre de cada execució per supermercat.
CREATE TABLE IF NOT EXISTS execucions (
    id             INTEGER PRIMARY KEY,
    supermercat_id INTEGER NOT NULL REFERENCES supermercats(id),
    inici          TEXT NOT NULL,
    fi             TEXT,
    estat          TEXT NOT NULL,       -- ok, parcial, error, bloquejat, desactivat
    n_captures     INTEGER NOT NULL DEFAULT 0,
    n_preus        INTEGER NOT NULL DEFAULT 0,
    error          TEXT
);
