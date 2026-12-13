"""Voter registration, lookup, and management queries."""

from __future__ import annotations

from typing import Any

from app.db import DuplicateEntryError, execute, query_all, query_one
from app.security import hash_password


def get_voter_by_id(voter_db_id: int) -> dict[str, Any] | None:
    return query_one(
        """
        SELECT id, full_name, voter_id, email, phone_number, is_eligible, created_at, updated_at
        FROM voters
        WHERE id = %s
        """,
        (voter_db_id,),
    )


def get_voter_by_login(identifier: str) -> dict[str, Any] | None:
    ident = identifier.strip()
    return query_one(
        """
        SELECT id, full_name, voter_id, email, phone_number, password_hash, is_eligible, created_at
        FROM voters
        WHERE LOWER(email) = LOWER(%s) OR voter_id = %s
        """,
        (ident, ident),
    )


def create_voter(
    full_name: str,
    voter_id: str,
    email: str,
    phone_number: str,
    password: str,
    is_eligible: bool = True,
) -> int:
    clean_voter_id = voter_id.strip()
    clean_email = email.strip().lower()
    existing = query_one(
        "SELECT id, voter_id, email FROM voters WHERE voter_id = %s OR LOWER(email) = %s",
        (clean_voter_id, clean_email),
    )
    if existing:
        if existing["voter_id"].lower() == clean_voter_id.lower():
            raise DuplicateEntryError("A voter with this Voter ID is already registered.")
        raise DuplicateEntryError("A voter with this Email Address is already registered.")

    pw_hash = hash_password(password)
    return execute(
        """
        INSERT INTO voters (full_name, voter_id, email, phone_number, password_hash, is_eligible)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (
            full_name.strip(),
            clean_voter_id,
            clean_email,
            phone_number.strip(),
            pw_hash,
            1 if is_eligible else 0,
        ),
    )


def list_voters(search: str = "", eligibility: str = "all") -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []

    if search.strip():
        like = f"%{search.strip()}%"
        clauses.append("(v.full_name LIKE %s OR v.voter_id LIKE %s OR v.email LIKE %s)")
        params.extend([like, like, like])

    if eligibility == "eligible":
        clauses.append("v.is_eligible = 1")
    elif eligibility == "ineligible":
        clauses.append("v.is_eligible = 0")

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return query_all(
        f"""
        SELECT
            v.id, v.full_name, v.voter_id, v.email, v.phone_number,
            v.is_eligible, v.created_at,
            COUNT(vr.id) AS elections_voted
        FROM voters v
        LEFT JOIN vote_receipts vr ON vr.voter_id = v.id
        {where_sql}
        GROUP BY v.id, v.full_name, v.voter_id, v.email, v.phone_number, v.is_eligible, v.created_at
        ORDER BY v.created_at DESC, v.id DESC
        """,
        tuple(params),
    )


def list_eligible_voters() -> list[dict[str, Any]]:
    return query_all(
        """
        SELECT id, full_name, voter_id, email, phone_number
        FROM voters
        WHERE is_eligible = 1
        ORDER BY full_name ASC
        """
    )


def update_voter(
    voter_db_id: int,
    full_name: str,
    voter_id: str,
    email: str,
    phone_number: str,
    is_eligible: bool,
) -> None:
    clean_voter_id = voter_id.strip()
    clean_email = email.strip().lower()
    conflict = query_one(
        """
        SELECT id, voter_id, email FROM voters
        WHERE (voter_id = %s OR LOWER(email) = %s) AND id != %s
        """,
        (clean_voter_id, clean_email, voter_db_id),
    )
    if conflict:
        if conflict["voter_id"].lower() == clean_voter_id.lower():
            raise DuplicateEntryError("Another voter already uses that Voter ID.")
        raise DuplicateEntryError("Another voter already uses that Email Address.")

    execute(
        """
        UPDATE voters
        SET full_name = %s, voter_id = %s, email = %s, phone_number = %s, is_eligible = %s
        WHERE id = %s
        """,
        (
            full_name.strip(),
            clean_voter_id,
            clean_email,
            phone_number.strip(),
            1 if is_eligible else 0,
            voter_db_id,
        ),
    )


def toggle_voter_eligibility(voter_db_id: int) -> bool:
    voter = get_voter_by_id(voter_db_id)
    if not voter:
        raise ValueError("Voter not found.")
    new_status = 0 if bool(voter["is_eligible"]) else 1
    execute("UPDATE voters SET is_eligible = %s WHERE id = %s", (new_status, voter_db_id))
    return bool(new_status)


def delete_voter(voter_db_id: int) -> None:
    execute("DELETE FROM voters WHERE id = %s", (voter_db_id,))
