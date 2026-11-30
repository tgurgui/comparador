import pytest

from tests.test_matching import _setup
from web.app import create_app
from web.catalog import Catalog, CatalogCache


@pytest.fixture
def client(db, tmp_path):
    _setup(db)
    db.commit()
    app = create_app(tmp_path / "test.db", password="")
    return app.test_client()


def _ids(db):
    a = db.execute("SELECT producte_id FROM mapping WHERE sku = 'A1'").fetchone()[0]
    b = db.execute("SELECT producte_id FROM mapping WHERE sku = 'B1'").fetchone()[0]
    return a, b


def test_search_is_accent_and_case_insensitive(db):
    _setup(db)
    cat = Catalog(db)
    assert [r.product.name for r in cat.search("LECHE milsani", None)] == ["Leche entera MILSANI®"]
    assert [r.product.name for r in cat.search("8436554500000", None)] == ["Leche entera Ametller Origen 1L"]
    # Catalan words find Spanish names (and the other way round).
    assert "Leche entera MILSANI®" in [r.product.name for r in cat.search("llet sencera", None)]


def test_threshold_controls_probable_matches(db):
    _setup(db)
    cat = Catalog(db)
    a, b = _ids(db)
    score = cat.candidates[a][0][0]
    # Above the threshold: the Aldi milk shows Ametller as a probable second chain.
    row = cat.row(cat.products[a], score)
    assert len(row.matches) == 2 and row.probable
    assert row.cheapest == db.execute("SELECT id FROM supermercats WHERE codi = 'aldi'").fetchone()[0]
    # A threshold above the score, or probable matches off: only its own chain.
    assert len(cat.row(cat.products[a], score + 0.01).matches) == 1
    assert len(cat.row(cat.products[a], None).matches) == 1
    # Comparable products (2+ chains) depend on the threshold; the pair appears once.
    assert len(cat.search("", score, min_markets=2)) == 1
    assert cat.search("", None, min_markets=2) == []


def test_pages_render(client, db):
    a, _ = _ids(db)
    for url in ["/", "/?q=leche&comparables=1", "/revisio", f"/producte/{a}", "/?llindar=0.9"]:
        assert client.get(url).status_code == 200, url
    assert client.get("/producte/999999").status_code == 404
    aldi = db.execute("SELECT id FROM supermercats WHERE codi = 'aldi'").fetchone()[0]
    r = client.get(f"/?super={aldi}&llindar=0.4")
    assert r.status_code == 200 and "presents a Aldi" in r.get_data(as_text=True)


def test_threshold_is_remembered_in_a_cookie(client):
    r = client.get("/?llindar=0.85")
    assert "llindar=0.85" in r.headers["Set-Cookie"]
    assert 'value="0.85"' in client.get("/revisio").get_data(as_text=True)


def test_confirm_merges_and_reject_hides(client, db):
    a, b = _ids(db)
    assert "Leche entera Ametller" in client.get("/revisio?llindar=0.4").get_data(as_text=True)
    r = client.post("/decisio", data={"a": a, "b": b, "decisio": "diferent", "tornar": "/revisio"})
    assert r.status_code == 302
    assert db.execute("SELECT estat FROM cua_revisio").fetchone()[0] == "rebutjat"
    assert "No hi ha parelles" in client.get("/revisio?llindar=0.4").get_data(as_text=True)

    db.execute("UPDATE cua_revisio SET estat = 'pendent'")
    db.commit()
    client.post("/decisio", data={"a": a, "b": b, "decisio": "mateix"})
    assert db.execute("SELECT COUNT(DISTINCT supermercat_id) FROM mapping WHERE producte_id = ?", (a,)).fetchone()[0] == 2
    assert db.execute("SELECT estat FROM cua_revisio").fetchone()[0] == "acceptat"
    # The merged product redirects to the one that was kept.
    assert client.get(f"/producte/{b}").status_code == 302


def test_cross_site_post_is_refused(client, db):
    a, b = _ids(db)
    r = client.post("/decisio", data={"a": a, "b": b, "decisio": "mateix"}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403
    assert db.execute("SELECT COUNT(*) FROM cua_revisio WHERE estat = 'acceptat'").fetchone()[0] == 0


def test_basic_auth(db, tmp_path):
    _setup(db)
    db.commit()
    client = create_app(tmp_path / "test.db", user="jo", password="secret").test_client()
    assert client.get("/").status_code == 401
    assert client.get("/", auth=("jo", "secret")).status_code == 200


def test_cache_reuses_pairs_after_a_merge(db, tmp_path, monkeypatch):
    _setup(db)
    db.commit()
    cache = CatalogCache(tmp_path / "test.db")
    calls = []
    import web.catalog as catalog

    real = catalog.find_candidates
    monkeypatch.setattr(catalog, "find_candidates", lambda *a, **k: calls.append(1) or real(*a, **k))
    cat = cache.get(db)
    a, b = _ids(db)
    assert b in [pid for _, pid in cat.candidates[a]]
    from matching.review import decide_pair

    decide_pair(db, a, b, True)
    cache.merged(db, a, b)
    cat = cache.get(db)
    assert len(calls) == 1  # not recomputed
    assert len(cat.products[a].offers) == 2
    assert b not in cat.products
    assert all(pid != a for _, pid in cat.candidates.get(a, []))
