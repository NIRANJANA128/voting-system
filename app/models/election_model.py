"""Election CRUD, lifecycle status calculation, and timeline checks."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from app.db import execute, query_all, query_one


def parse_datetime(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value
    text = str(value).strip().replace("T", " ")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    raise ValueError(f"Invalid datetime format: {value}")


def compute_election_status(election: dict[str, Any], now: datetime | None = None) -> dict[str, Any]:
    """Attach computed status flags based on active flag and start/end window."""
    current = now or datetime.now()
    start_dt = parse_datetime(election["start_date"])
    end_dt = parse_datetime(election["end_date"])
    is_active = bool(election["is_active"])

    if current >= end_dt:
        status = "CLOSED"
        status_label = "Closed"
        badge_class = "secondary"
    elif is_active and start_dt <= current < end_dt:
        status = "ACTIVE"
        status_label = "Active"
        badge_class = "success"
    elif is_active and current < start_dt:
        status = "UPCOMING"
        status_label = "Upcoming"
        badge_class = "info"
    else:
        status = "INACTIVE"
        status_label = "Inactive"
        badge_class = "warning"

    enriched = dict(election)
    enriched["start_date_dt"] = start_dt
    enriched["end_date_dt"] = end_dt
    enriched["status"] = status
    enriched["status_label"] = status_label
    enriched["badge_class"] = badge_class
    enriched["is_voting_open"] = status == "ACTIVE"
    enriched["is_results_published"] = status == "CLOSED"
    return enriched


def list_elections() -> list[dict[str, Any]]:
    rows = query_all(
        """
        SELECT
            e.id, e.title, e.description, e.voting_instructions,
            e.start_date, e.end_date, e.is_active, e.created_by, e.created_at,
            (SELECT COUNT(*) FROM candidates c WHERE c.election_id = e.id) AS candidate_count,
            (SELECT COUNT(*) FROM vote_receipts vr WHERE vr.election_id = e.id) AS vote_count
        FROM elections e
        ORDER BY e.start_date DESC, e.id DESC
        """
    )
    now = datetime.now()
    return [compute_election_status(row, now) for row in rows]


def get_election_by_id(election_id: int) -> dict[str, Any] | None:
    row = query_one(
        """
        SELECT
            e.id, e.title, e.description, e.voting_instructions,
            e.start_date, e.end_date, e.is_active, e.created_by, e.created_at,
            (SELECT COUNT(*) FROM candidates c WHERE c.election_id = e.id) AS candidate_count,
            (SELECT COUNT(*) FROM vote_receipts vr WHERE vr.election_id = e.id) AS vote_count
        FROM elections e
        WHERE e.id = %s
        """,
        (election_id,),
    )
    return compute_election_status(row) if row else None


def create_election(
    title: str,
    description: str,
    voting_instructions: str,
    start_date: datetime,
    end_date: datetime,
    is_active: bool,
    created_by: int | None,
) -> int:
    if end_date <= start_date:
        raise ValueError("Election end date must be after the start date.")
    return execute(
        """
        INSERT INTO elections (
            title, description, voting_instructions, start_date, end_date, is_active, created_by
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (
            title.strip(),
            description.strip(),
            voting_instructions.strip(),
            start_date.strftime("%Y-%m-%d %H:%M:%S"),
            end_date.strftime("%Y-%m-%d %H:%M:%S"),
            1 if is_active else 0,
            created_by,
        ),
    )


def update_election(
    election_id: int,
    title: str,
    description: str,
    voting_instructions: str,
    start_date: datetime,
    end_date: datetime,
    is_active: bool,
) -> None:
    if end_date <= start_date:
        raise ValueError("Election end date must be after the start date.")
    execute(
        """
        UPDATE elections
        SET title = %s,
            description = %s,
            voting_instructions = %s,
            start_date = %s,
            end_date = %s,
            is_active = %s
        WHERE id = %s
        """,
        (
            title.strip(),
            description.strip(),
            voting_instructions.strip(),
            start_date.strftime("%Y-%m-%d %H:%M:%S"),
            end_date.strftime("%Y-%m-%d %H:%M:%S"),
            1 if is_active else 0,
            election_id,
        ),
    )


def set_election_active(election_id: int, is_active: bool) -> None:
    execute(
        "UPDATE elections SET is_active = %s WHERE id = %s",
        (1 if is_active else 0, election_id),
    )


def close_election_now(election_id: int) -> None:
    """Immediately close an election so official results can be published."""
    election = get_election_by_id(election_id)
    if not election:
        raise ValueError("Election not found.")
    now = datetime.now().replace(microsecond=0)
    start_dt = election["start_date_dt"]
    new_start = start_dt if start_dt < now else now - timedelta(seconds=1)
    execute(
        """
        UPDATE elections
        SET start_date = %s, end_date = %s, is_active = 0
        WHERE id = %s
        """,
        (
            new_start.strftime("%Y-%m-%d %H:%M:%S"),
            now.strftime("%Y-%m-%d %H:%M:%S"),
            election_id,
        ),
    )


def delete_election(election_id: int) -> None:
    execute("DELETE FROM elections WHERE id = %s", (election_id,))
