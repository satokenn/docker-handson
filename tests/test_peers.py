"""他のSNSとのHTTP通信と応答の検証を確認する．"""

from __future__ import annotations

import json
import threading
import time
import unittest
import urllib.error
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from app.peers import PeerError, fetch_all, fetch_posts


def payload(*, node: str | None = "Bob", posts: list | None = None) -> bytes:
    body = {"posts": posts if posts is not None else [post()]}
    if node is not None:
        body["node"] = node
    return json.dumps(body).encode("utf-8")


def post(**overrides) -> dict:
    item = {
        "id": "22222222-2222-2222-2222-222222222222",
        "author": "Bob",
        "content": "hello",
        "created_at": "2024-05-01T12:05:00+00:00",
    }
    item.update(overrides)
    return item


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802 (BaseHTTPRequestHandler の命名)
        route = self.server.routes.get(self.path)
        if route is None:
            self.send_error(404)
            return
        delay, status, body, headers = route
        if delay:
            time.sleep(delay)
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args) -> None:
        """テスト出力を汚さない．"""


class PeerTestServer(ThreadingHTTPServer):
    daemon_threads = True


class PeersTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = PeerTestServer(("127.0.0.1", 0), Handler)
        cls.server.routes = {}
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self) -> None:
        self.server.routes.clear()

    def route(
        self, path: str, status: int, body: bytes, delay: float = 0.0, **headers: str
    ) -> None:
        self.server.routes[path] = (delay, status, body, headers)

    def test_fetches_posts_from_peer(self) -> None:
        self.route("/api/posts/local", 200, payload())

        source_name, posts = fetch_posts(self.base_url, 2.0)

        self.assertEqual(source_name, "Bob")
        self.assertEqual(len(posts), 1)
        self.assertEqual(posts[0]["content"], "hello")
        self.assertEqual(
            posts[0]["created_at"], datetime(2024, 5, 1, 12, 5, 0, tzinfo=timezone.utc)
        )

    def test_falls_back_to_host_when_node_name_is_missing(self) -> None:
        self.route("/api/posts/local", 200, payload(node=None))

        source_name, _ = fetch_posts(self.base_url, 2.0)

        self.assertEqual(source_name, f"127.0.0.1:{self.server.server_address[1]}")

    def test_treats_naive_datetime_as_utc(self) -> None:
        self.route("/api/posts/local", 200, payload(posts=[post(created_at="2024-05-01T12:05:00")]))

        _, posts = fetch_posts(self.base_url, 2.0)

        self.assertEqual(posts[0]["created_at"].tzinfo, timezone.utc)

    def test_limits_number_of_posts(self) -> None:
        many = [
            post(id=f"22222222-2222-2222-2222-{index:012d}") for index in range(60)
        ]
        self.route("/api/posts/local", 200, payload(posts=many))

        _, posts = fetch_posts(self.base_url, 2.0)

        self.assertEqual(len(posts), 50)

    def test_reports_http_error(self) -> None:
        self.route("/api/posts/local", 500, b"boom")

        with self.assertRaises(PeerError) as context:
            fetch_posts(self.base_url, 2.0)

        self.assertIn("HTTP 500", str(context.exception))

    def test_does_not_follow_redirects(self) -> None:
        self.route("/api/posts/local", 302, b"", Location="http://example.invalid/")

        with self.assertRaises(PeerError) as context:
            fetch_posts(self.base_url, 2.0)

        self.assertIn("HTTP 302", str(context.exception))

    def test_reports_invalid_json(self) -> None:
        self.route("/api/posts/local", 200, b"<html>not json</html>")

        with self.assertRaises(PeerError):
            fetch_posts(self.base_url, 2.0)

    def test_reports_missing_posts_list(self) -> None:
        self.route("/api/posts/local", 200, json.dumps({"node": "Bob"}).encode("utf-8"))

        with self.assertRaises(PeerError):
            fetch_posts(self.base_url, 2.0)

    def test_reports_invalid_post(self) -> None:
        for broken in (
            post(id="not-a-uuid"),
            post(created_at="yesterday"),
            {key: value for key, value in post().items() if key != "content"},
        ):
            self.route("/api/posts/local", 200, payload(posts=[broken]))
            with self.assertRaises(PeerError):
                fetch_posts(self.base_url, 2.0)

    def test_times_out(self) -> None:
        self.route("/api/posts/local", 200, payload(), delay=1.0)

        with self.assertRaises(PeerError) as context:
            fetch_posts(self.base_url, 0.2)

        self.assertIn("timeout after 0.2s", str(context.exception))

    def test_reports_connect_timeout_like_response_timeout(self) -> None:
        error = urllib.error.URLError(TimeoutError("timed out"))
        with mock.patch("app.peers._opener.open", side_effect=error):
            with self.assertRaises(PeerError) as context:
                fetch_posts("http://192.0.2.1:8080", 3.0)
        self.assertEqual("timeout after 3.0s", str(context.exception))

    def test_fetch_all_keeps_results_of_reachable_peers(self) -> None:
        self.route("/api/posts/local", 200, payload())
        unreachable = "http://127.0.0.1:1"

        results = fetch_all((unreachable, self.base_url), 2.0)

        self.assertEqual([result.url for result in results], [unreachable, self.base_url])
        self.assertIsNotNone(results[0].error)
        self.assertIsNone(results[1].error)
        self.assertEqual(len(results[1].posts), 1)


if __name__ == "__main__":
    unittest.main()
