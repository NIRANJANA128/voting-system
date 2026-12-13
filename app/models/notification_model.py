"""Email notification audit log queries."""

from __future__ import annotations

from typing import Any

from app.db import execute, query_all


def log_notification(
    election_id: int | None,
    voter_id: int | None,
    recipient_email: str,
    notification_type: str,
    subject: str,
    status: str,
    error_message: str | None = None,
) -> int:
    return execute(
        """
        INSERT INTO notifications (
            election_id, voter_id, recipient_email, notification_type, subject, status, error_message
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (
            election_id,
            voter_id,
            recipient_email,
            notification_type,
            subject[:255],
            status,
            error_message,
        ),
    )


def list_notifications(limit: int = 50, election_id: int | None = None) -> list[dict[str, Any]]:
    if election_id is not None:
        return query_all(
            """
            SELECT n.id, n.election_id, n.voter_id, n.recipient_email,
                   n.notification_type, n.subject, n.status, n.error_message, n.sent_at,
                   e.title AS election_title
            FROM notifications n
            LEFT JOIN elections e ON e.id = n.election_id
            WHERE n.election_id = %s
            ORDER BY n.sent_at DESC, n.id DESC
            LIMIT %s
            """,
            (election_id, limit),
        )
    return query_all(
        """
        SELECT n.id, n.election_id, n.voter_id, n.recipient_email,
               n.notification_type, n.subject, n.status, n.error_message, n.sent_at,
               e.title AS election_title
        FROM notifications n
        LEFT JOIN elections e ON e.id = n.election_id
        ORDER BY n.sent_at DESC, n.id DESC
        LIMIT %s
        """,
        (limit,),
    )
