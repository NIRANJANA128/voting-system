"""Tests for admin operations, email invitation/confirmation content, and results publication."""

from __future__ import annotations

from datetime import datetime, timedelta

from app.db import query_all
from app.models.election_model import get_election_by_id
from app.models.voter_model import get_voter_by_id
from app.models.voting_model import cast_vote
from app.services import email_service
from tests.conftest import extract_csrf_token, login_admin


def test_email_invitation_and_confirmation_content_rules(app, monkeypatch):
    ids = app.config["TEST_IDS"]
    captured: list[dict[str, str]] = []

    def fake_dispatch(recipient_email: str, subject: str, text_body: str, html_body: str):
        captured.append(
            {
                "to": recipient_email,
                "subject": subject,
                "text": text_body,
                "html": html_body,
            }
        )
        return "SENT", None

    monkeypatch.setattr(email_service, "_dispatch_email", fake_dispatch)

    with app.app_context():
        election = get_election_by_id(ids["active_el_id"])
        voter = get_voter_by_id(ids["v1_id"])

        # Invitation email check
        status, err = email_service.send_voting_invitation(voter, election)
        assert status == "SENT"
        assert err is None
        inv = captured[0]
        assert election["title"] in inv["text"]
        assert election["description"] in inv["text"]
        assert election["voting_instructions"] in inv["text"]
        assert f"/voter/elections/{election['id']}/candidates" in inv["text"]

        # Vote confirmation email check: must NEVER reveal candidate name
        receipt = cast_vote(ids["active_el_id"], ids["v1_id"], ids["c1_id"])
        status2, _ = email_service.send_vote_confirmation(voter, receipt)
        assert status2 == "SENT"
        conf = captured[1]
        assert election["title"] in conf["text"]
        assert receipt["reference_number"] in conf["text"]
        assert "Ananya Deshmukh" not in conf["text"]
        assert "Ananya Deshmukh" not in conf["html"]


def test_results_unpublished_before_close_and_published_after_close(app, client):
    ids = app.config["TEST_IDS"]
    active_el_id = ids["active_el_id"]

    with app.app_context():
        cast_vote(active_el_id, ids["v1_id"], ids["c1_id"])

    login_admin(client)

    # Active election results API must return 403
    api_locked = client.get(f"/admin/api/results/{active_el_id}")
    assert api_locked.status_code == 403

    # Active election results HTML must show sealed message, not tallies
    html_locked = client.get(f"/admin/results/{active_el_id}")
    assert html_locked.status_code == 200
    assert b"Results Are Sealed Until Election Closure" in html_locked.data

    # Close the election via admin action
    el_page = client.get("/admin/elections")
    token = extract_csrf_token(el_page.data)
    close_resp = client.post(
        f"/admin/elections/{active_el_id}/close",
        data={"csrf_token": token},
        follow_redirects=True,
    )
    assert close_resp.status_code == 200
    assert b"Official results are now published" in close_resp.data

    # Now results API & dashboard must publish exact figures
    api_open = client.get(f"/admin/api/results/{active_el_id}")
    assert api_open.status_code == 200
    payload = api_open.get_json()
    assert payload["total_registered_voters"] == 2
    assert payload["total_votes_cast"] == 1
    assert payload["participation_percentage"] == 50.0
    assert payload["candidates"][0]["full_name"] == "Ananya Deshmukh"
    assert payload["candidates"][0]["vote_count"] == 1

    html_open = client.get(f"/admin/results/{active_el_id}")
    assert html_open.status_code == 200
    assert b"50.0%" in html_open.data
    assert b"Ananya Deshmukh" in html_open.data


def test_admin_can_create_election_candidate_and_send_invitations(app, client):
    login_admin(client)
    el_page = client.get("/admin/elections")
    token = extract_csrf_token(el_page.data)

    now = datetime.now().replace(microsecond=0)
    create_el_resp = client.post(
        "/admin/elections",
        data={
            "csrf_token": token,
            "title": "Library Committee 2026",
            "description": "Select representative.",
            "voting_instructions": "Vote once.",
            "start_date": (now - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M"),
            "end_date": (now + timedelta(days=3)).strftime("%Y-%m-%dT%H:%M"),
            "is_active": "on",
            "send_invites_now": "on",
        },
        follow_redirects=True,
    )
    assert create_el_resp.status_code == 200
    assert b"Library Committee 2026" in create_el_resp.data
    assert b"Invitations processed" in create_el_resp.data

    with app.app_context():
        notifs = query_all("SELECT * FROM notifications WHERE notification_type = 'INVITATION'")
        assert len(notifs) >= 2
