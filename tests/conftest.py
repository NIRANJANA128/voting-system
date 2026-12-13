"""Pytest fixtures for SecureVote end-to-end testing."""

from __future__ import annotations

import re
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from app import create_app
from app.db import _SQLiteConnectionWrapper, init_sqlite_schema
from app.models.admin_model import create_admin
from app.models.candidate_model import create_candidate
from app.models.election_model import create_election
from app.models.voter_model import create_voter


def extract_csrf_token(html_bytes: bytes) -> str:
    html = html_bytes.decode("utf-8")
    match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    assert match is not None, "CSRF token not found in HTML response"
    return match.group(1)


@pytest.fixture()
def app(tmp_path: Path):
    conn = _SQLiteConnectionWrapper(":memory:")
    init_sqlite_schema(conn)

    flask_app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret-key",
            "DB_BACKEND": "sqlite",
            "_SHARED_TEST_DB_CONN": conn,
            "MAIL_SUPPRESS_SEND": True,
            "UPLOAD_FOLDER": str(tmp_path / "uploads" / "candidates"),
            "APP_BASE_URL": "http://127.0.0.1:5000",
        }
    )

    with flask_app.app_context():
        admin_id = create_admin("admin", "admin@securevote.test", "Test Admin", "AdminPass123!")
        now = datetime.now().replace(microsecond=0)

        active_el_id = create_election(
            "Student Council 2026",
            "Select the Student Council President.",
            "Choose one candidate and confirm.",
            now - timedelta(hours=2),
            now + timedelta(days=2),
            True,
            admin_id,
        )
        upcoming_el_id = create_election(
            "Upcoming Tech Board",
            "Future election.",
            "Wait until start date.",
            now + timedelta(days=2),
            now + timedelta(days=5),
            True,
            admin_id,
        )
        closed_el_id = create_election(
            "Closed Referendum",
            "Past election.",
            "Closed.",
            now - timedelta(days=5),
            now - timedelta(days=1),
            False,
            admin_id,
        )

        c1_id = create_candidate(
            "CAND-01", active_el_id, "Ananya Deshmukh", "Innovation Coalition", "Campus labs and library."
        )
        c2_id = create_candidate(
            "CAND-02", active_el_id, "Vikramaditya Rao", "Progress Alliance", "Internships and transit."
        )
        c_up_id = create_candidate(
            "CAND-UP-01", upcoming_el_id, "Siddharth Menon", "Robotics Guild", "Maker spaces."
        )
        c_cl_id = create_candidate(
            "CAND-CL-01", closed_el_id, "Ishaan Verma", "Green Initiative", "Solar microgrid."
        )

        v1_id = create_voter(
            "Aarav Sharma", "VOT-001", "aarav@example.edu", "+91-9876500001", "VoterPass123!", True
        )
        v2_id = create_voter(
            "Priya Nair", "VOT-002", "priya@example.edu", "+91-9876500002", "VoterPass123!", True
        )

        flask_app.config["TEST_IDS"] = {
            "admin_id": admin_id,
            "active_el_id": active_el_id,
            "upcoming_el_id": upcoming_el_id,
            "closed_el_id": closed_el_id,
            "c1_id": c1_id,
            "c2_id": c2_id,
            "c_up_id": c_up_id,
            "c_cl_id": c_cl_id,
            "v1_id": v1_id,
            "v2_id": v2_id,
        }

    yield flask_app
    conn.close()


@pytest.fixture()
def client(app):
    return app.test_client()


def login_voter(client: Any, identifier: str = "aarav@example.edu", password: str = "VoterPass123!"):
    resp = client.get("/voter/login")
    token = extract_csrf_token(resp.data)
    return client.post(
        "/voter/login",
        data={"csrf_token": token, "identifier": identifier, "password": password},
        follow_redirects=True,
    )


def login_admin(client: Any, identifier: str = "admin", password: str = "AdminPass123!"):
    resp = client.get("/admin/login")
    token = extract_csrf_token(resp.data)
    return client.post(
        "/admin/login",
        data={"csrf_token": token, "identifier": identifier, "password": password},
        follow_redirects=True,
    )
