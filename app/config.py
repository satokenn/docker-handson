"""環境変数の読み込みと検証を行う．"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping
from urllib.parse import urlparse

# 仕様書に定義されていない実装上の定数．環境変数にはしない．
DB_CONNECT_TIMEOUT_SECONDS = 3
LOCAL_POSTS_LIMIT = 50
TIMELINE_POSTS_PER_NODE_LIMIT = 50
CONTENT_MAX_LENGTH = 500
AUTHOR_MAX_LENGTH = 64
MAX_REQUEST_BYTES = 64 * 1024


class ConfigError(RuntimeError):
    """環境変数の値が不正であることを示す．"""


@dataclass(frozen=True)
class Config:
    """アプリケーションの設定．起動時に一度だけ組み立てる．"""

    node_name: str
    app_port: int
    db_host: str
    db_port: int
    db_name: str
    db_user: str
    db_password: str
    peer_urls: tuple[str, ...]
    peer_timeout: float


def load_config(env: Mapping[str, str] | None = None) -> Config:
    """環境変数から設定を読み込む．不正な値は ConfigError にする．"""
    source = os.environ if env is None else env
    return Config(
        node_name=_str(source, "NODE_NAME", "anonymous"),
        app_port=_port(source, "APP_PORT", 8080),
        db_host=_str(source, "DB_HOST", "db"),
        db_port=_port(source, "DB_PORT", 5432),
        db_name=_str(source, "DB_NAME", "sns"),
        db_user=_str(source, "DB_USER", "sns"),
        db_password=_str(source, "DB_PASSWORD", ""),
        peer_urls=_peer_urls(source),
        peer_timeout=_timeout(source),
    )


def _str(env: Mapping[str, str], name: str, default: str) -> str:
    value = env.get(name, "").strip()
    return value or default


def _int(env: Mapping[str, str], name: str, default: int) -> int:
    raw = env.get(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer: {raw!r}") from exc


def _port(env: Mapping[str, str], name: str, default: int) -> int:
    value = _int(env, name, default)
    if not 1 <= value <= 65535:
        raise ConfigError(f"{name} must be between 1 and 65535: {value}")
    return value


def _timeout(env: Mapping[str, str]) -> float:
    raw = env.get("PEER_TIMEOUT", "").strip()
    if not raw:
        return 3.0
    try:
        value = float(raw)
    except ValueError as exc:
        raise ConfigError(f"PEER_TIMEOUT must be a number: {raw!r}") from exc
    if value <= 0:
        raise ConfigError(f"PEER_TIMEOUT must be greater than 0: {value}")
    return value


def _peer_urls(env: Mapping[str, str]) -> tuple[str, ...]:
    """カンマ区切りのURLを検証し，重複を除いて設定順に返す．"""
    raw = env.get("PEER_URLS", "")
    urls: list[str] = []
    for item in raw.split(","):
        url = item.strip().rstrip("/")
        if not url:
            continue
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ConfigError(f"PEER_URLS must contain http(s) URLs: {url!r}")
        if url not in urls:
            urls.append(url)
    return tuple(urls)
