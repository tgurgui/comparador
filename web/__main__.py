"""Run the web server.

    python -m web                         # http://127.0.0.1:8000
    python -m web --host 0.0.0.0 --port 8000
    python -m web --debug                 # Flask development server, reloads code
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from db.store import DEFAULT_DB_PATH
from web.app import create_app


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Servidor web del comparador")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--host", default=os.environ.get("COMPARADOR_WEB_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--debug", action="store_true", help="servidor de desenvolupament de Flask")
    args = parser.parse_args(argv)

    app = create_app(args.db)
    if args.debug:
        app.run(host=args.host, port=args.port, debug=True)
        return
    from waitress import serve

    print(f"Comparador web a http://{args.host}:{args.port}/ (base de dades: {args.db})")
    serve(app, host=args.host, port=args.port, threads=4)


if __name__ == "__main__":
    main()
