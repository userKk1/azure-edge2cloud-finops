"""Charge data/entreprise/*.csv dans PostgreSQL.

Usage :
  python postgres/load_data.py --entetes   # affiche les en-têtes, sans base
  python postgres/load_data.py             # crée les tables et charge
Attention : le chargement vide les tables avant de les remplir.
"""
import csv
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
DATA_DIR = Path(os.getenv("DATA_DIR", ROOT / "data" / "entreprise"))
DELIMITER = os.getenv("CSV_DELIMITER", ",")

# table -> fichier CSV, dans l'ordre imposé par les clés étrangères
FICHIERS = {
    "utilisateurs": "utilisateurs.csv",
    "departements": "departements.csv",
    "catalogue_sku": "catalogue_sku.csv",
    "paliers_disque": "paliers_disque.csv",
    "vms": "vms.csv",
    "budgets": "budgets.csv",
    "lignes_focus": "billing_focus_2026.csv",
    "tarifs_vms": "tarifs_vms.csv",
    "tarifs_disque": "tarifs_disque.csv"

}


def lire_entete(f):
    return [c.strip().lower() for c in next(csv.reader([f.readline()], delimiter=DELIMITER))]


def afficher_entetes():
    for path in sorted(DATA_DIR.glob("*.csv")):
        with path.open(encoding="utf-8-sig", newline="") as f:
            print(path.name)
            for _ in range(4):
                print("   ", f.readline().rstrip())


def charger():
    import psycopg
    from psycopg import sql

    manquants = [n for n in FICHIERS.values() if not (DATA_DIR / n).is_file()]
    if manquants:
        sys.exit(f"Fichiers absents de {DATA_DIR} : {', '.join(manquants)}")

    # une seule transaction : tout est chargé, ou rien
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn, conn.cursor() as cur:
        cur.execute((ROOT / "postgres" / "schema.sql").read_text(encoding="utf-8"))
        cur.execute(sql.SQL("TRUNCATE {} RESTART IDENTITY").format(
            sql.SQL(", ").join(map(sql.Identifier, FICHIERS))))

        for table, nom in FICHIERS.items():
            with (DATA_DIR / nom).open(encoding="utf-8-sig", newline="") as f:
                colonnes = lire_entete(f)
                requete = sql.SQL(
                    "COPY {} ({}) FROM STDIN WITH (FORMAT csv, DELIMITER {})"
                ).format(
                    sql.Identifier(table),
                    sql.SQL(", ").join(map(sql.Identifier, colonnes)),
                    sql.Literal(DELIMITER),
                )
                with cur.copy(requete) as copy:
                    while bloc := f.read(65536):
                        copy.write(bloc)
            print(f"{table}: {cur.rowcount} lignes")


if __name__ == "__main__":
    afficher_entetes() if "--entetes" in sys.argv else charger()