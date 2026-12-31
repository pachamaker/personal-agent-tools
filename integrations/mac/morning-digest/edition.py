"""Local draft assembly and source registry."""
import argparse
from contextlib import contextmanager
from datetime import date
import json
import os
from pathlib import Path
import re
import sqlite3
from urllib.parse import unquote_plus, urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parent
SOURCE_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
TRACKERS = {"fbclid", "gclid", "mc_cid", "mc_eid"}
MAIL_LINK_KEYS = {"email", "recipient", "signature", "sig", "auth", "access_token",
                  "token", "unsubscribe", "x-amz-signature", "x-goog-signature", "jwt"}
COVERAGE_NAMES = {
    "checked": "проверен",
    "partial": "частичное покрытие",
    "no_items": "поступлений не найдено",
    "no_match": "подходящих материалов не найдено",
    "unavailable": "недоступен",
}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def required_text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} должен быть непустой строкой")
    return value.strip()


def canonical_url(value):
    url = required_text(value, "URL")
    parts = urlsplit(url)
    if (parts.scheme not in {"https", "http"} or not parts.hostname
            or parts.username is not None or any(char.isspace() or char in "<>" for char in url)):
        raise ValueError(f"Ожидался публичный HTTP(S) URL: {url}")
    host = parts.hostname.lower()
    if ":" in host:
        host = f"[{host}]"
    if parts.port is not None and (parts.scheme, parts.port) not in {("https", 443), ("http", 80)}:
        host += f":{parts.port}"
    params = []
    for pair in parts.query.split("&"):
        key = unquote_plus(pair.split("=", 1)[0]).lower()
        if not key.startswith("utm_") and key not in TRACKERS:
            params.append(pair)
    fragment = parts.fragment if parts.fragment.startswith(("/", "!")) else ""
    return urlunsplit((parts.scheme, host, parts.path or "/", "&".join(params), fragment))


def prepare_source(source_id, title, kind, url=None):
    if not isinstance(source_id, str) or not SOURCE_ID.fullmatch(source_id):
        raise ValueError("ID источника: до 64 символов, строчные латинские буквы, цифры, дефис или подчёркивание")
    return {
        "id": source_id,
        "title": required_text(title, "Название"),
        "kind": required_text(kind, "Тип"),
        "url": canonical_url(url) if url is not None else None,
    }


@contextmanager
def database():
    path = Path(os.environ.get(
        "MORNING_DIGEST_DB", Path.home() / "Library/Application Support/Morning Digest/edition.sqlite3"
    )).expanduser()
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    connection = sqlite3.connect(path, timeout=15)
    try:
        connection.row_factory = sqlite3.Row
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("""CREATE TABLE IF NOT EXISTS sources (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, kind TEXT NOT NULL, url TEXT
            )""")
            connection.execute("""CREATE TABLE IF NOT EXISTS drafts (
                date TEXT PRIMARY KEY, payload TEXT NOT NULL
            )""")
            connection.execute("""CREATE TABLE IF NOT EXISTS live_drafts (
                date TEXT PRIMARY KEY, payload TEXT NOT NULL
            )""")
            connection.execute("""CREATE TABLE IF NOT EXISTS combined_drafts (
                date TEXT PRIMARY KEY, payload TEXT NOT NULL
            )""")
            if connection.execute("PRAGMA user_version").fetchone()[0] == 0:
                initial_sources = read_json(ROOT / "demo/sources.json")
                connection.executemany(
                    "INSERT OR IGNORE INTO sources VALUES (:id, :title, :kind, :url)", initial_sources
                )
                connection.execute("PRAGMA user_version = 1")
            yield connection
    finally:
        connection.close()


def list_sources():
    with database() as connection:
        return [dict(row) for row in connection.execute("SELECT * FROM sources ORDER BY kind, title, id")]


def add_source(source_id, title, kind, url=None):
    source = prepare_source(source_id, title, kind, url)
    with database() as connection:
        existing = connection.execute("SELECT * FROM sources WHERE id = ?", (source_id,)).fetchone()
        if existing:
            if dict(existing) != source:
                raise ValueError(f"Источник с ID {source_id} уже существует с другими параметрами")
            return {"created": False, "source": source}
        connection.execute("INSERT INTO sources VALUES (:id, :title, :kind, :url)", source)
        return {"created": True, "source": source}


