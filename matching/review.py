"""Manual review of candidate matches.

    python -m matching.review            # revisió interactiva
    python -m matching.review --llista   # només llista les pendents
"""

from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

from db.store import DEFAULT_DB_PATH, connect


def describe(conn: sqlite3.Connection, product_id: int) -> str:
    rows = conn.execute(
        """
        SELECT s.codi, m.nom_original, m.format_original,
               (SELECT preu FROM preus WHERE producte_id = m.producte_id AND supermercat_id = m.supermercat_id
                ORDER BY data DESC LIMIT 1) AS preu
        FROM mapping m JOIN supermercats s ON s.id = m.supermercat_id
        WHERE m.producte_id = ?
        """,
        (product_id,),
    ).fetchall()
    return " | ".join(
        f"[{r['codi']}] {r['nom_original']} ({r['format_original'] or '?'}) "
        f"{r['preu'] / 100:.2f} €" if r["preu"] is not None else f"[{r['codi']}] {r['nom_original']}"
        for r in rows
    )


def merge(conn: sqlite3.Connection, keep: int, drop: int) -> None:
    """Move every mapping and price of ``drop`` onto ``keep``.

    The ``drop`` row stays (without mappings) so the review history keeps its references.
    """
    with conn:
        conn.execute("UPDATE mapping SET producte_id = ?, verificat = 1 WHERE producte_id = ?", (keep, drop))
        # Different chains, so (producte, supermercat, data) never collides.
        conn.execute("UPDATE preus SET producte_id = ? WHERE producte_id = ?", (keep, drop))
        drop_ean = conn.execute("SELECT ean FROM productes WHERE id = ?", (drop,)).fetchone()["ean"]
        keep_ean = conn.execute("SELECT ean FROM productes WHERE id = ?", (keep,)).fetchone()["ean"]
        if drop_ean and not keep_ean:
            conn.execute("UPDATE productes SET ean = NULL WHERE id = ?", (drop,))
            conn.execute("UPDATE productes SET ean = ? WHERE id = ?", (drop_ean, keep))
        # Other pending suggestions for ``drop`` are obsolete; the next run re-suggests via ``keep``.
        conn.execute(
            "DELETE FROM cua_revisio WHERE estat = 'pendent' AND (producte_a = ? OR producte_b = ?)",
            (drop, drop),
        )


def set_status(conn: sqlite3.Connection, queue_id: int, status: str) -> None:
    conn.execute("UPDATE cua_revisio SET estat = ? WHERE id = ?", (status, queue_id))
    conn.commit()


def decide_pair(conn: sqlite3.Connection, a: int, b: int, same: bool, score: float = 0.0) -> int:
    """Record a manual decision on a pair (queued or not). Returns the surviving product id.

    ``same`` merges ``b`` into ``a`` (the lower id is kept); otherwise the pair is rejected and
    never suggested again.
    """
    a, b = min(a, b), max(a, b)
    status = "acceptat" if same else "rebutjat"
    conn.execute(
        """
        INSERT INTO cua_revisio (producte_a, producte_b, puntuacio, estat, creat)
        VALUES (?, ?, ?, ?, datetime('now', 'localtime'))
        ON CONFLICT (producte_a, producte_b) DO UPDATE SET estat = excluded.estat
        """,
        (a, b, score, status),
    )
    conn.commit()
    if same:
        merge(conn, a, b)
    return a


def pending(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM cua_revisio WHERE estat = 'pendent' ORDER BY puntuacio DESC"
    ).fetchall()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Revisió manual d'emparellaments")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--llista", action="store_true", help="només llista les pendents")
    args = parser.parse_args(argv)
    conn = connect(args.db)
    rows = pending(conn)
    if not rows:
        print("No hi ha coincidències pendents de revisió.")
        return
    print(f"{len(rows)} coincidències pendents.\n")
    for row in rows:
        print(f"#{row['id']}  puntuació {row['puntuacio']:.2f}")
        print(f"  A: {describe(conn, row['producte_a'])}")
        print(f"  B: {describe(conn, row['producte_b'])}")
        if args.llista:
            continue
        answer = input("  Mateix producte? [s]í / [n]o / [o]mitir / [q] sortir: ").strip().lower()
        if answer == "q":
            break
        if answer == "s":
            set_status(conn, row["id"], "acceptat")
            merge(conn, row["producte_a"], row["producte_b"])
            print("  → fusionats")
        elif answer == "n":
            set_status(conn, row["id"], "rebutjat")
            print("  → rebutjat")
        print()


if __name__ == "__main__":
    main()
