"""Initialize the SecureVote MySQL database from database/schema.sql (and optional seed.sql)."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import pymysql
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")


def execute_sql_file(cursor: pymysql.cursors.Cursor, sql_path: Path) -> None:
    raw = sql_path.read_text(encoding="utf-8")
    statements = []
    current = []
    for line in raw.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue
        current.append(line)
        if stripped.endswith(";"):
            statements.append("\n".join(current))
            current = []
    if current:
        statements.append("\n".join(current))

    for stmt in statements:
        cursor.execute(stmt)


def main() -> int:
    parser = argparse.ArgumentParser(description="Initialize SecureVote MySQL schema.")
    parser.add_argument("--seed", action="store_true", help="Also execute database/seed.sql.")
    args = parser.parse_args()

    host = os.environ.get("DB_HOST", "127.0.0.1")
    port = int(os.environ.get("DB_PORT", "3306"))
    user = os.environ.get("DB_USER", "root")
    password = os.environ.get("DB_PASSWORD", "")

    conn = pymysql.connect(
        host=host,
        port=port,
        user=user,
        password=password,
        charset="utf8mb4",
        autocommit=True,
    )
    try:
        with conn.cursor() as cursor:
            schema_file = ROOT_DIR / "database" / "schema.sql"
            print(f"Applying schema from {schema_file} ...")
            execute_sql_file(cursor, schema_file)
            print("Schema applied successfully.")
            if args.seed:
                seed_file = ROOT_DIR / "database" / "seed.sql"
                print(f"Applying seed SQL from {seed_file} ...")
                execute_sql_file(cursor, seed_file)
                print("Seed SQL applied successfully.")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
