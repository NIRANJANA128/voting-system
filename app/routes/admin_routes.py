"""Administrator authentication, management dashboards, and results routes."""

from __future__ import annotations

from flask import (
    Blueprint,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from app.db import DuplicateEntryError
from app.models.admin_model import get_admin_by_identifier, get_dashboard_metrics
from app.models.candidate_model import (
    create_candidate,
    delete_candidate,
    get_candidate_by_id,
    list_candidates,
    update_candidate,
)
from app.models.election_model import (
    close_election_now,
    create_election,
    delete_election,
    get_election_by_id,
    list_elections,
    parse_datetime,
    set_election_active,
    update_election,
)
from app.models.notification_model import list_notifications
from app.models.voter_model import (
    create_voter,
    delete_voter,
    get_voter_by_id,
    list_eligible_voters,
    list_voters,
    toggle_voter_eligibility,
    update_voter,
)
from app.models.voting_model import get_election_results
from app.security import (
    EMAIL_REGEX,
    PHONE_REGEX,
    VOTER_ID_REGEX,
    admin_required,
    is_safe_redirect_url,
    remove_candidate_image,
    save_candidate_image,
    validate_voter_registration,
    verify_password,
)
from app.services.email_service import send_bulk_invitations

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.route("/login", methods=["GET", "POST"])
def login() -> str:
    next_url = request.args.get("next") or request.form.get("next") or ""
    if session.get("user_role") == "admin" and session.get("admin_id"):
        if is_safe_redirect_url(next_url):
            return redirect(next_url)
        return redirect(url_for("admin.dashboard"))

    if request.method == "POST":
        identifier = request.form.get("identifier", "").strip()
        password = request.form.get("password", "")

        if not identifier or not password:
            flash("Please enter your admin username/email and password.", "danger")
            return render_template("admin/login.html", identifier=identifier, next_url=next_url)

        admin = get_admin_by_identifier(identifier)
        if not admin or not verify_password(admin["password_hash"], password):
            flash("Invalid administrator credentials.", "danger")
            return render_template("admin/login.html", identifier=identifier, next_url=next_url)

        csrf_token = session.get("_csrf_token")
        session.clear()
        if csrf_token:
            session["_csrf_token"] = csrf_token
        session.permanent = True
        session["user_role"] = "admin"
        session["admin_id"] = admin["id"]
        session["admin_name"] = admin["full_name"]
        session["admin_username"] = admin["username"]

        flash(f"Signed in as {admin['full_name']}.", "success")
        if is_safe_redirect_url(next_url):
            return redirect(next_url)
        return redirect(url_for("admin.dashboard"))

    return render_template("admin/login.html", identifier="", next_url=next_url)


@admin_bp.post("/logout")
def logout() -> str:
    session.clear()
    flash("Administrator signed out securely.", "info")
    return redirect(url_for("admin.login"))


@admin_bp.get("/dashboard")
@admin_required
def dashboard() -> str:
    metrics = get_dashboard_metrics()
    return render_template("admin/dashboard.html", metrics=metrics)


# ----------------------------------------------------------------------------
# Candidate Management
# ----------------------------------------------------------------------------
@admin_bp.route("/candidates", methods=["GET", "POST"])
@admin_required
def candidates() -> str:
    elections = list_elections()
    selected_election_raw = request.args.get("election_id", "").strip()
    selected_election_id = int(selected_election_raw) if selected_election_raw.isdigit() else None

    if request.method == "POST":
        candidate_code = request.form.get("candidate_code", "").strip()
        election_id_raw = request.form.get("election_id", "").strip()
        full_name = request.form.get("full_name", "").strip()
        party_name = request.form.get("party_name", "").strip()
        description = request.form.get("description", "").strip()
        photo = request.files.get("profile_image")

        if not candidate_code or not election_id_raw.isdigit() or not full_name or not description:
            flash("Candidate ID, Election, Full Name, and Description are required.", "danger")
            return redirect(url_for("admin.candidates"))

        election_id = int(election_id_raw)
        if not get_election_by_id(election_id):
            flash("Selected election does not exist.", "danger")
            return redirect(url_for("admin.candidates"))

        image_path, img_error = save_candidate_image(photo)
        if img_error:
            flash(img_error, "danger")
            return redirect(url_for("admin.candidates"))

        try:
            create_candidate(candidate_code, election_id, full_name, party_name, description, image_path)
        except DuplicateEntryError as exc:
            if image_path:
                remove_candidate_image(image_path)
            flash(str(exc), "danger")
            return redirect(url_for("admin.candidates"))

        flash(f"Candidate '{full_name}' added successfully.", "success")
        return redirect(url_for("admin.candidates", election_id=election_id))

    candidate_list = list_candidates(selected_election_id)
    return render_template(
        "admin/candidates.html",
        candidates=candidate_list,
        elections=elections,
        selected_election_id=selected_election_id,
    )


@admin_bp.post("/candidates/<int:candidate_id>/edit")
@admin_required
def edit_candidate(candidate_id: int) -> str:
    existing = get_candidate_by_id(candidate_id)
    if not existing:
        flash("Candidate not found.", "danger")
        return redirect(url_for("admin.candidates"))

    candidate_code = request.form.get("candidate_code", "").strip()
    election_id_raw = request.form.get("election_id", "").strip()
    full_name = request.form.get("full_name", "").strip()
    party_name = request.form.get("party_name", "").strip()
    description = request.form.get("description", "").strip()
    photo = request.files.get("profile_image")

    if not candidate_code or not election_id_raw.isdigit() or not full_name or not description:
        flash("Candidate ID, Election, Full Name, and Description are required.", "danger")
        return redirect(url_for("admin.candidates"))

    election_id = int(election_id_raw)
    new_image_path, img_error = save_candidate_image(photo)
    if img_error:
        flash(img_error, "danger")
        return redirect(url_for("admin.candidates"))

    replace_image = new_image_path is not None
    try:
        update_candidate(
            candidate_id,
            candidate_code,
            election_id,
            full_name,
            party_name,
            description,
            profile_image=new_image_path,
            replace_image=replace_image,
        )
    except DuplicateEntryError as exc:
        if new_image_path:
            remove_candidate_image(new_image_path)
        flash(str(exc), "danger")
        return redirect(url_for("admin.candidates"))

    if replace_image and existing.get("profile_image"):
        remove_candidate_image(existing["profile_image"])

    flash(f"Candidate '{full_name}' updated.", "success")
    return redirect(url_for("admin.candidates"))


@admin_bp.post("/candidates/<int:candidate_id>/delete")
@admin_required
def remove_candidate(candidate_id: int) -> str:
    existing = get_candidate_by_id(candidate_id)
    if not existing:
        flash("Candidate not found.", "danger")
        return redirect(url_for("admin.candidates"))

    delete_candidate(candidate_id)
    if existing.get("profile_image"):
        remove_candidate_image(existing["profile_image"])
    flash(f"Candidate '{existing['full_name']}' deleted.", "info")
    return redirect(url_for("admin.candidates"))


# ----------------------------------------------------------------------------
# Voter Management
# ----------------------------------------------------------------------------
@admin_bp.route("/voters", methods=["GET", "POST"])
@admin_required
def voters() -> str:
    if request.method == "POST":
        full_name = request.form.get("full_name", "")
        voter_id = request.form.get("voter_id", "")
        email = request.form.get("email", "")
        phone_number = request.form.get("phone_number", "")
        password = request.form.get("password", "")
        is_eligible = request.form.get("is_eligible") == "on"

        errors = validate_voter_registration(full_name, voter_id, email, phone_number, password)
        if errors:
            for err in errors:
                flash(err, "danger")
            return redirect(url_for("admin.voters"))

        try:
            create_voter(full_name, voter_id, email, phone_number, password, is_eligible=is_eligible)
        except DuplicateEntryError as exc:
            flash(str(exc), "danger")
            return redirect(url_for("admin.voters"))

        flash(f"Voter '{full_name.strip()}' registered successfully.", "success")
        return redirect(url_for("admin.voters"))

    search = request.args.get("q", "").strip()
    eligibility = request.args.get("eligibility", "all").strip()
    voter_list = list_voters(search=search, eligibility=eligibility)
    return render_template(
        "admin/voters.html",
        voters=voter_list,
        search=search,
        eligibility=eligibility,
    )


@admin_bp.post("/voters/<int:voter_db_id>/edit")
@admin_required
def edit_voter(voter_db_id: int) -> str:
    voter = get_voter_by_id(voter_db_id)
    if not voter:
        flash("Voter not found.", "danger")
        return redirect(url_for("admin.voters"))

    full_name = request.form.get("full_name", "").strip()
    voter_id = request.form.get("voter_id", "").strip()
    email = request.form.get("email", "").strip()
    phone_number = request.form.get("phone_number", "").strip()
    is_eligible = request.form.get("is_eligible") == "on"

    errors: list[str] = []
    if len(full_name) < 2 or len(full_name) > 150:
        errors.append("Full name must be between 2 and 150 characters.")
    if not VOTER_ID_REGEX.match(voter_id):
        errors.append("Invalid Voter ID format.")
    if not EMAIL_REGEX.match(email):
        errors.append("Invalid email address.")
    if not PHONE_REGEX.match(phone_number):
        errors.append("Invalid phone number.")

    if errors:
        for err in errors:
            flash(err, "danger")
        return redirect(url_for("admin.voters"))

    try:
        update_voter(voter_db_id, full_name, voter_id, email, phone_number, is_eligible)
    except DuplicateEntryError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("admin.voters"))

    flash(f"Voter '{full_name}' updated successfully.", "success")
    return redirect(url_for("admin.voters"))


