"""Tests for voter registration and duplicate prevention."""

from __future__ import annotations

from app.db import query_one
from tests.conftest import extract_csrf_token


def test_voter_registration_success_and_password_hashed(app, client):
    get_resp = client.get("/voter/register")
    assert get_resp.status_code == 200
    token = extract_csrf_token(get_resp.data)

    post_resp = client.post(
        "/voter/register",
        data={
            "csrf_token": token,
            "full_name": "Meera Iyer",
            "voter_id": "VOT-NEW-100",
            "email": "Meera.Iyer@Example.EDU",
            "phone_number": "+91-9876543219",
            "password": "StrongPassword99!",
            "confirm_password": "StrongPassword99!",
        },
        follow_redirects=True,
    )
    assert post_resp.status_code == 200
    assert b"Registration successful" in post_resp.data

    with app.app_context():
        row = query_one("SELECT * FROM voters WHERE voter_id = %s", ("VOT-NEW-100",))
        assert row is not None
        assert row["email"] == "meera.iyer@example.edu"
        assert row["password_hash"] != "StrongPassword99!"


def test_prevent_duplicate_voter_id_and_email(client):
    token = extract_csrf_token(client.get("/voter/register").data)

    # Duplicate Voter ID (VOT-001 already exists in fixture)
    resp_dup_id = client.post(
        "/voter/register",
        data={
            "csrf_token": token,
            "full_name": "Duplicate ID User",
            "voter_id": "VOT-001",
            "email": "unique_email@example.edu",
            "phone_number": "9876543210",
            "password": "Password123!",
            "confirm_password": "Password123!",
        },
    )
    assert b"already registered" in resp_dup_id.data

    # Duplicate Email (aarav@example.edu already exists in fixture)
    resp_dup_email = client.post(
        "/voter/register",
        data={
            "csrf_token": token,
            "full_name": "Duplicate Email User",
            "voter_id": "VOT-999",
            "email": "AARAV@example.edu",
            "phone_number": "9876543210",
            "password": "Password123!",
            "confirm_password": "Password123!",
        },
    )
    assert b"already registered" in resp_dup_email.data


def test_registration_validation_errors(client):
    token = extract_csrf_token(client.get("/voter/register").data)
    resp = client.post(
        "/voter/register",
        data={
            "csrf_token": token,
            "full_name": "A",
            "voter_id": "x",
            "email": "not-an-email",
            "phone_number": "12",
            "password": "short",
            "confirm_password": "mismatch",
        },
    )
    assert resp.status_code == 200
    assert b"Full name must be between 2 and 150 characters" in resp.data
    assert b"valid email address" in resp.data
    assert b"at least 8 characters" in resp.data
