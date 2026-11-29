"""Price comparison reports. Only verified prices (verificat = 1) are used.

    python -m analysis.compare                  # productes presents a 2+ supermercats
    python -m analysis.compare --cerca llet     # filtra per nom
    python -m analysis.compare --historic 123   # evolució d'un producte
    python -m analysis.compare --canvis 7       # canvis de preu dels últims 7 dies
"""

from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

import pandas as pd

from db.store import DEFAULT_DB_PATH, connect

# Latest price anyone can pay: habitual or an open offer (the lowest of both that day).
# Loyalty-card prices (fidelitzacio) are left out of the comparison.
_LATEST_SQL = """
WITH eligible AS (
    SELECT * FROM preus WHERE verificat = 1 AND tipus_preu IN ('habitual', 'oferta')
),
latest AS (
    SELECT producte_id, supermercat_id, MAX(data) AS data
    FROM eligible GROUP BY producte_id, supermercat_id
),
ranked AS (
    SELECT e.*, ROW_NUMBER() OVER (
        PARTITION BY e.producte_id, e.supermercat_id ORDER BY e.preu
    ) AS rn
    FROM eligible e JOIN latest l USING (producte_id, supermercat_id, data)
)
SELECT p.id AS producte_id, p.nom_canonic, p.unitat_base, p.quantitat_base,
       s.codi AS supermercat, pr.data, pr.preu / 100.0 AS preu,
       pr.preu_unitari / 100.0 AS preu_unitari, pr.tipus_preu, pr.oferta
FROM ranked pr
JOIN productes p ON p.id = pr.producte_id
JOIN supermercats s ON s.id = pr.supermercat_id
WHERE pr.rn = 1
"""


def latest_prices(conn: sqlite3.Connection, search: str | None = None) -> pd.DataFrame:
    df = pd.read_sql_query(_LATEST_SQL, conn)
    if search:
        df = df[df["nom_canonic"].str.contains(search, case=False, na=False)]
    return df


def comparison(conn: sqlite3.Connection, search: str | None = None, min_markets: int = 2) -> pd.DataFrame:
    """One row per product sold in ``min_markets``+ chains, a price column per chain."""
    df = latest_prices(conn, search)
    if df.empty:
        return df
    counts = df.groupby("producte_id")["supermercat"].nunique()
    df = df[df["producte_id"].isin(counts[counts >= min_markets].index)]
    if df.empty:
        return df
    table = df.pivot_table(
        index=["producte_id", "nom_canonic", "unitat_base", "quantitat_base"],
        columns="supermercat",
        values="preu",
        aggfunc="first",
    )
    table["mes_barat"] = table.idxmin(axis=1)
    table["diferencia_%"] = ((table.drop(columns="mes_barat").max(axis=1)
                              / table.drop(columns="mes_barat").min(axis=1) - 1) * 100).round(1)
    return table.reset_index().sort_values("diferencia_%", ascending=False)


def history(conn: sqlite3.Connection, product_id: int) -> pd.DataFrame:
    return pd.read_sql_query(
        """
        SELECT pr.data, s.codi AS supermercat, pr.preu / 100.0 AS preu,
               pr.preu_unitari / 100.0 AS preu_unitari, pr.tipus_preu, pr.oferta, pr.verificat
        FROM preus pr JOIN supermercats s ON s.id = pr.supermercat_id
        WHERE pr.producte_id = ? ORDER BY pr.data, s.codi
        """,
        conn,
        params=(product_id,),
    )


def recent_changes(conn: sqlite3.Connection, days: int = 7) -> pd.DataFrame:
    df = pd.read_sql_query(
        """
        SELECT p.id AS producte_id, p.nom_canonic, s.codi AS supermercat, pr.tipus_preu,
               pr.data, pr.preu
        FROM preus pr JOIN productes p ON p.id = pr.producte_id
        JOIN supermercats s ON s.id = pr.supermercat_id
        WHERE pr.verificat = 1 AND pr.data >= date('now', ?)
        ORDER BY pr.producte_id, s.codi, pr.tipus_preu, pr.data
        """,
        conn,
        params=(f"-{days} days",),
    )
    if df.empty:
        return df
    df["preu_anterior"] = df.groupby(["producte_id", "supermercat", "tipus_preu"])["preu"].shift()
    changed = df[df["preu_anterior"].notna() & (df["preu"] != df["preu_anterior"])].copy()
    changed["preu"] /= 100
    changed["preu_anterior"] /= 100
    changed["canvi_%"] = ((changed["preu"] / changed["preu_anterior"] - 1) * 100).round(1)
    return changed.sort_values("canvi_%")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Comparació de preus")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--cerca", help="text a buscar al nom del producte")
    parser.add_argument("--historic", type=int, metavar="ID", help="evolució del preu d'un producte")
    parser.add_argument("--canvis", type=int, metavar="DIES", help="canvis de preu dels últims dies")
    parser.add_argument("--tots", action="store_true", help="inclou productes d'un sol supermercat")
    args = parser.parse_args(argv)

    pd.set_option("display.width", 200)
    pd.set_option("display.max_rows", 200)
    pd.set_option("display.max_colwidth", 60)
    conn = connect(args.db)
    if args.historic:
        df = history(conn, args.historic)
    elif args.canvis:
        df = recent_changes(conn, args.canvis)
    elif args.tots:
        df = latest_prices(conn, args.cerca)
    else:
        df = comparison(conn, args.cerca)
    print("Sense resultats." if df.empty else df.to_string(index=False))


if __name__ == "__main__":
    main()