@admin_bp.post("/voters/<int:voter_db_id>/toggle")
@admin_required
def toggle_voter(voter_db_id: int) -> str:
    try:
        new_state = toggle_voter_eligibility(voter_db_id)
        flash(f"Voter eligibility set to {'Eligible' if new_state else 'Ineligible'}.", "info")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("admin.voters"))


@admin_bp.post("/voters/<int:voter_db_id>/delete")
@admin_required
def remove_voter(voter_db_id: int) -> str:
    voter = get_voter_by_id(voter_db_id)
    if not voter:
        flash("Voter not found.", "danger")
        return redirect(url_for("admin.voters"))
    delete_voter(voter_db_id)
    flash(f"Voter '{voter['full_name']}' removed.", "info")
    return redirect(url_for("admin.voters"))


# ----------------------------------------------------------------------------
# Election Management & Email Invitations
# ----------------------------------------------------------------------------
@admin_bp.route("/elections", methods=["GET", "POST"])
@admin_required
def elections() -> str:
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        voting_instructions = request.form.get("voting_instructions", "").strip()
        start_raw = request.form.get("start_date", "").strip()
        end_raw = request.form.get("end_date", "").strip()
        is_active = request.form.get("is_active") == "on"
        send_invites_now = request.form.get("send_invites_now") == "on"

        if not title or not description or not voting_instructions or not start_raw or not end_raw:
            flash("All election fields are required.", "danger")
            return redirect(url_for("admin.elections"))

        try:
            start_dt = parse_datetime(start_raw)
            end_dt = parse_datetime(end_raw)
            election_id = create_election(
                title,
                description,
                voting_instructions,
                start_dt,
                end_dt,
                is_active,
                int(session["admin_id"]),
            )
        except ValueError as exc:
            flash(str(exc), "danger")
            return redirect(url_for("admin.elections"))

        flash(f"Election '{title}' created successfully.", "success")
        if send_invites_now and is_active:
            created = get_election_by_id(election_id)
            eligible_voters = list_eligible_voters()
            if created and eligible_voters:
                summary = send_bulk_invitations(created, eligible_voters)
                flash(
                    f"Invitations processed: {summary['sent']} sent, {summary['suppressed']} simulated, {summary['failed']} failed.",
                    "info" if summary["failed"] == 0 else "warning",
                )
        return redirect(url_for("admin.elections"))

    election_list = list_elections()
    notifications = list_notifications(limit=25)
    return render_template(
        "admin/elections.html",
        elections=election_list,
        notifications=notifications,
    )


