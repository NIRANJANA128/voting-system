"""Tests verifying all 13 UI pages render cleanly and admin CRUD workflows work."""

from __future__ import annotations

import io

from PIL import Image

from app.db import query_one
from tests.conftest import extract_csrf_token, login_admin, login_voter


def _make_png_bytes() -> io.BytesIO:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color=(30, 58, 138)).save(buf, format="PNG")
    buf.seek(0)
    return buf


def test_all_public_and_voter_pages_render(app, client):
    ids = app.config["TEST_IDS"]
    assert client.get("/").status_code == 200
    assert client.get("/health").status_code == 200
    assert client.get("/voter/register").status_code == 200
    assert client.get("/voter/login").status_code == 200
    assert client.get("/admin/login").status_code == 200

    login_voter(client)
    assert client.get("/voter/dashboard").status_code == 200
    assert client.get(f"/voter/elections/{ids['active_el_id']}/candidates").status_code == 200
    assert client.get(f"/voter/results/{ids['closed_el_id']}").status_code == 200


def test_all_admin_pages_and_candidate_image_crud(app, client):
    ids = app.config["TEST_IDS"]
    login_admin(client)

    for path in [
        "/admin/dashboard",
        "/admin/candidates",
        "/admin/voters",
        "/admin/elections",
        "/admin/results",
        f"/admin/results/{ids['closed_el_id']}",
    ]:
        resp = client.get(path)
        assert resp.status_code == 200, f"Failed to render {path}"

    # Create candidate with uploaded PNG image
    cand_page = client.get("/admin/candidates")
    token = extract_csrf_token(cand_page.data)
    create_resp = client.post(
        "/admin/candidates",
        data={
            "csrf_token": token,
            "election_id": str(ids["active_el_id"]),
            "candidate_code": "CAND-IMG-99",
            "full_name": "Neha Kapoor",
            "party_name": "Independent",
            "description": "Campus Wi-Fi and open forums.",
            "profile_image": (_make_png_bytes(), "neha.png"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert create_resp.status_code == 200
    assert b"Neha Kapoor" in create_resp.data

    with app.app_context():
        cand = query_one("SELECT * FROM candidates WHERE candidate_code = %s", ("CAND-IMG-99",))
        assert cand is not None
        assert cand["profile_image"] and cand["profile_image"].startswith("uploads/candidates/")
        cand_db_id = cand["id"]

    # Edit candidate
    edit_resp = client.post(
        f"/admin/candidates/{cand_db_id}/edit",
        data={
            "csrf_token": token,
            "election_id": str(ids["active_el_id"]),
            "candidate_code": "CAND-IMG-99",
            "full_name": "Neha Kapoor Updated",
            "party_name": "Open Campus",
            "description": "Updated manifesto.",
        },
        follow_redirects=True,
    )
    assert edit_resp.status_code == 200
    assert b"Neha Kapoor Updated" in edit_resp.data

    # Delete candidate
    del_resp = client.post(
        f"/admin/candidates/{cand_db_id}/delete",
        data={"csrf_token": token},
        follow_redirects=True,
    )
    assert del_resp.status_code == 200
    assert b"Neha Kapoor Updated" not in del_resp.data or b"deleted" in del_resp.data
