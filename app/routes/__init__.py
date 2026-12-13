"""Blueprint registration."""

from __future__ import annotations

from flask import Flask

from app.routes.admin_routes import admin_bp
from app.routes.main_routes import main_bp
from app.routes.voter_routes import voter_bp


def register_blueprints(app: Flask) -> None:
    app.register_blueprint(main_bp)
    app.register_blueprint(voter_bp)
    app.register_blueprint(admin_bp)
