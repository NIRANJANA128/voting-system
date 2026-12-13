"""SMTP email notification service for election invitations and vote confirmations."""

from __future__ import annotations

import html
import smtplib
from email.message import EmailMessage
from email.utils import formataddr
from typing import Any

from flask import current_app

from app.models.notification_model import log_notification


def _dispatch_email(
    recipient_email: str,
    subject: str,
    text_body: str,
    html_body: str,
) -> tuple[str, str | None]:
    """Send an email via SMTP using environment configuration.

    Returns (status, error_message) where status is 'SENT', 'SUPPRESSED', or 'FAILED'.
    """
    cfg = current_app.config
    if cfg.get("MAIL_SUPPRESS_SEND", False):
        return "SUPPRESSED", None

    server_host = cfg.get("MAIL_SERVER", "")
    port = int(cfg.get("MAIL_PORT", 587))
    username = cfg.get("MAIL_USERNAME", "")
    password = cfg.get("MAIL_PASSWORD", "")
    use_tls = bool(cfg.get("MAIL_USE_TLS", True))
    use_ssl = bool(cfg.get("MAIL_USE_SSL", False))
    sender_name = cfg.get("MAIL_DEFAULT_SENDER_NAME", "SecureVote Election Portal")
    sender_email = cfg.get("MAIL_DEFAULT_SENDER_EMAIL", username or "noreply@securevote.local")

    if not server_host or not username or not password:
        return (
            "FAILED",
            "SMTP credentials are not configured in environment variables (MAIL_SERVER, MAIL_USERNAME, MAIL_PASSWORD).",
        )

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr((sender_name, sender_email))
    msg["To"] = recipient_email
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")

    try:
        if use_ssl:
            with smtplib.SMTP_SSL(server_host, port, timeout=15) as smtp:
                smtp.login(username, password)
                smtp.send_message(msg)
        else:
            with smtplib.SMTP(server_host, port, timeout=15) as smtp:
                smtp.ehlo()
                if use_tls:
                    smtp.starttls()
                    smtp.ehlo()
                smtp.login(username, password)
                smtp.send_message(msg)
        return "SENT", None
    except Exception as exc:  # pragma: no cover - network failure path
        return "FAILED", str(exc)


def send_voting_invitation(voter: dict[str, Any], election: dict[str, Any]) -> tuple[str, str | None]:
    """Send an election voting invitation email with dashboard deep-link."""
    base_url = current_app.config.get("APP_BASE_URL", "http://127.0.0.1:5000").rstrip("/")
    dashboard_link = f"{base_url}/voter/elections/{election['id']}/candidates"
    deadline_str = election["end_date_dt"].strftime("%B %d, %Y at %I:%M %p")

    subject = f"Voting Invitation: {election['title']}"
    text_body = (
        f"Hello {voter['full_name']},\n\n"
        f"You are invited to cast your ballot in the following election:\n\n"
        f"Election Title: {election['title']}\n"
        f"Description: {election['description']}\n"
        f"Voting Instructions: {election['voting_instructions']}\n"
        f"Voting Deadline: {deadline_str}\n\n"
        f"Access Your Voting Dashboard:\n{dashboard_link}\n\n"
        f"Note: You will be asked to sign in with your registered voter credentials if you are not already logged in.\n"
        f"Each eligible voter may cast exactly one ballot for this election.\n\n"
        f"Regards,\nSecureVote Election Portal"
    )

    safe_name = html.escape(voter["full_name"])
    safe_title = html.escape(election["title"])
    safe_desc = html.escape(election["description"])
    safe_inst = html.escape(election["voting_instructions"])
    safe_deadline = html.escape(deadline_str)
    safe_link = html.escape(dashboard_link)

    html_body = f"""
    <div style="font-family: 'Segoe UI', Arial, sans-serif; background:#f8fafc; padding:32px; color:#0f172a;">
      <div style="max-width:600px; margin:0 auto; background:#ffffff; border-radius:12px; border:1px solid #e2e8f0; overflow:hidden;">
        <div style="background:#0f172a; padding:24px 28px; color:#ffffff;">
          <h2 style="margin:0; font-size:20px;">SecureVote Election Invitation</h2>
          <p style="margin:6px 0 0; color:#93c5fd; font-size:14px;">Official Voter Notification</p>
        </div>
        <div style="padding:28px;">
          <p style="margin-top:0;">Hello <strong>{safe_name}</strong>,</p>
          <p>You are invited to participate in an active election on the SecureVote portal.</p>
          <div style="background:#eff6ff; border-left:4px solid #2563eb; padding:16px; border-radius:8px; margin:20px 0;">
            <h3 style="margin:0 0 8px; color:#1e3a8a; font-size:17px;">{safe_title}</h3>
            <p style="margin:0 0 10px; font-size:14px; color:#334155;">{safe_desc}</p>
            <p style="margin:0 0 8px; font-size:14px;"><strong>Instructions:</strong> {safe_inst}</p>
            <p style="margin:0; font-size:14px;"><strong>Voting Deadline:</strong> {safe_deadline}</p>
          </div>
          <p style="text-align:center; margin:28px 0;">
            <a href="{safe_link}" style="background:#1e3a8a; color:#ffffff; text-decoration:none; padding:12px 26px; border-radius:8px; font-weight:600; display:inline-block;">
              Open Voting Dashboard
            </a>
          </p>
          <p style="font-size:13px; color:#64748b;">
            If the button does not work, copy and paste this link into your browser:<br>
            <a href="{safe_link}" style="color:#2563eb;">{safe_link}</a>
          </p>
          <hr style="border:none; border-top:1px solid #e2e8f0; margin:24px 0;">
          <p style="font-size:12px; color:#64748b; margin:0;">
            Educational demonstration portal. You may cast one ballot per election before the deadline.
          </p>
        </div>
      </div>
    </div>
    """

    status, error_msg = _dispatch_email(voter["email"], subject, text_body, html_body)
    log_notification(
        election_id=election["id"],
        voter_id=voter["id"],
        recipient_email=voter["email"],
        notification_type="INVITATION",
        subject=subject,
        status=status,
        error_message=error_msg,
    )
    return status, error_msg


