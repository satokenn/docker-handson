"""他のSNSが公開する /api/posts/local から投稿を取得する．"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse
from uuid import UUID

from .config import TIMELINE_POSTS_PER_NODE_LIMIT

MAX_RESPONSE_BYTES = 1_000_000


class PeerError(RuntimeError):
    """通信先のSNSから投稿を取得できなかったことを示す．"""


@dataclass
class PeerResult:
    """1つの通信先に対する取得結果．失敗しても他の通信先の結果は保持する．"""

    url: str
    source_name: str
    posts: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """通信先が返したリダイレクトを追跡しない（3xx は HTTPError になる）．"""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_opener = urllib.request.build_opener(_NoRedirect)


def fetch_all(urls: tuple[str, ...], timeout: float) -> list[PeerResult]:
    """設定された全通信先へ並行して問い合わせ，PEER_URLS の順で結果を返す．"""
    if not urls:
        return []
    results: dict[str, PeerResult] = {}
    with ThreadPoolExecutor(max_workers=len(urls)) as executor:
        futures = {executor.submit(fetch_posts, url, timeout): url for url in urls}
        for future in as_completed(futures):
            url = futures[future]
            try:
                source_name, posts = future.result()
                results[url] = PeerResult(url=url, source_name=source_name, posts=posts)
            except PeerError as exc:
                results[url] = PeerResult(url=url, source_name=_netloc(url), error=str(exc))
            except Exception as exc:  # 想定外の失敗もその通信先のエラーとして扱う
                results[url] = PeerResult(
                    url=url, source_name=_netloc(url), error=f"unexpected error: {exc}"
                )
    return [results[url] for url in urls]


def fetch_posts(url: str, timeout: float) -> tuple[str, list[dict[str, Any]]]:
    """1つの通信先から投稿を取得し，(SNS名, 投稿のリスト) を返す．"""
    endpoint = f"{url.rstrip('/')}/api/posts/local"
    request = urllib.request.Request(endpoint, headers={"Accept": "application/json"})
    try:
        with _opener.open(request, timeout=timeout) as response:
            body = response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        raise PeerError(f"HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        # 接続時のタイムアウトは URLError に包まれて届く．
        if isinstance(exc.reason, TimeoutError):
            raise PeerError(f"timeout after {timeout}s") from exc
        raise PeerError(_describe_reason(exc.reason)) from exc
    except (TimeoutError, OSError) as exc:
        raise PeerError(f"timeout after {timeout}s") from exc
    if len(body) > MAX_RESPONSE_BYTES:
        raise PeerError("response is too large")
    return _parse_payload(body, url)


def _parse_payload(body: bytes, url: str) -> tuple[str, list[dict[str, Any]]]:
    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PeerError("response is not valid JSON") from exc
    if not isinstance(payload, dict):
        raise PeerError("response is not a JSON object")
    source_name = payload.get("node")
    if not isinstance(source_name, str) or not source_name.strip():
        source_name = _netloc(url)
    raw_posts = payload.get("posts")
    if not isinstance(raw_posts, list):
        raise PeerError("response has no posts list")
    # 1件でも壊れていれば通信先の応答全体を不正とみなす（部分的に信頼しない）．
    posts = [_parse_post(item) for item in raw_posts[:TIMELINE_POSTS_PER_NODE_LIMIT]]
    return source_name, posts


def _parse_post(item: Any) -> dict[str, Any]:
    if not isinstance(item, dict):
        raise PeerError("post is not a JSON object")
    post_id = item.get("id")
    author = item.get("author")
    content = item.get("content")
    created_at = item.get("created_at")
    if not isinstance(post_id, str) or not isinstance(author, str):
        raise PeerError("post has no valid id or author")
    if not isinstance(content, str) or not isinstance(created_at, str):
        raise PeerError("post has no valid content or created_at")
    try:
        UUID(post_id)
    except ValueError as exc:
        raise PeerError("post id is not a UUID") from exc
    return {
        "id": post_id,
        "author": author,
        "content": content,
        "created_at": _parse_datetime(created_at),
    }


def _parse_datetime(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise PeerError("created_at is not ISO 8601") from exc
    # タイムゾーンを持たない値は仕様どおりUTCとして扱う．
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _describe_reason(reason: Any) -> str:
    text = str(reason).strip()
    return text or "connection failed"


def _netloc(url: str) -> str:
    return urlparse(url).netloc or url
