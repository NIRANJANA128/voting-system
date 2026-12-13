"""Security utilities: password hashing, CSRF protection, RBAC decorators, and validation."""

from __future__ import annotations

import hmac
import os
import re
import secrets
import uuid
from functools import wraps
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

from flask import (
    abort,
    current_app,
    flash,
    redirect,
    request,
    session,
    url_for,
)
from PIL import Image, UnidentifiedImageError
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
VOTER_ID_REGEX = re.compile(r"^[A-Za-z0-9_-]{3,64}$")
PHONE_REGEX = re.compile(r"^\+?[0-9\s\-()]{7,20}$")


def hash_password(password: str) -> str:
    """Hash a plaintext password using Werkzeug's salted strong password hash."""
    return generate_password_hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Verify a plaintext password against its stored hash."""
    if not password_hash or not password:
        return False
    return check_password_hash(password_hash, password)


def generate_csrf_token() -> str:
    """Return the session's CSRF token, creating one if absent."""
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def validate_csrf_token() -> None:
    """Validate CSRF token on state-changing HTTP requests."""
    if request.method not in {"POST", "PUT", "PATCH", "DELETE"}:
        return
    expected = session.get("_csrf_token")
    submitted = request.form.get("csrf_token") or request.headers.get("X-CSRFToken")
    if not expected or not submitted or not hmac.compare_digest(expected, submitted):
        abort(403, description="Invalid or missing CSRF security token. Please refresh and try again.")


def is_safe_redirect_url(target: str | None) -> bool:
    """Ensure post-login redirect targets stay strictly inside this application."""
    if not target:
        return False
    parsed = urlparse(target)
    return (
        not parsed.scheme
        and not parsed.netloc
        and target.startswith("/")
        and not target.startswith("//")
    )


def voter_required(view: Callable[..., Any]) -> Callable[..., Any]:
    """Require an authenticated, eligible voter session."""

    @wraps(view)
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        if session.get("user_role") != "voter" or not session.get("voter_db_id"):
            flash("Please sign in as a registered voter to access your dashboard.", "warning")
            return redirect(url_for("voter.login", next=request.full_path.rstrip("?")))
        from app.models.voter_model import get_voter_by_id

        voter = get_voter_by_id(int(session["voter_db_id"]))
        if not voter:
            session.clear()
            flash("Your voter session is no longer valid. Please log in again.", "warning")
            return redirect(url_for("voter.login"))
        if not bool(voter["is_eligible"]):
            session.clear()
            flash("Your voter eligibility is currently suspended. Contact the election administrator.", "danger")
            return redirect(url_for("voter.login"))
        return view(*args, **kwargs)

    return wrapped


def admin_required(view: Callable[..., Any]) -> Callable[..., Any]:
    """Require an authenticated administrator session."""

    @wraps(view)
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        if session.get("user_role") != "admin" or not session.get("admin_id"):
            flash("Administrator authentication is required to access this area.", "warning")
            return redirect(url_for("admin.login", next=request.full_path.rstrip("?")))
        from app.models.admin_model import get_admin_by_id

        admin = get_admin_by_id(int(session["admin_id"]))
        if not admin:
            session.clear()
            flash("Administrator session expired. Please sign in again.", "warning")
            return redirect(url_for("admin.login"))
        return view(*args, **kwargs)

    return wrapped


def validate_voter_registration(
    full_name: str,
    voter_id: str,
    email: str,
    phone_number: str,
    password: str,
    confirm_password: str | None = None,
) -> list[str]:
    """Validate voter registration inputs and return a list of user-friendly errors."""
    errors: list[str] = []
    if len(full_name.strip()) < 2 or len(full_name.strip()) > 150:
        errors.append("Full name must be between 2 and 150 characters.")
    if not VOTER_ID_REGEX.match(voter_id.strip()):
        errors.append("Voter ID must be 3-64 characters using letters, numbers, hyphens, or underscores.")
    if not EMAIL_REGEX.match(email.strip()):
        errors.append("Please enter a valid email address.")
    if not PHONE_REGEX.match(phone_number.strip()):
        errors.append("Please enter a valid phone number (7-20 digits/characters).")
    if len(password) < 8:
        errors.append("Password must be at least 8 characters long.")
    if confirm_password is not None and password != confirm_password:
        errors.append("Password and confirmation password do not match.")
    return errors


def save_candidate_image(file_storage: Any) -> tuple[str | None, str | None]:
    """Validate and save an uploaded candidate profile image.

    Returns (relative_static_path, error_message).
    """
    if not file_storage or not getattr(file_storage, "filename", ""):
        return None, None

    filename = secure_filename(file_storage.filename)
    if "." not in filename:
        return None, "Uploaded file must have a valid image extension (.png, .jpg, .jpeg, .webp)."

    ext = filename.rsplit(".", 1)[1].lower()
    allowed = current_app.config.get("ALLOWED_IMAGE_EXTENSIONS", {"png", "jpg", "jpeg", "webp"})
    if ext not in allowed:
        return None, "Unsupported image format. Allowed formats: PNG, JPG, JPEG, WEBP."

    try:
        file_storage.stream.seek(0)
        with Image.open(file_storage.stream) as img:
            img.verify()
        file_storage.stream.seek(0)
    except (UnidentifiedImageError, OSError, ValueError):
        return None, "Uploaded file is not a valid image."

    upload_dir = Path(current_app.config["UPLOAD_FOLDER"])
    upload_dir.mkdir(parents=True, exist_ok=True)
    unique_name = f"cand_{uuid.uuid4().hex[:16]}.{ext}"
    dest = upload_dir / unique_name
    file_storage.save(str(dest))
    return f"uploads/candidates/{unique_name}", None


def remove_candidate_image(relative_path: str | None) -> None:
    """Safely delete an uploaded candidate profile image from disk."""
    if not relative_path or not relative_path.startswith("uploads/candidates/"):
        return
    filename = os.path.basename(relative_path)
    target = Path(current_app.config["UPLOAD_FOLDER"]) / filename
    if target.is_file():
        try:
            target.unlink()
        except OSError:
            pass