def send_bulk_invitations(
    election: dict[str, Any], voters: list[dict[str, Any]]
) -> dict[str, int]:
    """Send invitation emails to a list of eligible voters and return delivery counts."""
    summary = {"total": len(voters), "sent": 0, "failed": 0, "suppressed": 0}
    for voter in voters:
        status, _ = send_voting_invitation(voter, election)
        if status == "SENT":
            summary["sent"] += 1
        elif status == "SUPPRESSED":
            summary["suppressed"] += 1
        else:
            summary["failed"] += 1
    return summary


def send_vote_confirmation(
    voter: dict[str, Any], receipt: dict[str, Any]
) -> tuple[str, str | None]:
    """Send a vote confirmation email WITHOUT ever including the selected candidate."""
    submitted_dt = receipt["submitted_at"]
    submitted_str = (
        submitted_dt.strftime("%B %d, %Y at %I:%M:%S %p")
        if hasattr(submitted_dt, "strftime")
        else str(submitted_dt)
    )
    subject = f"Vote Confirmation: {receipt['election_title']}"

    text_body = (
        f"Hello {voter['full_name']},\n\n"
        f"Thank you for participating. Your vote has been successfully recorded.\n\n"
        f"Election Title: {receipt['election_title']}\n"
        f"Confirmation Message: Your ballot was recorded and your participation has been locked for this election.\n"
        f"Unique Voting Reference Number: {receipt['reference_number']}\n"
        f"Submission Timestamp: {submitted_str}\n\n"
        f"For your privacy, this confirmation never displays your selected candidate.\n\n"
        f"Regards,\nSecureVote Election Portal"
    )

    safe_name = html.escape(voter["full_name"])
    safe_title = html.escape(receipt["election_title"])
    safe_ref = html.escape(receipt["reference_number"])
    safe_time = html.escape(submitted_str)

    html_body = f"""
    <div style="font-family: 'Segoe UI', Arial, sans-serif; background:#f8fafc; padding:32px; color:#0f172a;">
      <div style="max-width:600px; margin:0 auto; background:#ffffff; border-radius:12px; border:1px solid #e2e8f0; overflow:hidden;">
        <div style="background:#0f172a; padding:24px 28px; color:#ffffff;">
          <h2 style="margin:0; font-size:20px;">Vote Confirmation Receipt</h2>
          <p style="margin:6px 0 0; color:#93c5fd; font-size:14px;">SecureVote Election Portal</p>
        </div>
        <div style="padding:28px;">
          <p style="margin-top:0;">Hello <strong>{safe_name}</strong>,</p>
          <p>Your vote has been successfully recorded. Please keep this confirmation reference for your records.</p>
          <div style="background:#f0fdf4; border:1px solid #bbf7d0; border-radius:10px; padding:18px; margin:20px 0;">
            <p style="margin:0 0 8px; font-size:14px;"><strong>Election:</strong> {safe_title}</p>
            <p style="margin:0 0 8px; font-size:14px;"><strong>Status:</strong> Successfully Submitted</p>
            <p style="margin:0 0 8px; font-size:14px;"><strong>Reference Number:</strong> <code style="background:#dcfce7; padding:3px 8px; border-radius:4px; font-weight:700; color:#166534;">{safe_ref}</code></p>
            <p style="margin:0; font-size:14px;"><strong>Submitted At:</strong> {safe_time}</p>
          </div>
          <p style="font-size:13px; color:#475569;">
            To protect ballot confidentiality, your selected candidate is never included in confirmation emails or receipts.
          </p>
        </div>
      </div>
    </div>
    """

    status, error_msg = _dispatch_email(voter["email"], subject, text_body, html_body)
    log_notification(
        election_id=receipt["election_id"],
        voter_id=voter["id"],
        recipient_email=voter["email"],
        notification_type="VOTE_CONFIRMATION",
        subject=subject,
        status=status,
        error_message=error_msg,
    )
    return status, error_msg
