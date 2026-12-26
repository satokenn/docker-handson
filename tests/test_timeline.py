"""投稿の統合，重複除去，並べ替えを確認する．"""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from app.peers import PeerResult
from app.timeline import build_timeline, to_json

BASE = datetime(2024, 5, 1, 12, 0, 0, tzinfo=timezone.utc)


def post(post_id: str, minutes: int, author: str = "someone") -> dict:
    return {
        "id": post_id,
        "author": author,
        "content": f"content {post_id}",
        "created_at": BASE + timedelta(minutes=minutes),
    }


class BuildTimelineTest(unittest.TestCase):
    def test_merges_local_and_peer_posts_in_descending_order(self) -> None:
        local = [post("00000000-0000-0000-0000-000000000001", 0)]
        peer = PeerResult(
            url="http://192.168.1.11:8080",
            source_name="Bob",
            posts=[post("00000000-0000-0000-0000-000000000002", 5)],
        )

        timeline = build_timeline("Alice", local, [peer])

        self.assertEqual([item["id"] for item in timeline], [peer.posts[0]["id"], local[0]["id"]])
        self.assertEqual(timeline[0]["source"], "Bob")
        self.assertEqual(timeline[0]["source_url"], "http://192.168.1.11:8080")
        self.assertEqual(timeline[1]["source"], "Alice")
        self.assertIsNone(timeline[1]["source_url"])

    def test_removes_duplicated_post_ids(self) -> None:
        duplicated = post("00000000-0000-0000-0000-000000000003", 1)
        local = [duplicated]
        peers = [
            PeerResult(url="http://a:8080", source_name="A", posts=[duplicated]),
            PeerResult(url="http://b:8080", source_name="B", posts=[duplicated]),
        ]

        timeline = build_timeline("Alice", local, peers)

        self.assertEqual(len(timeline), 1)
        self.assertEqual(timeline[0]["source"], "Alice")

    def test_orders_same_timestamp_deterministically(self) -> None:
        first = post("00000000-0000-0000-0000-00000000000a", 2)
        second = post("00000000-0000-0000-0000-00000000000b", 2)

        timeline = build_timeline("Alice", [first, second], [])

        self.assertEqual([item["id"] for item in timeline], [second["id"], first["id"]])

    def test_failed_peer_does_not_remove_posts(self) -> None:
        local = [post("00000000-0000-0000-0000-000000000004", 0)]
        failed = PeerResult(url="http://a:8080", source_name="A", error="timeout after 3s")

        timeline = build_timeline("Alice", local, [failed])

        self.assertEqual(len(timeline), 1)
        self.assertEqual(timeline[0]["id"], local[0]["id"])

    def test_created_at_is_returned_as_utc_iso_8601(self) -> None:
        naive = post("00000000-0000-0000-0000-000000000005", 0)
        naive["created_at"] = datetime(2024, 5, 1, 21, 0, 0)  # タイムゾーンなしはUTCとして扱う

        timeline = build_timeline("Alice", [naive], [])

        self.assertEqual(timeline[0]["created_at"], "2024-05-01T21:00:00+00:00")

    def test_to_json_can_hide_source_fields(self) -> None:
        local = post("00000000-0000-0000-0000-000000000006", 0)

        payload = to_json(local)

        self.assertEqual(
            set(payload), {"id", "author", "content", "created_at"}
        )


if __name__ == "__main__":
    unittest.main()
