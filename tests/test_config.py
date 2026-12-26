"""config.py の環境変数の読み込みと検証を確認する．"""

from __future__ import annotations

import unittest

from app.config import ConfigError, load_config


class LoadConfigTest(unittest.TestCase):
    def test_defaults_when_env_is_empty(self) -> None:
        config = load_config({})
        self.assertEqual(config.node_name, "anonymous")
        self.assertEqual(config.app_port, 8080)
        self.assertEqual(config.db_host, "db")
        self.assertEqual(config.db_port, 5432)
        self.assertEqual(config.db_name, "sns")
        self.assertEqual(config.db_user, "sns")
        self.assertEqual(config.db_password, "")
        self.assertEqual(config.peer_urls, ())
        self.assertEqual(config.peer_timeout, 3.0)

    def test_reads_all_values(self) -> None:
        config = load_config(
            {
                "NODE_NAME": "  Alice  ",
                "APP_PORT": "9000",
                "DB_HOST": "database",
                "DB_PORT": "5433",
                "DB_NAME": "sns2",
                "DB_USER": "user2",
                "DB_PASSWORD": "secret",
                "PEER_URLS": "http://192.168.1.11:8080",
                "PEER_TIMEOUT": "1.5",
            }
        )
        self.assertEqual(config.node_name, "Alice")
        self.assertEqual(config.app_port, 9000)
        self.assertEqual(config.db_host, "database")
        self.assertEqual(config.db_port, 5433)
        self.assertEqual(config.db_name, "sns2")
        self.assertEqual(config.db_user, "user2")
        self.assertEqual(config.db_password, "secret")
        self.assertEqual(config.peer_urls, ("http://192.168.1.11:8080",))
        self.assertEqual(config.peer_timeout, 1.5)

    def test_peer_urls_ignores_empty_items_and_duplicates(self) -> None:
        config = load_config(
            {
                "PEER_URLS": " http://a:8080/ , ,http://b:8080,http://a:8080",
            }
        )
        self.assertEqual(config.peer_urls, ("http://a:8080", "http://b:8080"))

    def test_peer_urls_rejects_unsupported_scheme(self) -> None:
        with self.assertRaises(ConfigError):
            load_config({"PEER_URLS": "ftp://a:8080"})

    def test_peer_urls_rejects_url_without_host(self) -> None:
        with self.assertRaises(ConfigError):
            load_config({"PEER_URLS": "http://"})

    def test_rejects_invalid_port(self) -> None:
        with self.assertRaises(ConfigError):
            load_config({"APP_PORT": "70000"})
        with self.assertRaises(ConfigError):
            load_config({"DB_PORT": "not-a-number"})

    def test_rejects_invalid_timeout(self) -> None:
        with self.assertRaises(ConfigError):
            load_config({"PEER_TIMEOUT": "0"})
        with self.assertRaises(ConfigError):
            load_config({"PEER_TIMEOUT": "soon"})


if __name__ == "__main__":
    unittest.main()
