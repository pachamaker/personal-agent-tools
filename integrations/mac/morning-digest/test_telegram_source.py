from datetime import datetime
import io
import json
import unittest
from unittest.mock import patch

from telegram_source import MOSCOW, read_channel, read_telegram


class TelegramTests(unittest.TestCase):
    def test_moscow_midnight_uses_provider_utc_date_and_skips_bad_rows(self):
        source = {"id": "public", "title": "Public", "url": "https://t.me/abcdef"}
        since = datetime(2026, 12, 5, tzinfo=MOSCOW)
        until = datetime(2026, 12, 6, tzinfo=MOSCOW)
        items = [None, {"published_at": None}, {
            "message_url": "https://t.me/abcdef/1", "published_at": "2026-12-04T22:00:00Z",
            "text": "Материал",
        }, {
            "message_url": "https://t.me/other_channel/2", "published_at": "2026-12-04T22:00:00Z",
        }, {
            "message_url": "https://t.me/abcdef/3", "published_at": "2026-12-04T20:59:59Z",
        }]
        data = {"result": {"structuredContent": {"items": items}}}
        with patch("telegram_source.urlopen", return_value=io.BytesIO(json.dumps(data).encode())) as http:
            result = read_channel(source, since, until, 5)
        self.assertEqual(json.loads(http.call_args.args[0].data)["params"]["arguments"]["since_date"], "2026-12-04")
        self.assertEqual(result["status"], "ok")
        self.assertEqual([post["url"] for post in result["posts"]], ["https://t.me/abcdef/1"])

    def test_private_invite_and_non_telegram_source_are_not_sent(self):
        sources = [
            {"id": "invit", "title": "Invite", "kind": "telegram", "url": "https://t.me/+ABC12345"},
            {"id": "web", "title": "Other", "kind": "web", "url": "https://example.org"},
        ]
        with patch("telegram_source.list_sources", return_value=sources), patch("telegram_source.urlopen") as http:
            result = read_telegram("2026-12-05")
        http.assert_not_called()
        self.assertEqual([(s["source_id"], s["status"]) for s in result["channels"]], [("invit", "unavailable")])
