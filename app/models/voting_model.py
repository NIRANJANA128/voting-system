"""Transactional voting operations, participation receipts, and results aggregation."""

from __future__ import annotations

import secrets
from datetime import datetime
from typing import Any

from app.db import DuplicateEntryError, query_all, query_one, transaction
from app.models.election_model import compute_election_status, parse_datetime


class VotingError(Exception):
    """Domain error raised when a vote cannot be accepted."""


class AlreadyVotedError(VotingError):
    """Raised when a voter attempts to vote more than once in the same election."""


def has_voter_voted(election_id: int, voter_db_id: int) -> dict[str, Any] | None:
    return query_one(
        """
        SELECT vr.id, vr.election_id, vr.voter_id, vr.reference_number, vr.submitted_at,
               e.title AS election_title
        FROM vote_receipts vr
        JOIN elections e ON e.id = vr.election_id
        WHERE vr.election_id = %s AND vr.voter_id = %s
        """,
        (election_id, voter_db_id),
    )


def get_voter_receipts(voter_db_id: int) -> list[dict[str, Any]]:
    return query_all(
        """
        SELECT vr.election_id, vr.reference_number, vr.submitted_at,
               e.title AS election_title
        FROM vote_receipts vr
        JOIN elections e ON e.id = vr.election_id
        WHERE vr.voter_id = %s
        ORDER BY vr.submitted_at DESC
        """,
        (voter_db_id,),
    )


def get_receipt_by_reference(
    reference_number: str, voter_db_id: int
) -> dict[str, Any] | None:
    return query_one(
        """
        SELECT vr.id, vr.election_id, vr.voter_id, vr.reference_number, vr.submitted_at,
               e.title AS election_title, e.end_date
        FROM vote_receipts vr
        JOIN elections e ON e.id = vr.election_id
        WHERE vr.reference_number = %s AND vr.voter_id = %s
        """,
        (reference_number.strip(), voter_db_id),
    )


def _generate_reference_number(now: datetime) -> str:
    # Random hex token guarantees the reference number reveals nothing about the candidate.
    return f"SV-{now.strftime('%Y%m%d')}-{secrets.token_hex(5).upper()}"


def cast_vote(election_id: int, voter_db_id: int, candidate_id: int) -> dict[str, Any]:
    """Record a single vote atomically inside a database transaction.

    Enforces:
    1. Voter exists and is eligible.
    2. Election exists, is active, and current time is within [start_date, end_date).
    3. Candidate belongs to the election.
    4. Voter has not already voted in this election (enforced via row check AND
       UNIQUE KEY `uq_one_vote_per_voter_election` on `vote_receipts`).
    5. Voter participation (`vote_receipts`) is stored separately from confidential
       ballot records (`votes`).
    """
    now = datetime.now().replace(microsecond=0)

    try:
        with transaction() as cursor:
            cursor.execute(
                """
                SELECT id, title, start_date, end_date, is_active
                FROM elections
                WHERE id = %s
                FOR UPDATE
                """,
                (election_id,),
            )
            election = cursor.fetchone()
            if not election:
                raise VotingError("The selected election does not exist.")

            start_dt = parse_datetime(election["start_date"])
            end_dt = parse_datetime(election["end_date"])
            if not bool(election["is_active"]):
                raise VotingError("Voting is currently inactive for this election.")
            if now < start_dt:
                raise VotingError("Voting for this election has not started yet.")
            if now >= end_dt:
                raise VotingError("This election has already closed. Voting is no longer permitted.")

            cursor.execute(
                "SELECT id, is_eligible FROM voters WHERE id = %s FOR UPDATE",
                (voter_db_id,),
            )
            voter = cursor.fetchone()
            if not voter or not bool(voter["is_eligible"]):
                raise VotingError("Your voter account is not eligible to vote.")

            cursor.execute(
                "SELECT id FROM candidates WHERE id = %s AND election_id = %s",
                (candidate_id, election_id),
            )
            candidate = cursor.fetchone()
            if not candidate:
                raise VotingError("Selected candidate is invalid for this election.")

            cursor.execute(
                """
                SELECT reference_number
                FROM vote_receipts
                WHERE election_id = %s AND voter_id = %s
                FOR UPDATE
                """,
                (election_id, voter_db_id),
            )
            existing_receipt = cursor.fetchone()
            if existing_receipt:
                raise AlreadyVotedError(
                    "You have already submitted a ballot for this election."
                )

            reference_number = _generate_reference_number(now)
            submitted_str = now.strftime("%Y-%m-%d %H:%M:%S")

            # Insert participation receipt first so DB UNIQUE constraint blocks any race
            cursor.execute(
                """
                INSERT INTO vote_receipts (election_id, voter_id, reference_number, submitted_at)
                VALUES (%s, %s, %s, %s)
                """,
                (election_id, voter_db_id, reference_number, submitted_str),
            )

            # Store ballot separately without any voter_id reference
            cursor.execute(
                """
                INSERT INTO votes (election_id, candidate_id, cast_at)
                VALUES (%s, %s, %s)
                """,
                (election_id, candidate_id, submitted_str),
            )
    except DuplicateEntryError as exc:
        raise AlreadyVotedError(
            "You have already submitted a ballot for this election."
        ) from exc

    return {
        "election_id": election_id,
        "election_title": election["title"],
        "reference_number": reference_number,
        "submitted_at": now,
    }