def prepared_card(card, sources):
    if not isinstance(card, dict):
        raise ValueError("Карточка должна быть объектом")
    source_id = required_text(card.get("source_id"), "source_id")
    if source_id not in sources:
        raise ValueError(f"Источник {source_id} отсутствует в реестре")
    tags, links = card.get("tags", []), card.get("links")
    if not isinstance(tags, list) or not isinstance(links, list) or not links:
        raise ValueError("Карточке нужны массив tags и непустой массив links")
    normalized = {}
    for link in links:
        if not isinstance(link, dict):
            raise ValueError("Ссылка должна содержать url и опциональный label")
        original_url = required_text(link.get("url"), "URL")
        key = canonical_url(original_url)
        if sources[source_id]["kind"].casefold() == "email":
            parts = urlsplit(original_url)
            parameters = {unquote_plus(pair.split("=", 1)[0]).casefold() for pair in parts.query.split("&")}
            if (parts.hostname in {"mail.google.com", "outlook.live.com", "outlook.office.com"}
                    or (parts.hostname == "www.icloud.com" and parts.path.startswith("/mail"))
                    or "unsubscribe" in parts.path.casefold()
                    or parameters & MAIL_LINK_KEYS):
                raise ValueError("Для карточки из почты нужна публичная ссылка на оригинал без служебных параметров")
        match = link.get("match", True)
        if not isinstance(match, bool):
            raise ValueError("match должен быть логическим значением")
        entry = normalized.setdefault(key, {
            "key": key,
            "url": original_url,
            "label": required_text(link.get("label", original_url), "label"),
            "source_ids": [source_id],
            "match": False,
        })
        entry["match"] = entry["match"] or match
    story_id = card.get("story_id")
    return {
        "title": required_text(card.get("title"), "Заголовок"),
        "summary": required_text(card.get("summary"), "Сводка"),
        "section": required_text(card.get("section"), "Рубрика"),
        "story_ids": [required_text(story_id, "story_id")] if story_id is not None else [],
        "tags": [required_text(tag, "Тег") for tag in tags],
        "links": list(normalized.values()),
        "source_ids": [source_id],
    }


def merge_cards(cards, sources, base_cards=()):
    prepared = [
        {**card, "links": [
            {**link, "key": canonical_url(link["url"]), "match": link.get("match", True)}
            for link in card["links"]
        ]}
        for card in base_cards
    ] + [prepared_card(card, sources) for card in cards]
    parent = list(range(len(prepared)))

    def root(index):
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    seen = {}
    for index, card in enumerate(prepared):
        keys = [("story", key) for key in card["story_ids"]]
        keys += [("url", link["key"]) for link in card["links"] if link["match"]]
        for key in keys:
            other = seen.setdefault(key, index)
            first, second = sorted((root(index), root(other)))
            parent[second] = first

    groups = {}
    for index, card in enumerate(prepared):
        groups.setdefault(root(index), []).append(card)

    masters = []
    for group in groups.values():
        master = group[0].copy()
        master["source_ids"] = list(dict.fromkeys(source for card in group for source in card["source_ids"]))
        master["story_ids"] = list(dict.fromkeys(story for card in group for story in card["story_ids"]))
        tags = {}
        links = {}
        for card in group:
            for tag in card["tags"]:
                tags.setdefault(tag.casefold(), tag)
            for link in card["links"]:
                saved = links.setdefault(link["key"], {
                    "url": link["url"], "label": link["label"], "source_ids": [], "match": False
                })
                saved["match"] = saved["match"] or link["match"]
                for source in link["source_ids"]:
                    if source not in saved["source_ids"]:
                        saved["source_ids"].append(source)
        master["tags"] = list(tags.values())
        master["links"] = list(links.values())
        for link in master["links"]:
            if link["match"]:
                del link["match"]
        masters.append(master)
    return masters


def source_coverage(entries, sources):
    if not isinstance(entries, list) or not entries:
        raise ValueError("Для общего черновика укажи результаты проверки источников")
    seen = set()
    coverage = []
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) - {"source_id", "status", "count"}:
            raise ValueError("В отчёте охвата допустимы только source_id, status и count")
        source_id = required_text(entry.get("source_id"), "source_id")
        status = required_text(entry.get("status"), "status")
        count = entry.get("count")
        if source_id not in sources or source_id in seen or status not in COVERAGE_NAMES:
            raise ValueError(f"Недопустимый статус или источник в отчёте: {source_id}")
        if count is not None and (type(count) is not int or count < 0):
            raise ValueError("count должен быть неотрицательным целым числом")
        seen.add(source_id)
        coverage.append({"source_id": source_id, "status": status, "count": count})
    return coverage


