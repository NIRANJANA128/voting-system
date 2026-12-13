"""Flask application factory for SecureVote."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from flask import Flask, render_template, session

from app.config import Config
from app.db import close_db
from app.security import generate_csrf_token, validate_csrf_token


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    """Create and configure the SecureVote Flask application."""
    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="static",
    )
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)

    app.teardown_appcontext(close_db)

    @app.before_request
    def _enforce_csrf() -> None:
        validate_csrf_token()

    @app.context_processor
    def _inject_template_globals() -> dict[str, Any]:
        return {
            "csrf_token": generate_csrf_token,
            "current_role": session.get("user_role"),
            "current_voter_name": session.get("voter_name"),
            "current_voter_code": session.get("voter_code"),
            "current_admin_name": session.get("admin_name"),
        }

    from app.routes import register_blueprints

    register_blueprints(app)

    @app.errorhandler(403)
    def forbidden(error: Any) -> tuple[str, int]:
        return render_template("errors/error.html", code=403, title="Access Denied", message=str(error)), 403

    @app.errorhandler(404)
    def not_found(error: Any) -> tuple[str, int]:
        return render_template("errors/error.html", code=404, title="Page Not Found", message="The requested page could not be found."), 404

    @app.errorhandler(413)
    def too_large(_error: Any) -> tuple[str, int]:
        return render_template("errors/error.html", code=413, title="File Too Large", message="Uploaded image exceeds the maximum allowed file size."), 413

    return app
