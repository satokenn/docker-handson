"""自身の投稿と他のSNSから取得した投稿を統合する．"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .peers import PeerResult


def build_timeline(
    node_name: str, local_posts: list[dict[str, Any]], peer_results: list[PeerResult]
) -> list[dict[str, Any]]:
    """ローカル投稿とピアの投稿を統合し，重複を除いて新しい順に返す．"""
    items: list[dict[str, Any]] = [
        {**post, "source": node_name, "source_url": None} for post in local_posts
    ]
    for result in peer_results:
        items.extend(
            {**post, "source": result.source_name, "source_url": result.url}
            for post in result.posts
        )
    # PostgreSQL が返すタイムゾーン付きの値とピアの値を時刻として比較する．
    ordered = sorted(
        _unique_by_id(items).values(),
        key=lambda item: (item["created_at"], item["id"]),
        reverse=True,
    )
    return [to_json(item, include_source=True) for item in ordered]


def to_json(post: dict[str, Any], include_source: bool = False) -> dict[str, Any]:
    """APIのレスポンスに載せる形へ変換する．"""
    payload = {
        "id": post["id"],
        "author": post["author"],
        "content": post["content"],
        "created_at": _isoformat(post["created_at"]),
    }
    if include_source:
        payload["source"] = post.get("source")
        payload["source_url"] = post.get("source_url")
    return payload


def _unique_by_id(items: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """同じ投稿IDは先に現れたもの（ローカル投稿を優先）を残す．"""
    unique: dict[str, dict[str, Any]] = {}
    for item in items:
        unique.setdefault(item["id"], item)
    return unique


def _isoformat(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()
