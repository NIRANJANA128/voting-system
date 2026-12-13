"""Tests for voting workflow, receipt confidentiality, duplicate-vote & concurrency prevention."""

from __future__ import annotations

import threading

import pytest

from app.db import DuplicateEntryError, execute, query_all, query_one
from app.models.voting_model import AlreadyVotedError, VotingError, cast_vote
from tests.conftest import extract_csrf_token, login_voter


def test_full_voting_workflow_and_duplicate_prevention(app, client):
    ids = app.config["TEST_IDS"]
    el_id = ids["active_el_id"]
    cand_id = ids["c1_id"]

    login_voter(client, "aarav@example.edu", "VoterPass123!")

    # Step 1: View candidates
    cand_page = client.get(f"/voter/elections/{el_id}/candidates")
    assert cand_page.status_code == 200
    assert b"Ananya Deshmukh" in cand_page.data
    token = extract_csrf_token(cand_page.data)

    # Step 2: Confirmation page
    confirm_page = client.post(
        f"/voter/elections/{el_id}/confirm",
        data={"csrf_token": token, "candidate_id": str(cand_id)},
    )
    assert confirm_page.status_code == 200
    assert b"Please Confirm Your Selection" in confirm_page.data
    assert b"Ananya Deshmukh" in confirm_page.data
    confirm_token = extract_csrf_token(confirm_page.data)

    # Step 3: Submit final vote
    submit_resp = client.post(
        f"/voter/elections/{el_id}/submit",
        data={"csrf_token": confirm_token, "candidate_id": str(cand_id)},
        follow_redirects=True,
    )
    assert submit_resp.status_code == 200
    assert b"Your Vote Has Been Recorded" in submit_resp.data
    assert b"SV-" in submit_resp.data
    # Receipt page must NOT reveal chosen candidate
    assert b"Ananya Deshmukh" not in submit_resp.data

    # Step 4: Verify DB separation of participation vs ballot
    with app.app_context():
        receipts = query_all("SELECT * FROM vote_receipts WHERE election_id = %s", (el_id,))
        votes = query_all("SELECT * FROM votes WHERE election_id = %s", (el_id,))
        assert len(receipts) == 1
        assert len(votes) == 1
        assert "candidate_id" not in receipts[0]
        assert "voter_id" not in votes[0]
        ref_num = receipts[0]["reference_number"]

        # Confirmation email notification logged without candidate name
        notif = query_one(
            "SELECT * FROM notifications WHERE election_id = %s AND notification_type = 'VOTE_CONFIRMATION'",
            (el_id,),
        )
        assert notif is not None
        assert notif["recipient_email"] == "aarav@example.edu"

    # Step 5: Attempting to submit a second vote for same election is blocked
    dup_resp = client.post(
        f"/voter/elections/{el_id}/submit",
        data={"csrf_token": confirm_token, "candidate_id": str(ids["c2_id"])},
        follow_redirects=True,
    )
    assert dup_resp.status_code == 200
    assert b"already submitted" in dup_resp.data.lower()
    assert ref_num.encode("utf-8") in dup_resp.data

    with app.app_context():
        votes_after = query_all("SELECT * FROM votes WHERE election_id = %s", (el_id,))
        assert len(votes_after) == 1


def test_database_unique_constraint_blocks_duplicate_receipt(app):
    ids = app.config["TEST_IDS"]
    with app.app_context():
        execute(
            "INSERT INTO vote_receipts (election_id, voter_id, reference_number) VALUES (%s, %s, %s)",
            (ids["active_el_id"], ids["v1_id"], "SV-TEST-0001"),
        )
        with pytest.raises(DuplicateEntryError):
            execute(
                "INSERT INTO vote_receipts (election_id, voter_id, reference_number) VALUES (%s, %s, %s)",
                (ids["active_el_id"], ids["v1_id"], "SV-TEST-0002"),
            )


def test_simultaneous_cast_vote_allows_only_one_vote(app):
    ids = app.config["TEST_IDS"]
    results: list[str] = []
    lock = threading.Lock()
    barrier = threading.Barrier(2)

    def attempt_vote(cand_id: int) -> None:
        barrier.wait()
        with app.app_context():
            try:
                receipt = cast_vote(ids["active_el_id"], ids["v2_id"], cand_id)
                with lock:
                    results.append(f"OK:{receipt['reference_number']}")
            except AlreadyVotedError:
                with lock:
                    results.append("DUPLICATE")

    t1 = threading.Thread(target=attempt_vote, args=(ids["c1_id"],))
    t2 = threading.Thread(target=attempt_vote, args=(ids["c2_id"],))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    assert sorted(results)[0] == "DUPLICATE"
    assert sorted(results)[1].startswith("OK:SV-")
    with app.app_context():
        count_row = query_one(
            "SELECT COUNT(*) AS cnt FROM votes WHERE election_id = %s",
            (ids["active_el_id"],),
        )
        assert count_row["cnt"] == 1


def test_voting_rejected_for_upcoming_or_closed_or_mismatched_candidate(app):
    ids = app.config["TEST_IDS"]
    with app.app_context():
        with pytest.raises(VotingError, match="not started"):
            cast_vote(ids["upcoming_el_id"], ids["v1_id"], ids["c_up_id"])

        with pytest.raises(VotingError, match="inactive|closed"):
            cast_vote(ids["closed_el_id"], ids["v1_id"], ids["c_cl_id"])

        with pytest.raises(VotingError, match="invalid for this election"):
            cast_vote(ids["active_el_id"], ids["v1_id"], ids["c_up_id"])
