"""HTTPルーティング，入力検証，レスポンスの組み立て．"""

from __future__ import annotations

from typing import Any

from flask import Blueprint, current_app, jsonify, render_template, request

from . import db, peers, timeline
from .config import (
    CONTENT_MAX_LENGTH,
    LOCAL_POSTS_LIMIT,
    Config,
)

bp = Blueprint("sns", __name__)


@bp.get("/")
def index() -> str:
    config = _config()
    return render_template(
        "index.html",
        node_name=config.node_name,
        app_port=config.app_port,
        peer_count=len(config.peer_urls),
    )


@bp.get("/api/posts/local")
def local_posts() -> Any:
    """自身のDBに保存されている投稿だけを返す．ピア通信には依存しない．"""
    config = _config()
    try:
        posts = db.list_posts(config, LOCAL_POSTS_LIMIT)
    except db.DatabaseError as exc:
        return jsonify({"error": str(exc)}), 503
    return jsonify(
        {"node": config.node_name, "posts": [timeline.to_json(post) for post in posts]}
    )


@bp.post("/api/posts")
def create_post() -> Any:
    config = _config()
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "JSON object with a content field is required"}), 400
    content = payload.get("content")
    invalid = _validate_content(content)
    if invalid is not None:
        return jsonify({"error": invalid}), 400
    try:
        post = db.save_post(config, content, config.node_name)
    except db.DatabaseError as exc:
        return jsonify({"error": str(exc)}), 503
    return jsonify({"post": timeline.to_json(post)}), 201


@bp.get("/api/timeline")
def get_timeline() -> Any:
    """自身と他のSNSの投稿を統合して返す．失敗した通信先はエラーとして返す．"""
    config = _config()
    db_error: str | None = None
    local: list[dict[str, Any]] = []
    try:
        local = db.list_posts(config, LOCAL_POSTS_LIMIT)
    except db.DatabaseError as exc:
        db_error = str(exc)
    peer_results = peers.fetch_all(config.peer_urls, config.peer_timeout)
    return jsonify(
        {
            "node": config.node_name,
            "posts": timeline.build_timeline(config.node_name, local, peer_results),
            "peers": [
                {
                    "url": result.url,
                    "ok": result.error is None,
                    "post_count": len(result.posts),
                    "error": result.error,
                }
                for result in peer_results
            ],
            "errors": [
                {"url": result.url, "message": result.error}
                for result in peer_results
                if result.error
            ],
            "db_error": db_error,
        }
    )


@bp.get("/health")
def health() -> Any:
    config = _config()
    try:
        db.ping(config)
    except db.DatabaseError as exc:
        return (
            jsonify(
                {"node": config.node_name, "status": "degraded", "db": "error", "db_error": str(exc)}
            ),
            503,
        )
    return jsonify({"node": config.node_name, "status": "ok", "db": "ok", "db_error": None})


def _config() -> Config:
    return current_app.config["APP_CONFIG"]


def _validate_content(content: Any) -> str | None:
    """投稿内容を検証し，問題があればメッセージを返す．"""
    if not isinstance(content, str):
        return "content must be a string"
    if not content.strip():
        return "content must not be empty or whitespace only"
    if len(content) > CONTENT_MAX_LENGTH:
        return f"content must be at most {CONTENT_MAX_LENGTH} characters"
    return None
