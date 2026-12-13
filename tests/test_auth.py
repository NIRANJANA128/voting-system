"""Tests for authentication, RBAC, CSRF protection, and invitation deep-link redirects."""

from __future__ import annotations

from app.models.voter_model import toggle_voter_eligibility
from tests.conftest import extract_csrf_token, login_admin, login_voter


def test_unauthenticated_access_blocked(client):
    resp_voter = client.get("/voter/dashboard")
    assert resp_voter.status_code == 302
    assert "/voter/login" in resp_voter.headers["Location"]

    resp_admin = client.get("/admin/dashboard")
    assert resp_admin.status_code == 302
    assert "/admin/login" in resp_admin.headers["Location"]


def test_voter_login_with_voter_id_and_deep_link_redirect(app, client):
    el_id = app.config["TEST_IDS"]["active_el_id"]
    target_path = f"/voter/elections/{el_id}/candidates"

    # Clicking invitation link while unauthenticated redirects to login with ?next=...
    redirect_resp = client.get(target_path)
    assert redirect_resp.status_code == 302
    assert "/voter/login" in redirect_resp.headers["Location"]

    login_page = client.get(redirect_resp.headers["Location"])
    token = extract_csrf_token(login_page.data)

    # Authenticate using Voter ID instead of email
    post_resp = client.post(
        "/voter/login",
        data={
            "csrf_token": token,
            "identifier": "VOT-001",
            "password": "VoterPass123!",
            "next": target_path,
        },
        follow_redirects=True,
    )
    assert post_resp.status_code == 200
    assert b"Ananya Deshmukh" in post_resp.data


def test_role_isolation_voter_cannot_access_admin_and_vice_versa(client):
    login_voter(client)
    resp = client.get("/admin/dashboard")
    assert resp.status_code == 302
    assert "/admin/login" in resp.headers["Location"]

    login_admin(client)
    resp2 = client.get("/voter/dashboard")
    assert resp2.status_code == 302
    assert "/voter/login" in resp2.headers["Location"]


def test_ineligible_voter_denied_access(app, client):
    v1_id = app.config["TEST_IDS"]["v1_id"]
    with app.app_context():
        toggle_voter_eligibility(v1_id)  # set to ineligible

    resp = login_voter(client)
    assert b"ineligible" in resp.data.lower()
    dash = client.get("/voter/dashboard")
    assert dash.status_code == 302


def test_csrf_protection_blocks_missing_token(client):
    resp = client.post(
        "/voter/login",
        data={"identifier": "aarav@example.edu", "password": "VoterPass123!"},
    )
    assert resp.status_code == 403
