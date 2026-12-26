"""HTTP APIの振る舞いを確認する．DBとピア通信は差し替える．"""

from __future__ import annotations

import unittest
from datetime import datetime, timezone
from unittest import mock

from app import create_app
from app.config import load_config
from app.db import DatabaseError
from app.peers import PeerResult

LOCAL_POST = {
    "id": "11111111-1111-1111-1111-111111111111",
    "author": "Alice",
    "content": "こんにちは",
    "created_at": datetime(2024, 5, 1, 12, 0, 0, tzinfo=timezone.utc),
}
PEER_POST = {
    "id": "22222222-2222-2222-2222-222222222222",
    "author": "Bob",
    "content": "hello from Bob",
    "created_at": datetime(2024, 5, 1, 12, 5, 0, tzinfo=timezone.utc),
}


class ApiTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.config = load_config(
            {"NODE_NAME": "Alice", "PEER_URLS": "http://192.168.1.11:8080"}
        )
        self.client = create_app(self.config).test_client()


class IndexTest(ApiTestCase):
    def test_serves_screen_with_node_name(self) -> None:
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn("Alice", response.get_data(as_text=True))


class LocalPostsTest(ApiTestCase):
    def test_returns_local_posts_only(self) -> None:
        with mock.patch("app.db.list_posts", return_value=[LOCAL_POST]) as list_posts:
            response = self.client.get("/api/posts/local")

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(payload["node"], "Alice")
        self.assertEqual(payload["posts"], [
            {
                "id": LOCAL_POST["id"],
                "author": "Alice",
                "content": "こんにちは",
                "created_at": "2024-05-01T12:00:00+00:00",
            }
        ])
        list_posts.assert_called_once_with(self.config, 50)

    def test_reports_database_error(self) -> None:
        with mock.patch(
            "app.db.list_posts", side_effect=DatabaseError("database error: refused")
        ):
            response = self.client.get("/api/posts/local")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.get_json()["error"], "database error: refused")


class CreatePostTest(ApiTestCase):
    def test_saves_content_and_returns_created_post(self) -> None:
        with mock.patch("app.db.save_post", return_value=LOCAL_POST) as save_post:
            response = self.client.post("/api/posts", json={"content": "こんにちは"})

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["post"]["author"], "Alice")
        save_post.assert_called_once_with(self.config, "こんにちは", "Alice")

    def test_accepts_boundary_lengths(self) -> None:
        for content in ("a", "a" * 500):
            with mock.patch("app.db.save_post", return_value=LOCAL_POST):
                response = self.client.post("/api/posts", json={"content": content})
            self.assertEqual(response.status_code, 201, content)

    def test_rejects_invalid_content(self) -> None:
        cases = [
            {},
            {"content": ""},
            {"content": "   \n\t "},
            {"content": "a" * 501},
            {"content": 123},
            {"content": None},
        ]
        for body in cases:
            with mock.patch("app.db.save_post") as save_post:
                response = self.client.post("/api/posts", json=body)
            self.assertEqual(response.status_code, 400, body)
            save_post.assert_not_called()

    def test_rejects_non_json_body(self) -> None:
        response = self.client.post(
            "/api/posts", data="content=hello", content_type="application/x-www-form-urlencoded"
        )

        self.assertEqual(response.status_code, 400)

    def test_reports_database_error_without_claiming_success(self) -> None:
        with mock.patch(
            "app.db.save_post", side_effect=DatabaseError("database error: refused")
        ):
            response = self.client.post("/api/posts", json={"content": "hello"})

        self.assertEqual(response.status_code, 503)
        self.assertIn("error", response.get_json())


class TimelineTest(ApiTestCase):
    def test_merges_posts_and_reports_peer_status(self) -> None:
        duplicate = dict(PEER_POST, id=LOCAL_POST["id"])
        peer_results = [
            PeerResult(
                url="http://192.168.1.11:8080",
                source_name="Bob",
                posts=[PEER_POST, duplicate],
            ),
            PeerResult(
                url="http://192.168.1.12:8080",
                source_name="192.168.1.12:8080",
                error="timeout after 3.0s",
            ),
        ]
        with mock.patch("app.db.list_posts", return_value=[LOCAL_POST]), mock.patch(
            "app.peers.fetch_all", return_value=peer_results
        ):
            response = self.client.get("/api/timeline")

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual([post["id"] for post in payload["posts"]],
                         [PEER_POST["id"], LOCAL_POST["id"]])
        self.assertEqual(payload["posts"][0]["source"], "Bob")
        self.assertIsNone(payload["db_error"])
        self.assertEqual(
            payload["peers"],
            [
                {
                    "url": "http://192.168.1.11:8080",
                    "ok": True,
                    "post_count": 2,
                    "error": None,
                },
                {
                    "url": "http://192.168.1.12:8080",
                    "ok": False,
                    "post_count": 0,
                    "error": "timeout after 3.0s",
                },
            ],
        )
        self.assertEqual(
            payload["errors"],
            [{"url": "http://192.168.1.12:8080", "message": "timeout after 3.0s"}],
        )

    def test_keeps_peer_posts_when_database_is_unavailable(self) -> None:
        peer_results = [
            PeerResult(url="http://192.168.1.11:8080", source_name="Bob", posts=[PEER_POST])
        ]
        with mock.patch(
            "app.db.list_posts", side_effect=DatabaseError("database error: refused")
        ), mock.patch("app.peers.fetch_all", return_value=peer_results):
            response = self.client.get("/api/timeline")

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(payload["db_error"], "database error: refused")
        self.assertEqual([post["id"] for post in payload["posts"]], [PEER_POST["id"]])

    def test_works_without_peer_urls(self) -> None:
        config = load_config({"NODE_NAME": "Alice"})
        client = create_app(config).test_client()
        with mock.patch("app.db.list_posts", return_value=[LOCAL_POST]), mock.patch(
            "app.peers.fetch_all", return_value=[]
        ) as fetch_all:
            response = client.get("/api/timeline")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["peers"], [])
        fetch_all.assert_called_once_with((), 3.0)


class HealthTest(ApiTestCase):
    def test_reports_ok_when_database_answers(self) -> None:
        with mock.patch("app.db.ping", return_value=None):
            response = self.client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["status"], "ok")

    def test_reports_degraded_when_database_is_unavailable(self) -> None:
        with mock.patch("app.db.ping", side_effect=DatabaseError("database error: refused")):
            response = self.client.get("/health")

        self.assertEqual(response.status_code, 503)
        payload = response.get_json()
        self.assertEqual(payload["status"], "degraded")
        self.assertEqual(payload["db"], "error")


if __name__ == "__main__":
    unittest.main()
