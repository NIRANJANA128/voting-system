"""Public landing and health routes."""

from __future__ import annotations

from flask import Blueprint, jsonify, render_template

from app.models.election_model import list_elections
from app.models.voter_model import list_voters

main_bp = Blueprint("main", __name__)


@main_bp.get("/")
def landing() -> str:
    elections = list_elections()
    active_elections = [e for e in elections if e["status"] == "ACTIVE"]
    upcoming_elections = [e for e in elections if e["status"] == "UPCOMING"]
    closed_elections = [e for e in elections if e["status"] == "CLOSED"]
    total_voters = len(list_voters())
    return render_template(
        "landing.html",
        active_elections=active_elections,
        upcoming_elections=upcoming_elections,
        closed_elections=closed_elections,
        total_voters=total_voters,
    )


@main_bp.get("/health")
def health() -> tuple[dict[str, str], int]:
    return jsonify({"status": "ok", "service": "SecureVote"}), 200
