"""Read registered public Telegram channels through the DataToll MCP."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta, timezone
import json
import re
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from edition import list_sources

ENDPOINT = "https://datatoll.app/mcp"
MOSCOW = ZoneInfo("Europe/Moscow")
CHANNEL = re.compile(r"[A-Za-z0-9_]{5,32}")


def channel_name(url):
    if not url:
        return None
    parts = urlsplit(url)
    name = parts.path.strip("/").removeprefix("s/")
    if parts.hostname not in {"t.me", "telegram.me"} or not CHANNEL.fullmatch(name):
        return None
    return name


def read_channel(source, since, until, limit):
    report = {"source_id": source["id"], "name": source["title"], "posts": []}
    name = channel_name(source["url"])
    if name is None:
        return report | {"status": "unavailable", "reason": "Нужна ссылка на публичный канал Telegram"}

    body = {
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": "extract_telegram_channel_intel", "arguments": {
            "channel": name, "since_date": since.astimezone(timezone.utc).date().isoformat(),
            # Запрашиваем ограниченный запас, чтобы отфильтровать даты до отбора.
            "max_messages": min(20, limit * 2),
        }},
    }
    request = Request(ENDPOINT, json.dumps(body).encode("utf-8"), headers={
        "Content-Type": "application/json", "Accept": "application/json, text/event-stream",
    })
    try:
        with urlopen(request, timeout=15) as response:
            payload = json.load(response)
        result = payload.get("result") or {}
        data = result.get("structuredContent") or {}
        if result.get("isError") or not isinstance(data.get("items"), list):
            return report | {"status": "unavailable", "reason": "MCP не вернул список постов"}
        valid = 0
        for item in data["items"]:
            if not isinstance(item, dict):
                continue
            timestamp, url = item.get("published_at"), item.get("message_url")
            if not isinstance(timestamp, str) or not isinstance(url, str):
                continue
            try:
                published_at = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
                post = urlsplit(url)
            except ValueError:
                continue
            if (post.scheme != "https" or post.netloc.lower() != "t.me"
                    or not re.fullmatch(rf"/{re.escape(name)}/[0-9]+", post.path, re.I)
                    or published_at.tzinfo is None):
                continue
            valid += 1
            if since <= published_at < until:
                text, links = item.get("text"), item.get("links")
                report["posts"].append({
                    "published_at": published_at.astimezone(MOSCOW).isoformat(),
                    "url": url, "text": text if isinstance(text, str) else "",
                    "links": [link for link in links if isinstance(link, str)] if isinstance(links, list) else [],
                })
        if data["items"] and not valid:
            return report | {"status": "unavailable", "reason": "MCP вернул посты без проверяемой даты или ссылки"}
        report["posts"].sort(key=lambda post: post["published_at"], reverse=True)
        report["posts"] = report["posts"][:limit]
        return report | {"status": "ok" if report["posts"] else "no_posts"}
    except (OSError, KeyError, TypeError, ValueError) as error:
        return report | {"status": "unavailable", "reason": type(error).__name__}


def read_telegram(issue_date, days=2, limit_per_channel=5):
    day = date.fromisoformat(issue_date)
    if day.isoformat() != issue_date or not 1 <= days <= 7 or not 1 <= limit_per_channel <= 20:
        raise ValueError("Нужны дата ГГГГ-ММ-ДД, days от 1 до 7 и limit_per_channel от 1 до 20")
    until = datetime.combine(day + timedelta(days=1), time.min, MOSCOW)
    since = until - timedelta(days=days)
    channels = [source for source in list_sources() if source["kind"].casefold() == "telegram"]
    with ThreadPoolExecutor(max_workers=4) as executor:
        reports = list(executor.map(lambda source: read_channel(source, since, until, limit_per_channel), channels))
    return {"from": since.isoformat(), "until": until.isoformat(), "channels": reports}