@admin_bp.post("/elections/<int:election_id>/edit")
@admin_required
def edit_election(election_id: int) -> str:
    if not get_election_by_id(election_id):
        flash("Election not found.", "danger")
        return redirect(url_for("admin.elections"))

    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    voting_instructions = request.form.get("voting_instructions", "").strip()
    start_raw = request.form.get("start_date", "").strip()
    end_raw = request.form.get("end_date", "").strip()
    is_active = request.form.get("is_active") == "on"

    if not title or not description or not voting_instructions or not start_raw or not end_raw:
        flash("All election fields are required.", "danger")
        return redirect(url_for("admin.elections"))

    try:
        start_dt = parse_datetime(start_raw)
        end_dt = parse_datetime(end_raw)
        update_election(
            election_id, title, description, voting_instructions, start_dt, end_dt, is_active
        )
    except ValueError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("admin.elections"))

    flash(f"Election '{title}' updated.", "success")
    return redirect(url_for("admin.elections"))


@admin_bp.post("/elections/<int:election_id>/toggle")
@admin_required
def toggle_election(election_id: int) -> str:
    election = get_election_by_id(election_id)
    if not election:
        flash("Election not found.", "danger")
        return redirect(url_for("admin.elections"))

    if election["status"] == "CLOSED":
        flash("Closed elections cannot be reactivated without extending their end date.", "warning")
        return redirect(url_for("admin.elections"))

    new_active = not bool(election["is_active"])
    set_election_active(election_id, new_active)
    flash(
        f"Election '{election['title']}' {'activated' if new_active else 'deactivated'}.",
        "success" if new_active else "info",
    )
    return redirect(url_for("admin.elections"))


