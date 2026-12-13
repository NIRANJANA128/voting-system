"""Candidate CRUD and election association queries."""

from __future__ import annotations

from typing import Any

from app.db import DuplicateEntryError, execute, query_all, query_one


def list_candidates(election_id: int | None = None) -> list[dict[str, Any]]:
    if election_id is not None:
        return query_all(
            """
            SELECT c.id, c.candidate_code, c.election_id, c.full_name, c.party_name,
                   c.description, c.profile_image, c.created_at,
                   e.title AS election_title
            FROM candidates c
            JOIN elections e ON e.id = c.election_id
            WHERE c.election_id = %s
            ORDER BY c.full_name ASC, c.id ASC
            """,
            (election_id,),
        )
    return query_all(
        """
        SELECT c.id, c.candidate_code, c.election_id, c.full_name, c.party_name,
               c.description, c.profile_image, c.created_at,
               e.title AS election_title
        FROM candidates c
        JOIN elections e ON e.id = c.election_id
        ORDER BY e.start_date DESC, c.full_name ASC
        """
    )


def get_candidate_by_id(candidate_id: int) -> dict[str, Any] | None:
    return query_one(
        """
        SELECT c.id, c.candidate_code, c.election_id, c.full_name, c.party_name,
               c.description, c.profile_image, c.created_at,
               e.title AS election_title
        FROM candidates c
        JOIN elections e ON e.id = c.election_id
        WHERE c.id = %s
        """,
        (candidate_id,),
    )


def get_candidate_for_election(candidate_id: int, election_id: int) -> dict[str, Any] | None:
    return query_one(
        """
        SELECT id, candidate_code, election_id, full_name, party_name, description, profile_image
        FROM candidates
        WHERE id = %s AND election_id = %s
        """,
        (candidate_id, election_id),
    )


def create_candidate(
    candidate_code: str,
    election_id: int,
    full_name: str,
    party_name: str | None,
    description: str,
    profile_image: str | None = None,
) -> int:
    clean_code = candidate_code.strip()
    existing = query_one(
        "SELECT id FROM candidates WHERE election_id = %s AND candidate_code = %s",
        (election_id, clean_code),
    )
    if existing:
        raise DuplicateEntryError(
            f"Candidate ID '{clean_code}' already exists in this election."
        )
    return execute(
        """
        INSERT INTO candidates (
            candidate_code, election_id, full_name, party_name, description, profile_image
        )
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (
            clean_code,
            election_id,
            full_name.strip(),
            party_name.strip() if party_name and party_name.strip() else None,
            description.strip(),
            profile_image,
        ),
    )


def update_candidate(
    candidate_id: int,
    candidate_code: str,
    election_id: int,
    full_name: str,
    party_name: str | None,
    description: str,
    profile_image: str | None = None,
    replace_image: bool = False,
) -> None:
    clean_code = candidate_code.strip()
    conflict = query_one(
        """
        SELECT id FROM candidates
        WHERE election_id = %s AND candidate_code = %s AND id != %s
        """,
        (election_id, clean_code, candidate_id),
    )
    if conflict:
        raise DuplicateEntryError(
            f"Candidate ID '{clean_code}' is already assigned to another candidate in this election."
        )

    if replace_image:
        execute(
            """
            UPDATE candidates
            SET candidate_code = %s, election_id = %s, full_name = %s,
                party_name = %s, description = %s, profile_image = %s
            WHERE id = %s
            """,
            (
                clean_code,
                election_id,
                full_name.strip(),
                party_name.strip() if party_name and party_name.strip() else None,
                description.strip(),
                profile_image,
                candidate_id,
            ),
        )
    else:
        execute(
            """
            UPDATE candidates
            SET candidate_code = %s, election_id = %s, full_name = %s,
                party_name = %s, description = %s
            WHERE id = %s
            """,
            (
                clean_code,
                election_id,
                full_name.strip(),
                party_name.strip() if party_name and party_name.strip() else None,
                description.strip(),
                candidate_id,
            ),
        )


def delete_candidate(candidate_id: int) -> None:
    execute("DELETE FROM candidates WHERE id = %s", (candidate_id,))
