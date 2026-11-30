"""Web interface over the price database: search, products per chain, match threshold, review."""

from __future__ import annotations

import hmac
import os
from pathlib import Path
from urllib.parse import urlsplit

from flask import Flask, abort, g, redirect, render_template, request, url_for

from analysis.compare import history
from db.store import DEFAULT_DB_PATH, connect
from matching.review import decide_pair
from web.catalog import DEFAULT_THRESHOLD, SCORE_FLOOR, CatalogCache

PAGE_SIZE = 50
THRESHOLD_COOKIE = "llindar"


def create_app(db_path: Path | str = DEFAULT_DB_PATH, user: str | None = None, password: str | None = None) -> Flask:
    app = Flask(__name__)
    db_path = Path(db_path)
    cache = CatalogCache(db_path)
    user = user if user is not None else os.environ.get("COMPARADOR_WEB_USER", "comparador")
    password = password if password is not None else os.environ.get("COMPARADOR_WEB_PASSWORD") or None

    def conn():
        if "conn" not in g:
            g.conn = connect(db_path)
        return g.conn

    @app.teardown_appcontext
    def close_conn(_exc):
        c = g.pop("conn", None)
        if c is not None:
            c.close()

    @app.before_request
    def guard():
        # Optional HTTP basic auth (COMPARADOR_WEB_PASSWORD), for access from other machines.
        if password:
            auth = request.authorization
            ok = (
                auth is not None
                and hmac.compare_digest(auth.username or "", user)
                and hmac.compare_digest(auth.password or "", password)
            )
            if not ok:
                return ("Cal autenticació.", 401, {"WWW-Authenticate": 'Basic realm="comparador"'})
        # Forms that change data must come from this same site.
        if request.method == "POST":
            origin = request.headers.get("Origin") or request.headers.get("Referer")
            if origin and urlsplit(origin).netloc != request.host:
                abort(403)

    def threshold() -> float:
        raw = request.args.get("llindar") or request.cookies.get(THRESHOLD_COOKIE)
        try:
            value = float(raw) if raw else DEFAULT_THRESHOLD
        except ValueError:
            value = DEFAULT_THRESHOLD
        return min(max(value, SCORE_FLOOR), 1.0)

    @app.context_processor
    def common():
        return {"threshold": threshold(), "score_floor": SCORE_FLOOR, "default_threshold": DEFAULT_THRESHOLD}

    @app.after_request
    def remember_threshold(response):
        if "llindar" in request.args:
            response.set_cookie(THRESHOLD_COOKIE, f"{threshold():.2f}", max_age=365 * 86400, samesite="Lax")
        return response

    @app.template_filter("euros")
    def euros(cents: int | None) -> str:
        if cents is None:
            return "–"
        return f"{cents / 100:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")

    @app.template_filter("short")
    def short(name: str) -> str:
        """'Bon Preu (Bonpreu i Esclat)' -> 'Bon Preu': fits table headers and badges."""
        return name.split(" (")[0]

    @app.template_filter("unit_label")
    def unit_label(unit: str | None) -> str:
        return {"kg": "/kg", "l": "/l", "unitat": "/u"}.get(unit or "", "")

    @app.route("/")
    def index():
        cat = cache.get(conn())
        query = request.args.get("q", "").strip()
        # The form sends a hidden "0" plus the checkbox "1"; with no form at all, include them.
        probable = "1" in request.args.getlist("probables") or "probables" not in request.args
        min_markets = 2 if request.args.get("comparables") == "1" else 1
        selected = {int(m) for m in request.args.getlist("super") if m.isdigit() and int(m) in cat.markets}
        sort = request.args.get("ordre", "nom")
        rows = cat.search(query, threshold() if probable else None, selected, min_markets, sort)
        page = max(request.args.get("pagina", 1, type=int), 1)
        pages = max((len(rows) - 1) // PAGE_SIZE + 1, 1)
        return render_template(
            "index.html",
            cat=cat,
            rows=rows[(page - 1) * PAGE_SIZE : page * PAGE_SIZE],
            total=len(rows),
            page=page,
            pages=pages,
            query=query,
            probable=probable,
            comparables=min_markets == 2,
            selected=selected,
            selected_names=[m["nom"] for mid, m in cat.markets.items() if mid in selected],
            sort=sort,
        )

    @app.route("/producte/<int:product_id>")
    def product(product_id: int):
        cat = cache.get(conn())
        prod = cat.products.get(product_id)
        if prod is None:
            # A product merged into another one has no mappings left; follow it if we can.
            row = conn().execute(
                """
                SELECT producte_a FROM cua_revisio WHERE producte_b = ? AND estat = 'acceptat'
                """,
                (product_id,),
            ).fetchone()
            if row and row[0] in cat.products:
                return redirect(url_for("product", product_id=row[0]))
            abort(404)
        candidates = [
            (s, cat.products[pid]) for s, pid in cat.candidates.get(prod.id, []) if s >= threshold()
        ]
        hist = history(conn(), product_id)
        return render_template(
            "product.html",
            cat=cat,
            prod=prod,
            row=cat.row(prod, None),
            candidates=candidates,
            market_names={m["codi"]: m["nom"] for m in cat.markets.values()},
            history=hist.sort_values(["data", "supermercat"], ascending=[False, True]).to_dict("records"),
        )

    @app.route("/revisio")
    def review():
        cat = cache.get(conn())
        query = request.args.get("q", "").strip()
        pairs = cat.pairs(threshold(), query)
        page = max(request.args.get("pagina", 1, type=int), 1)
        pages = max((len(pairs) - 1) // PAGE_SIZE + 1, 1)
        return render_template(
            "review.html",
            cat=cat,
            pairs=pairs[(page - 1) * PAGE_SIZE : page * PAGE_SIZE],
            total=len(pairs),
            page=page,
            pages=pages,
            query=query,
        )

    @app.post("/decisio")
    def decide():
        try:
            a, b = int(request.form["a"]), int(request.form["b"])
            score = float(request.form.get("puntuacio", 0))
        except (KeyError, ValueError):
            abort(400)
        same = request.form.get("decisio") == "mateix"
        cat = cache.get(conn())
        if a not in cat.products or b not in cat.products or a == b:
            abort(400)
        if set(cat.products[a].offers) & set(cat.products[b].offers):
            abort(400)  # same chain on both sides: never the same product
        keep = decide_pair(conn(), a, b, same, score)
        if same:
            cache.merged(conn(), keep, b if keep == a else a)
        else:
            cache.invalidate()
        back = request.form.get("tornar") or url_for("review")
        if urlsplit(back).netloc or not back.startswith("/"):
            back = url_for("review")
        if same and back.startswith("/producte/"):
            back = url_for("product", product_id=keep)
        return redirect(back)

    return app

