"""Daily orchestrator: runs every enabled scraper and records the status of each one.

    python run_daily.py                       # full run (all enabled chains)
    python run_daily.py --only aldi           # a single chain
    python run_daily.py --reparse 2026-11-29  # re-parse saved captures, no network

Manual importers (importers/) run like the scrapers but read the files the user
saved in entrades/<code>/ instead of the web.
"""

from __future__ import annotations

import argparse
import logging
import os
import sqlite3
import sys
from datetime import date, datetime
from pathlib import Path

from db.store import (
    DEFAULT_DB_PATH,
    connect,
    ensure_supermarket,
    finish_run,
    record_capture,
    start_run,
    store_products,
)
from importers import IMPORTERS
from importers.base import DEFAULT_INBOX, ManualImporter
from matching.similarity import queue_candidates
from scrapers import SCRAPERS
from scrapers.base import BlockedError, Fetcher, NoInputError, RobotsDisallowedError, Scraper, read_capture

ROOT = Path(__file__).resolve().parent
# Overridable so Docker can keep captures and logs on a host volume.
DEFAULT_CAPTURES = Path(os.environ.get("COMPARADOR_CAPTURES") or ROOT / "captures")
LOG_DIR = Path(os.environ.get("COMPARADOR_LOGS") or ROOT / "logs")

log = logging.getLogger("run_daily")

# Every source of prices, by chain code. An importer replaces a scraper of the same chain.
SOURCES: dict[str, type[Scraper]] = {**SCRAPERS, **IMPORTERS}


def capture_day(path: Path, default: date) -> date:
    """Prices are dated by the capture folder (captures/<code>/<YYYY-MM-DD>/)."""
    try:
        return date.fromisoformat(path.parent.name)
    except ValueError:
        return default


def capture_time(path: Path) -> str:
    return datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat(timespec="seconds")


def process_capture(
    conn: sqlite3.Connection, scraper: Scraper, supermarket_id: int, path: Path, taken_at: str
) -> tuple[int, bool]:
    """Parse one saved capture and store its prices. Returns (prices written, parsed ok)."""
    if scraper.is_index_capture(path):
        record_capture(conn, supermarket_id, path, taken_at, "index")
        conn.commit()
        return 0, True
    try:
        products = scraper.parse(read_capture(path))
    except Exception as exc:  # a broken page must not stop the rest of the chain
        log.error("%s: error de parseig a %s: %s", scraper.code, path.name, exc)
        record_capture(conn, supermarket_id, path, taken_at, "error", f"{type(exc).__name__}: {exc}")
        conn.commit()
        return 0, False
    capture_id = record_capture(
        conn, supermarket_id, path, taken_at, "ok" if products else "buit", n_products=len(products)
    )
    n = store_products(conn, supermarket_id, capture_day(path, scraper.run_date), products, capture_id)
    conn.commit()
    return n, True


def run_one(
    conn: sqlite3.Connection,
    cls: type[Scraper],
    fetcher: Fetcher | None,
    capture_root: Path,
    day: date,
    reparse: bool = False,
    inbox_root: Path | None = None,
) -> str:
    supermarket_id = ensure_supermarket(conn, cls)
    run_id = start_run(conn, supermarket_id)
    if not cls.enabled:
        log.info("%s: desactivat (%s)", cls.code, cls.disabled_reason)
        finish_run(conn, run_id, "desactivat", 0, 0, cls.disabled_reason)
        return "desactivat"

    if issubclass(cls, ManualImporter):
        scraper = cls(fetcher, capture_root, day, inbox_root=inbox_root)
    else:
        scraper = cls(fetcher, capture_root, day)
    n_captures = n_prices = parse_errors = 0
    status, error = "ok", None
    try:
        if reparse:
            paths = sorted(scraper.capture_dir.glob("*.gz"))
            if not paths:
                raise FileNotFoundError(f"No hi ha captures a {scraper.capture_dir}")
        else:
            paths = scraper.collect()
        for path in paths:
            n_captures += 1
            # The file's mtime: download time, or when the user loaded the page (imports).
            written, ok = process_capture(conn, scraper, supermarket_id, path, capture_time(path))
            n_prices += written
            if not ok:
                parse_errors += 1
    except NoInputError as exc:
        status, error = "sense_entrades", str(exc)
        log.info("%s: %s", cls.code, exc)
    except BlockedError as exc:
        status, error = "bloquejat", str(exc)
        log.error("%s: accés bloquejat, s'atura sense reintentar: %s", cls.code, exc)
    except RobotsDisallowedError as exc:
        status, error = "bloquejat", str(exc)
        log.error("%s: %s", cls.code, exc)
    except Exception as exc:
        status, error = "error", f"{type(exc).__name__}: {exc}"
        log.exception("%s: error inesperat", cls.code)
    else:
        problems = scraper.page_errors + ([f"{parse_errors} captures amb error de parseig"] if parse_errors else [])
        if problems:
            status, error = "parcial", "; ".join(problems[:20])
    if status in ("bloquejat", "error") and n_prices:
        status = "parcial"
    finish_run(conn, run_id, status, n_captures, n_prices, error)
    log.info("%s: %s — %d captures, %d preus", cls.code, status, n_captures, n_prices)
    return status


def setup_logging(verbose: bool) -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    handlers: list[logging.Handler] = [
        logging.StreamHandler(),
        logging.FileHandler(LOG_DIR / "run_daily.log", encoding="utf-8"),
    ]
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Execució diària del comparador de preus")
    parser.add_argument("--only", action="append", choices=sorted(SOURCES), help="només aquest supermercat")
    parser.add_argument("--reparse", metavar="AAAA-MM-DD", help="re-parseja les captures d'aquesta data sense connexió")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--captures", type=Path, default=DEFAULT_CAPTURES)
    parser.add_argument("--entrades", type=Path, default=DEFAULT_INBOX, help="bústia de les importacions manuals")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    setup_logging(args.verbose)
    day = date.fromisoformat(args.reparse) if args.reparse else date.today()
    codes = args.only or list(SOURCES)
    conn = connect(args.db)
    results: dict[str, str] = {}
    fetcher = None if args.reparse else Fetcher()
    try:
        for code in codes:
            results[code] = run_one(
                conn, SOURCES[code], fetcher, args.captures, day, bool(args.reparse), args.entrades
            )
        n = queue_candidates(conn)
        if n:
            log.info("%d possibles coincidències noves a la cua de revisió", n)
    finally:
        if fetcher:
            fetcher.close()
        conn.close()

    log.info("Resum: %s", ", ".join(f"{k}={v}" for k, v in results.items()))
    failed = [k for k, v in results.items() if v in ("error", "bloquejat")]
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