def assemble_draft(issue_date, cards=None, cards_path=None, *, live=False, combined=False,
                   coverage=None, base_card_indices=None):
    if date.fromisoformat(issue_date).isoformat() != issue_date:
        raise ValueError("Формат даты: ГГГГ-ММ-ДД")
    if live and combined:
        raise ValueError("Выбери один режим: live или combined")
    table, suffix = ("drafts", "")
    if live:
        table, suffix = ("live_drafts", "-live")
    elif combined:
        table, suffix = ("combined_drafts", "-combined")
    with database() as connection:
        old = connection.execute(f"SELECT payload FROM {table} WHERE date = ?", (issue_date,)).fetchone()
        if old:
            return json.loads(old["payload"])
        if cards is None:
            path = cards_path
            if path is None and not (live or combined):
                path = ROOT / "demo" / f"{issue_date}.json"
            if combined and path is None:
                cards = []
            elif path is None or not path.is_file():
                raise ValueError(f"Для {issue_date} передай готовые карточки")
            else:
                cards = read_json(path)
        sources = {row["id"]: dict(row) for row in connection.execute("SELECT * FROM sources")}
        base_cards = []
        if combined:
            row = connection.execute("SELECT payload FROM live_drafts WHERE date = ?", (issue_date,)).fetchone()
            if row:
                base_cards = json.loads(row["payload"])["cards"]
            if base_card_indices is not None:
                if (any(type(index) is not int or not 0 <= index < len(base_cards) for index in base_card_indices)
                        or len(set(base_card_indices)) != len(base_card_indices)):
                    raise ValueError("Индексы карточек исходного выпуска должны быть уникальными и начинаться с нуля")
                base_cards = [base_cards[index] for index in base_card_indices]
            coverage = source_coverage(coverage, sources)
        if not isinstance(cards, list) or not (cards or base_cards):
            raise ValueError("Передай непустой массив карточек или собери живой выпуск для этой даты")
        masters = merge_cards(cards, sources, base_cards)
        if combined and len(masters) > 5:
            raise ValueError("В выпуске больше пяти материалов. Выбери позиции исходных карточек или сократи новые")
        used_sources = dict.fromkeys(source for card in masters for source in card["source_ids"])
        if combined:
            used_sources.update(dict.fromkeys(entry["source_id"] for entry in coverage))
        draft = {
            "id": f"morning-digest-{issue_date}{suffix}",
            "date": issue_date,
            "status": "draft",
            "cards": masters,
            "sources": [sources[source] for source in used_sources],
        }
        if combined:
            draft["coverage"] = coverage
        connection.execute(f"INSERT INTO {table} VALUES (?, ?)", (issue_date, json.dumps(draft, ensure_ascii=False)))
        return draft


def recent_live_links():
    with database() as connection:
        rows = connection.execute("""SELECT payload FROM (
            SELECT date, payload FROM live_drafts WHERE date NOT IN (SELECT date FROM combined_drafts)
            UNION ALL SELECT date, payload FROM combined_drafts
        ) ORDER BY date DESC LIMIT 30""").fetchall()
    return list(dict.fromkeys(
        canonical_url(link["url"])
        for row in rows
        for card in json.loads(row["payload"])["cards"]
        for link in card["links"]
        if link.get("match", True)
    ))


def markdown(draft):
    lines = [f"# Утренний выпуск · {draft['date']}", "", "Черновик", ""]
    sections = {}
    for card in draft["cards"]:
        sections.setdefault(card["section"], []).append(card)
    for section, cards in sections.items():
        lines.extend([f"## {section}", ""])
        for card in cards:
            lines.extend([f"### {card['title']}", "", card["summary"], ""])
            if card["tags"]:
                lines.extend([" · ".join(card["tags"]), ""])
            for link in card["links"]:
                label = re.sub(r"([\\\[\]])", r"\\\1", link["label"])
                lines.append(f"- [{label}](<{link['url']}>)")
            lines.append("")
    if "coverage" in draft:
        titles = {source["id"]: source["title"] for source in draft["sources"]}
        lines.extend(["## Проверка источников", ""])
        for entry in draft["coverage"]:
            count = f" ({entry['count']})" if entry["count"] is not None else ""
            lines.append(f"- {titles[entry['source_id']]} — {COVERAGE_NAMES[entry['status']]}{count}")
        lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Собрать локальный черновик «Утреннего выпуска»")
    commands = parser.add_subparsers(dest="command", required=True)
    draft = commands.add_parser("draft")
    draft.add_argument("date")
    draft.add_argument("--cards", type=Path)
    draft.add_argument("--json", action="store_true")
    draft.add_argument("--live", action="store_true")
    draft.add_argument("--combined", action="store_true")
    draft.add_argument("--coverage", type=Path)
    draft.add_argument("--base-card-index", type=int, action="append")
    commands.add_parser("sources")
    source = commands.add_parser("add-source")
    source.add_argument("id")
    source.add_argument("title")
    source.add_argument("kind")
    source.add_argument("--url")
    args = parser.parse_args()
    try:
        if args.command == "draft":
            result = assemble_draft(args.date, cards_path=args.cards, live=args.live, combined=args.combined,
                                    coverage=read_json(args.coverage) if args.coverage else None,
                                    base_card_indices=args.base_card_index)
            if not args.json:
                print(markdown(result))
                return
        elif args.command == "sources":
            result = list_sources()
        else:
            result = add_source(args.id, args.title, args.kind, args.url)
        print(json.dumps(result, indent=2, ensure_ascii=False))
    except (ValueError, OSError, sqlite3.Error) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
