"""PostgreSQLへの接続と posts テーブルの操作を行う．"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Callable

import psycopg
from psycopg.rows import dict_row

from .config import DB_CONNECT_TIMEOUT_SECONDS, Config

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS posts (
    id UUID PRIMARY KEY,
    author VARCHAR(64) NOT NULL,
    content VARCHAR(500) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
)
"""

CREATE_INDEX_SQL = """
CREATE INDEX IF NOT EXISTS posts_created_at_idx ON posts (created_at DESC)
"""

INSERT_SQL = """
INSERT INTO posts (id, author, content, created_at)
VALUES (%s, %s, %s, %s)
RETURNING id, author, content, created_at
"""

SELECT_SQL = """
SELECT id, author, content, created_at
FROM posts
ORDER BY created_at DESC, id DESC
LIMIT %s
"""


class DatabaseError(RuntimeError):
    """DBへ接続できない，またはクエリに失敗したことを示す．"""


# スキーマ初期化は成功するまでリクエストごとに再試行する．
_schema_ready = False


def save_post(config: Config, content: str, author: str) -> dict[str, Any]:
    """投稿を保存し，保存した行を返す．"""
    post_id = uuid.uuid4()
    created_at = datetime.now(timezone.utc)

    def operation(conn: psycopg.Connection) -> dict[str, Any]:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(INSERT_SQL, (post_id, author, content, created_at))
            return _to_post(cur.fetchone())

    return _run(config, operation)


def list_posts(config: Config, limit: int) -> list[dict[str, Any]]:
    """自身のDBに保存されている投稿を新しい順に返す．"""

    def operation(conn: psycopg.Connection) -> list[dict[str, Any]]:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(SELECT_SQL, (limit,))
            return [_to_post(row) for row in cur.fetchall()]

    return _run(config, operation)


def ping(config: Config) -> None:
    """DBが応答することを確認する．接続できなければ DatabaseError にする．"""

    def operation(conn: psycopg.Connection) -> None:
        with conn.cursor() as cur:
            cur.execute("SELECT 1")

    _run(config, operation)


def _run(config: Config, operation: Callable[[psycopg.Connection], Any]) -> Any:
    """接続して処理を実行し，DBのエラーを DatabaseError にそろえる．"""
    with _connect(config) as conn:
        try:
            return operation(conn)
        except psycopg.errors.UndefinedTable:
            # DBコンテナを作り直した場合など，この接続より前に作ったテーブルが無いことがある．
            # スキーマを作り直して1度だけ再試行する．
            conn.rollback()
            _ensure_schema(conn, force=True)
            try:
                return operation(conn)
            except psycopg.Error as exc:
                raise DatabaseError(_describe(exc)) from exc
        except psycopg.Error as exc:
            raise DatabaseError(_describe(exc)) from exc


def _connect(config: Config) -> psycopg.Connection:
    """DBへ接続し，必要ならスキーマを初期化する．"""
    try:
        conn = psycopg.connect(
            host=config.db_host,
            port=config.db_port,
            dbname=config.db_name,
            user=config.db_user,
            password=config.db_password,
            connect_timeout=DB_CONNECT_TIMEOUT_SECONDS,
        )
    except psycopg.Error as exc:
        raise DatabaseError(_describe(exc)) from exc
    try:
        _ensure_schema(conn)
    except psycopg.Error as exc:
        conn.close()
        raise DatabaseError(_describe(exc)) from exc
    return conn


def _ensure_schema(conn: psycopg.Connection, force: bool = False) -> None:
    """テーブルが無ければ作る．既存の投稿は削除しない．"""
    global _schema_ready
    if _schema_ready and not force:
        return
    with conn.cursor() as cur:
        cur.execute(CREATE_TABLE_SQL)
        cur.execute(CREATE_INDEX_SQL)
    conn.commit()
    _schema_ready = True


def _to_post(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "author": row["author"],
        "content": row["content"],
        "created_at": row["created_at"],
    }


def _describe(exc: Exception) -> str:
    """画面に出せる範囲の短いメッセージにする．接続文字列やパスワードは含めない．"""
    message = str(exc).strip().splitlines()[0] if str(exc).strip() else exc.__class__.__name__
    return f"database error: {message}"