def get_election_results(election_id: int) -> dict[str, Any] | None:
    """Aggregate voter turnout and per-candidate vote totals for an election."""
    election_row = query_one(
        """
        SELECT id, title, description, voting_instructions, start_date, end_date, is_active
        FROM elections
        WHERE id = %s
        """,
        (election_id,),
    )
    if not election_row:
        return None

    election = compute_election_status(election_row)
    voter_totals = query_one(
        """
        SELECT
            COUNT(*) AS total_registered_voters,
            COALESCE(SUM(CASE WHEN is_eligible = 1 THEN 1 ELSE 0 END), 0) AS total_eligible_voters
        FROM voters
        """
    ) or {"total_registered_voters": 0, "total_eligible_voters": 0}

    cast_row = query_one(
        "SELECT COUNT(*) AS total_votes_cast FROM votes WHERE election_id = %s",
        (election_id,),
    ) or {"total_votes_cast": 0}

    total_registered = int(voter_totals["total_registered_voters"] or 0)
    total_eligible = int(voter_totals["total_eligible_voters"] or 0)
    total_cast = int(cast_row["total_votes_cast"] or 0)

    participation_pct = (
        round((total_cast / total_registered) * 100, 2) if total_registered > 0 else 0.0
    )

    candidate_rows = query_all(
        """
        SELECT
            c.id, c.candidate_code, c.full_name, c.party_name, c.profile_image,
            COUNT(v.id) AS vote_count
        FROM candidates c
        LEFT JOIN votes v ON v.candidate_id = c.id AND v.election_id = c.election_id
        WHERE c.election_id = %s
        GROUP BY c.id, c.candidate_code, c.full_name, c.party_name, c.profile_image
        ORDER BY vote_count DESC, c.full_name ASC
        """,
        (election_id,),
    )

    candidates_results: list[dict[str, Any]] = []
    for row in candidate_rows:
        count = int(row["vote_count"] or 0)
        share_pct = round((count / total_cast) * 100, 2) if total_cast > 0 else 0.0
        item = dict(row)
        item["vote_count"] = count
        item["vote_percentage"] = share_pct
        candidates_results.append(item)

    top_votes = candidates_results[0]["vote_count"] if candidates_results else 0
    winners = [
        c for c in candidates_results if top_votes > 0 and c["vote_count"] == top_votes
    ]

    return {
        "election": election,
        "total_registered_voters": total_registered,
        "total_eligible_voters": total_eligible,
        "total_votes_cast": total_cast,
        "participation_percentage": participation_pct,
        "candidates": candidates_results,
        "winners": winners,
        "is_tie": len(winners) > 1,
    }
