"""Flaskアプリケーションの生成と依存関係の組み立て．"""

from __future__ import annotations

from flask import Flask

from .config import MAX_REQUEST_BYTES, Config, load_config


def create_app(config: Config | None = None) -> Flask:
    """アプリケーションを作る．DBへの接続はここでは行わない．"""
    app_config = config if config is not None else load_config()
    app = Flask(__name__)
    app.config["APP_CONFIG"] = app_config
    app.config["MAX_CONTENT_LENGTH"] = MAX_REQUEST_BYTES
    app.json.ensure_ascii = False

    from .routes import bp

    app.register_blueprint(bp)
    return app
