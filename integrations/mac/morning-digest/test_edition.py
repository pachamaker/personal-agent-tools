import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import edition

ROOT = Path(__file__).parent


def card(title, *urls, story_id=None, source_id="ai_digest", tags=None):
    return {
        "title": title,
        "summary": title,
        "section": "Тест",
        "source_id": source_id,
        "story_id": story_id,
        "tags": tags or [],
        "links": [url if isinstance(url, dict) else {"url": url} for url in urls],
    }


class DraftTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.database_path = Path(directory.name) / "edition.sqlite3"
        environment = patch.dict(os.environ, {"MORNING_DIGEST_DB": str(self.database_path)})
        environment.start()
        self.addCleanup(environment.stop)

    def test_demo_merges_telegram_and_digest(self):
        draft = edition.assemble_draft("2026-12-05")
        self.assertEqual(len(draft["cards"]), 4)
        master = draft["cards"][0]
        self.assertEqual(master["source_ids"], ["ai_digest", "telegram-leadgr"])
        self.assertEqual(master["tags"], ["ai_digest", "evals", "telegram", "agent-skills"])
        self.assertEqual(master["links"][0]["source_ids"], master["source_ids"])
        self.assertEqual(len(master["links"]), 2)

    def test_same_date_uses_saved_snapshot(self):
        first = edition.assemble_draft("2026-12-05")
        edition.add_source("future", "Будущий источник", "new-kind", "https://example.org/news")
        self.assertEqual(edition.assemble_draft("2026-12-05", cards_path=Path("/unavailable.json")), first)
        later = edition.assemble_draft("2026-12-06", [card("Новая", "https://example.org/news/1", source_id="future")])
        self.assertEqual(later["sources"][0]["id"], "future")

    def test_live_snapshot_is_separate_and_reopens_without_input(self):
        demo = edition.assemble_draft("2026-12-05")
        with self.assertRaises(ValueError):
            edition.assemble_draft("2026-12-05", live=True)
        story = card("Живая карточка", "https://example.org/live",
                     {"url": "https://example.org/context", "match": False})
        live = edition.assemble_draft("2026-12-05", [story], live=True)
        self.assertEqual(live["id"], "morning-digest-2026-12-05-live")
        self.assertEqual(edition.assemble_draft("2026-12-05", live=True), live)
        self.assertEqual(edition.assemble_draft("2026-12-05"), demo)
        self.assertEqual(edition.recent_live_links(), ["https://example.org/live"])

    def test_combined_preserves_live_and_unions_provenance(self):
        primary = "https://example.org/original"
        discussion = "https://www.reddit.com/r/ObsidianMD/comments/example/"
        ai = card("Главное", primary, story_id="same", tags=["ai_digest"])
        telegram = card("Обзор", primary, "https://t.me/leadgr/1", source_id="telegram-leadgr", tags=["telegram"])
        live = edition.assemble_draft("2026-12-05", [ai, telegram], live=True)
        coverage = [
            {"source_id": "reddit-obsidianmd", "status": "checked", "count": 1},
            {"source_id": "medium-daily", "status": "no_items", "count": 0},
        ]
        reddit = card("Обсуждение", discussion, story_id="same", source_id="reddit-obsidianmd", tags=["reddit"])
        draft = edition.assemble_draft("2026-12-05", [reddit], combined=True, coverage=coverage)
        self.assertEqual([draft["id"], len(draft["cards"])], ["morning-digest-2026-12-05-combined", 1])
        self.assertEqual(draft["cards"][0]["source_ids"], ["ai_digest", "telegram-leadgr", "reddit-obsidianmd"])
        self.assertEqual([link["url"] for link in draft["cards"][0]["links"]],
                         [primary, "https://t.me/leadgr/1", discussion])
        self.assertEqual(draft["cards"][0]["tags"], ["ai_digest", "telegram", "reddit"])
        self.assertEqual(edition.assemble_draft("2026-12-05", combined=True), draft)
        self.assertEqual(edition.assemble_draft("2026-12-05", live=True), live)
        self.assertEqual(edition.recent_live_links(), [primary, "https://t.me/leadgr/1", discussion])
        self.assertIn("Medium Digest — поступлений не найдено (0)", edition.markdown(draft))

    def test_combined_coverage_rejects_mail_metadata_and_keeps_date_free(self):
        story = card("Новая карточка", "https://example.org/news")
        status = {"source_id": "medium-daily", "status": "no_items", "count": 0}
        with self.assertRaises(ValueError):
            edition.assemble_draft("2026-12-06", [story], combined=True,
                                   coverage=[status | {"subject": "Служебное письмо"}])
        actual = edition.assemble_draft("2026-12-06", [story], combined=True, coverage=[status])
        self.assertEqual(actual["coverage"], [status])

    def test_combined_requires_selecting_base_cards_when_limit_exceeded(self):
        issues = [card(str(i), f"https://example.org/stories/{i}") for i in range(5)]
        edition.assemble_draft("2026-12-05", issues, live=True)
        candidate = card("Reddit", "https://www.reddit.com/r/ObsidianMD/comments/example/")
        coverage = [{"source_id": "reddit-obsidianmd", "status": "checked"}]
        with self.assertRaises(ValueError):
            edition.assemble_draft("2026-12-05", [candidate], combined=True, coverage=coverage)
        draft = edition.assemble_draft("2026-12-05", [candidate], combined=True, coverage=coverage,
                                       base_card_indices=[0, 1, 2, 3])
        self.assertEqual([item["title"] for item in draft["cards"]], ["0", "1", "2", "3", "Reddit"])

    def test_mail_card_rejects_private_links_and_keeps_public_original(self):
        for url in ("https://example.org/story?token=example", "https://mail.google.com/mail/u/0/#inbox"):
            with self.assertRaises(ValueError):
                edition.assemble_draft("2026-12-05", [card("Рассылка", url, source_id="medium-daily")], live=True)
        public = "https://medium.com/@author/story"
        issue = edition.assemble_draft("2026-12-05", [card("Рассылка", public, source_id="medium-daily")], live=True)
        self.assertEqual(issue["cards"][0]["links"][0]["url"], public)

    def test_concurrent_cli_builds_save_once(self):
        command = [sys.executable, str(ROOT / "edition.py"), "draft", "2026-12-05", "--json"]
        processes = [subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(2)]
        results = [process.communicate(timeout=10) for process in processes]
        self.assertEqual([process.returncode for process in processes], [0, 0], results)
        self.assertEqual(results[0][0], results[1][0])
        with sqlite3.connect(self.database_path) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM drafts").fetchone()[0], 1)

    def test_transitive_merge_keeps_first_and_preserves_links(self):
        drafts = edition.assemble_draft("2026-12-06", [
            card("Первая", "https://EXAMPLE.org/a?utm_source=one#part", tags=["AI"]),
            card("Вторая", "https://example.org/b", story_id="related", tags=["management"]),
            card("Мост", "https://example.org/a", story_id="related",
                 source_id="telegram-leadgr", tags=["ai", "telegram"]),
        ])
        first, = drafts["cards"]
        self.assertEqual(first["title"], "Первая")
        self.assertEqual(first["tags"], ["AI", "management", "telegram"])
        self.assertEqual(first["links"][0]["url"], "https://EXAMPLE.org/a?utm_source=one#part")
        self.assertEqual(first["links"][0]["source_ids"], ["ai_digest", "telegram-leadgr"])
        self.assertEqual(first["links"][1]["url"], "https://example.org/b")

    def test_meaningful_queries_and_context_links_are_distinct(self):
        background = {"url": "https://example.org/background", "match": False}
        first = card("A", "https://example.org/article?id=1", background)
        second = card("B", "https://example.org/article?id=2", background)
        result = edition.assemble_draft("2026-12-06", [first, second])
        self.assertEqual([c["title"] for c in result["cards"]], ["A", "B"])
        self.assertTrue(all(len(item["links"]) == 2 for item in result["cards"]))

    def test_hash_routes_and_non_utf8_queries_are_distinct(self):
        urls = [
            "https://example.org/#/article1", "https://example.org/#/article2",
            "https://example.org/article?id=%FE", "https://example.org/article?id=%FF",
        ]
        result = edition.assemble_draft("2026-12-06", [card(url, url) for url in urls])
        self.assertEqual(len(result["cards"]), 4)

    def test_markdown_retains_clickable_source_syntax(self):
        result = edition.assemble_draft("2026-12-06", [
            card("A", {"url": "https://example.org/fox(bar", "label": "[фото]"}),
        ])
        self.assertIn(r"[\[фото\]](<https://example.org/fox(bar>)", edition.markdown(result))

    def test_registry_add_repeat_and_conflict(self):
        self.assertNotIn("newsletter", {source["id"] for source in edition.list_sources()})
        args = ("newsletter", "Рассылка", "email")
        self.assertTrue(edition.add_source(*args)["created"])
        self.assertFalse(edition.add_source(*args)["created"])
        with self.assertRaises(ValueError):
            edition.add_source("newsletter", "Другое название", "web")
        selected, = [source for source in edition.list_sources() if source["id"] == "newsletter"]
        self.assertEqual(selected["title"], "Рассылка")

    def test_bad_input_leaves_date_available(self):
        with self.assertRaises(ValueError):
            edition.assemble_draft("2026-12-06", [card("Тест", "file:///tmp/x")])
        result = edition.assemble_draft("2026-12-06", [card("Тест", "https://example.org/x")])
        self.assertEqual(result["status"], "draft")


if __name__ == "__main__":
    unittest.main()
