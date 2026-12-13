"""Administrator account and dashboard metric queries."""

from __future__ import annotations

from typing import Any

from app.db import execute, query_all, query_one
from app.security import hash_password


def get_admin_by_id(admin_id: int) -> dict[str, Any] | None:
    return query_one(
        "SELECT id, username, email, full_name, created_at FROM admins WHERE id = %s",
        (admin_id,),
    )


def get_admin_by_identifier(identifier: str) -> dict[str, Any] | None:
    ident = identifier.strip()
    return query_one(
        """
        SELECT id, username, email, full_name, password_hash, created_at
        FROM admins
        WHERE username = %s OR email = %s
        """,
        (ident, ident),
    )


def create_admin(username: str, email: str, full_name: str, password: str) -> int:
    pw_hash = hash_password(password)
    return execute(
        """
        INSERT INTO admins (username, email, full_name, password_hash)
        VALUES (%s, %s, %s, %s)
        """,
        (username.strip(), email.strip().lower(), full_name.strip(), pw_hash),
    )


def get_dashboard_metrics() -> dict[str, Any]:
    from app.models.election_model import list_elections

    voter_stats = query_one(
        """
        SELECT
            COUNT(*) AS total_voters,
            COALESCE(SUM(CASE WHEN is_eligible = 1 THEN 1 ELSE 0 END), 0) AS eligible_voters
        FROM voters
        """
    ) or {"total_voters": 0, "eligible_voters": 0}

    candidate_stats = query_one("SELECT COUNT(*) AS total_candidates FROM candidates") or {
        "total_candidates": 0
    }
    vote_stats = query_one("SELECT COUNT(*) AS total_votes_cast FROM vote_receipts") or {
        "total_votes_cast": 0
    }

    elections = list_elections()
    active_count = sum(1 for e in elections if e["status"] == "ACTIVE")
    closed_count = sum(1 for e in elections if e["status"] == "CLOSED")
    upcoming_count = sum(1 for e in elections if e["status"] == "UPCOMING")

    recent_notifications = query_all(
        """
        SELECT n.id, n.recipient_email, n.notification_type, n.subject, n.status, n.sent_at,
               e.title AS election_title
        FROM notifications n
        LEFT JOIN elections e ON e.id = n.election_id
        ORDER BY n.sent_at DESC, n.id DESC
        LIMIT 8
        """
    )

    return {
        "total_voters": int(voter_stats["total_voters"] or 0),
        "eligible_voters": int(voter_stats["eligible_voters"] or 0),
        "total_candidates": int(candidate_stats["total_candidates"] or 0),
        "total_votes_cast": int(vote_stats["total_votes_cast"] or 0),
        "total_elections": len(elections),
        "active_elections": active_count,
        "closed_elections": closed_count,
        "upcoming_elections": upcoming_count,
        "elections": elections,
        "recent_notifications": recent_notifications,
    }