@admin_bp.post("/elections/<int:election_id>/close")
@admin_required
def close_election(election_id: int) -> str:
    try:
        close_election_now(election_id)
        flash("Election closed immediately. Official results are now published.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("admin.elections"))


@admin_bp.post("/elections/<int:election_id>/invite")
@admin_required
def send_invitations(election_id: int) -> str:
    election = get_election_by_id(election_id)
    if not election:
        flash("Election not found.", "danger")
        return redirect(url_for("admin.elections"))

    if election["status"] == "CLOSED":
        flash("Cannot send voting invitations for a closed election.", "warning")
        return redirect(url_for("admin.elections"))

    if not bool(election["is_active"]):
        flash("Activate the election before sending voting invitations.", "warning")
        return redirect(url_for("admin.elections"))

    eligible_voters = list_eligible_voters()
    if not eligible_voters:
        flash("No eligible registered voters found to invite.", "warning")
        return redirect(url_for("admin.elections"))

    summary = send_bulk_invitations(election, eligible_voters)
    flash(
        f"Invitation dispatch complete for '{election['title']}': "
        f"{summary['sent']} sent, {summary['suppressed']} simulated, {summary['failed']} failed.",
        "success" if summary["failed"] == 0 else "warning",
    )
    return redirect(url_for("admin.elections"))


@admin_bp.post("/elections/<int:election_id>/delete")
@admin_required
def remove_election(election_id: int) -> str:
    election = get_election_by_id(election_id)
    if not election:
        flash("Election not found.", "danger")
        return redirect(url_for("admin.elections"))
    delete_election(election_id)
    flash(f"Election '{election['title']}' deleted.", "info")
    return redirect(url_for("admin.elections"))


# ----------------------------------------------------------------------------
# Results Dashboard
# ----------------------------------------------------------------------------
@admin_bp.get("/results")
@admin_bp.get("/results/<int:election_id>")
@admin_required
def results(election_id: int | None = None) -> str:
    all_elections = list_elections()
    selected_id = election_id
    if selected_id is None and all_elections:
        closed = [e for e in all_elections if e["is_results_published"]]
        selected_id = closed[0]["id"] if closed else all_elections[0]["id"]

    results_data = get_election_results(selected_id) if selected_id else None
    return render_template(
        "admin/results.html",
        elections=all_elections,
        results=results_data,
        selected_id=selected_id,
    )


@admin_bp.get("/api/results/<int:election_id>")
@admin_required
def results_api(election_id: int) -> tuple[object, int]:
    results_data = get_election_results(election_id)
    if not results_data:
        return jsonify({"error": "Election not found"}), 404
    if not results_data["election"]["is_results_published"]:
        return jsonify({"error": "Results are only published after the election has closed."}), 403
    return jsonify(
        {
            "election_id": election_id,
            "election_title": results_data["election"]["title"],
            "total_registered_voters": results_data["total_registered_voters"],
            "total_votes_cast": results_data["total_votes_cast"],
            "participation_percentage": results_data["participation_percentage"],
            "candidates": [
                {
                    "full_name": c["full_name"],
                    "party_name": c["party_name"] or "Independent",
                    "vote_count": c["vote_count"],
                    "vote_percentage": c["vote_percentage"],
                }
                for c in results_data["candidates"]
            ],
        }
    ), 200
