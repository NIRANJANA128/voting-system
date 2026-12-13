"""Create or update an administrator account in the SecureVote database."""

from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from app.config import Config
from app.db import create_connection
from app.security import hash_password


def main() -> int:
    parser = argparse.ArgumentParser(description="Create a SecureVote administrator account.")
    parser.add_argument("--username", help="Admin username (e.g., admin)")
    parser.add_argument("--email", help="Admin email address")
    parser.add_argument("--full-name", help="Admin full name")
    parser.add_argument("--password", help="Admin password (omit to enter securely)")
    args = parser.parse_args()

    username = (args.username or input("Admin username [admin]: ").strip() or "admin")
    email = (args.email or input("Admin email [admin@securevote.local]: ").strip() or "admin@securevote.local")
    full_name = (args.full_name or input("Full name [Election Administrator]: ").strip() or "Election Administrator")
    password = args.password or getpass.getpass("Admin password (min 8 chars): ")

    if len(password) < 8:
        print("Error: Password must be at least 8 characters.", file=sys.stderr)
        return 1

    conn = create_connection(Config)
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT id FROM admins WHERE username = %s OR email = %s",
                (username, email),
            )
            existing = cursor.fetchone()
            pw_hash = hash_password(password)
            if existing:
                cursor.execute(
                    "UPDATE admins SET full_name = %s, email = %s, password_hash = %s WHERE id = %s",
                    (full_name, email, pw_hash, existing["id"]),
                )
                print(f"Updated existing admin account '{username}'.")
            else:
                cursor.execute(
                    "INSERT INTO admins (username, email, full_name, password_hash) VALUES (%s, %s, %s, %s)",
                    (username, email, full_name, pw_hash),
                )
                print(f"Created admin account '{username}' ({email}).")
        conn.commit()
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
