"""Voter registration, authentication, dashboard, and ballot submission routes."""

from __future__ import annotations

from flask import (
    Blueprint,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from app.db import DuplicateEntryError
from app.models.candidate_model import get_candidate_for_election, list_candidates
from app.models.election_model import get_election_by_id, list_elections
from app.models.voter_model import create_voter, get_voter_by_id, get_voter_by_login
from app.models.voting_model import (
    AlreadyVotedError,
    VotingError,
    cast_vote,
    get_election_results,
    get_receipt_by_reference,
    get_voter_receipts,
    has_voter_voted,
)
from app.security import (
    is_safe_redirect_url,
    validate_voter_registration,
    verify_password,
    voter_required,
)
from app.services.email_service import send_vote_confirmation

voter_bp = Blueprint("voter", __name__, url_prefix="/voter")


@voter_bp.route("/register", methods=["GET", "POST"])
def register() -> str:
    if session.get("user_role") == "voter" and session.get("voter_db_id"):
        return redirect(url_for("voter.dashboard"))

    form_data = {
        "full_name": "",
        "voter_id": "",
        "email": "",
        "phone_number": "",
    }
    if request.method == "POST":
        full_name = request.form.get("full_name", "")
        voter_id = request.form.get("voter_id", "")
        email = request.form.get("email", "")
        phone_number = request.form.get("phone_number", "")
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        form_data = {
            "full_name": full_name.strip(),
            "voter_id": voter_id.strip(),
            "email": email.strip(),
            "phone_number": phone_number.strip(),
        }

        errors = validate_voter_registration(
            full_name, voter_id, email, phone_number, password, confirm_password
        )
        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template("voter/register.html", form_data=form_data)

        try:
            create_voter(full_name, voter_id, email, phone_number, password, is_eligible=True)
        except DuplicateEntryError as exc:
            flash(str(exc), "danger")
            return render_template("voter/register.html", form_data=form_data)

        flash("Registration successful! You can now log in with your email or Voter ID.", "success")
        return redirect(url_for("voter.login"))

    return render_template("voter/register.html", form_data=form_data)


@voter_bp.route("/login", methods=["GET", "POST"])
def login() -> str:
    next_url = request.args.get("next") or request.form.get("next") or ""
    if session.get("user_role") == "voter" and session.get("voter_db_id"):
        if is_safe_redirect_url(next_url):
            return redirect(next_url)
        return redirect(url_for("voter.dashboard"))

    if request.method == "POST":
        identifier = request.form.get("identifier", "").strip()
        password = request.form.get("password", "")

        if not identifier or not password:
            flash("Please enter your Email or Voter ID and password.", "danger")
            return render_template("voter/login.html", identifier=identifier, next_url=next_url)

        voter = get_voter_by_login(identifier)
        if not voter or not verify_password(voter["password_hash"], password):
            flash("Invalid credentials. Please check your Email/Voter ID and password.", "danger")
            return render_template("voter/login.html", identifier=identifier, next_url=next_url)

        if not bool(voter["is_eligible"]):
            flash("Your voter account is currently marked ineligible. Please contact the administrator.", "danger")
            return render_template("voter/login.html", identifier=identifier, next_url=next_url)

        csrf_token = session.get("_csrf_token")
        session.clear()
        if csrf_token:
            session["_csrf_token"] = csrf_token
        session.permanent = True
        session["user_role"] = "voter"
        session["voter_db_id"] = voter["id"]
        session["voter_name"] = voter["full_name"]
        session["voter_code"] = voter["voter_id"]
        session["voter_email"] = voter["email"]

        flash(f"Welcome back, {voter['full_name']}!", "success")
        if is_safe_redirect_url(next_url):
            return redirect(next_url)
        return redirect(url_for("voter.dashboard"))

    return render_template("voter/login.html", identifier="", next_url=next_url)


@voter_bp.post("/logout")
def logout() -> str:
    session.clear()
    flash("You have been logged out securely.", "info")
    return redirect(url_for("voter.login"))


@voter_bp.get("/dashboard")
@voter_required
def dashboard() -> str:
    voter_db_id = int(session["voter_db_id"])
    voter = get_voter_by_id(voter_db_id)
    elections = list_elections()
    receipts = get_voter_receipts(voter_db_id)
    receipt_by_election = {r["election_id"]: r for r in receipts}

    for election in elections:
        election["receipt"] = receipt_by_election.get(election["id"])

    active_count = sum(1 for e in elections if e["status"] == "ACTIVE")
    voted_count = len(receipts)

    return render_template(
        "voter/dashboard.html",
        voter=voter,
        elections=elections,
        receipts=receipts,
        active_count=active_count,
        voted_count=voted_count,
    )


@voter_bp.get("/elections/<int:election_id>/candidates")
@voter_required
def view_candidates(election_id: int) -> str:
    election = get_election_by_id(election_id)
    if not election:
        flash("The requested election was not found.", "danger")
        return redirect(url_for("voter.dashboard"))

    voter_db_id = int(session["voter_db_id"])
    existing_receipt = has_voter_voted(election_id, voter_db_id)
    candidates = list_candidates(election_id)

    return render_template(
        "voter/candidates.html",
        election=election,
        candidates=candidates,
        existing_receipt=existing_receipt,
    )


@voter_bp.route("/elections/<int:election_id>/confirm", methods=["GET", "POST"])
@voter_required
def confirm_vote(election_id: int) -> str:
    election = get_election_by_id(election_id)
    if not election:
        flash("Election not found.", "danger")
        return redirect(url_for("voter.dashboard"))

    voter_db_id = int(session["voter_db_id"])
    existing_receipt = has_voter_voted(election_id, voter_db_id)
    if existing_receipt:
        flash("You have already cast your ballot for this election.", "info")
        return redirect(
            url_for("voter.vote_success", reference_number=existing_receipt["reference_number"])
        )

    if not election["is_voting_open"]:
        flash("Voting is not currently open for this election.", "warning")
        return redirect(url_for("voter.view_candidates", election_id=election_id))

    raw_candidate_id = request.form.get("candidate_id") or request.args.get("candidate_id")
    if not raw_candidate_id or not str(raw_candidate_id).isdigit():
        flash("Please select a candidate before continuing to confirmation.", "warning")
        return redirect(url_for("voter.view_candidates", election_id=election_id))

    candidate = get_candidate_for_election(int(raw_candidate_id), election_id)
    if not candidate:
        flash("Selected candidate does not belong to this election.", "danger")
        return redirect(url_for("voter.view_candidates", election_id=election_id))

    return render_template(
        "voter/confirm_vote.html",
        election=election,
        candidate=candidate,
    )


@voter_bp.post("/elections/<int:election_id>/submit")
@voter_required
def submit_vote(election_id: int) -> str:
    voter_db_id = int(session["voter_db_id"])
    raw_candidate_id = request.form.get("candidate_id", "")

    if not raw_candidate_id.isdigit():
        flash("Invalid candidate selection.", "danger")
        return redirect(url_for("voter.view_candidates", election_id=election_id))

    candidate_id = int(raw_candidate_id)

    try:
        receipt = cast_vote(election_id, voter_db_id, candidate_id)
    except AlreadyVotedError as exc:
        existing = has_voter_voted(election_id, voter_db_id)
        flash(str(exc), "warning")
        if existing:
            return redirect(
                url_for("voter.vote_success", reference_number=existing["reference_number"])
            )
        return redirect(url_for("voter.dashboard"))
    except VotingError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("voter.view_candidates", election_id=election_id))

    voter = get_voter_by_id(voter_db_id)
    if voter:
        email_status, _ = send_vote_confirmation(voter, receipt)
        if email_status == "SENT":
            flash("Your vote was recorded and a confirmation email has been sent.", "success")
        elif email_status == "SUPPRESSED":
            flash("Your vote was recorded! (Confirmation email logged in local demo mode.)", "success")
        else:
            flash(
                "Your vote was recorded! (Confirmation email could not be delivered right now; save your reference number below.)",
                "warning",
            )

    return redirect(url_for("voter.vote_success", reference_number=receipt["reference_number"]))


@voter_bp.get("/receipt/<reference_number>")
@voter_required
def vote_success(reference_number: str) -> str:
    voter_db_id = int(session["voter_db_id"])
    receipt = get_receipt_by_reference(reference_number, voter_db_id)
    if not receipt:
        flash("Voting confirmation receipt not found.", "danger")
        return redirect(url_for("voter.dashboard"))
    return render_template("voter/vote_success.html", receipt=receipt)


@voter_bp.get("/results/<int:election_id>")
@voter_required
def view_published_results(election_id: int) -> str:
    results = get_election_results(election_id)
    if not results:
        flash("Election not found.", "danger")
        return redirect(url_for("voter.dashboard"))
    if not results["election"]["is_results_published"]:
        flash("Election results are only published after the election closes.", "warning")
        return redirect(url_for("voter.dashboard"))
    return render_template("voter/results.html", results=results)
