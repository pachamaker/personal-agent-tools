"""STDIO tools for the local Morning Digest plugin."""
from typing import Any

from mcp.server.fastmcp import FastMCP

import edition
from telegram_source import read_telegram

server = FastMCP("Утренний выпуск")


@server.tool(annotations={"idempotentHint": True, "destructiveHint": False, "openWorldHint": False})
def assemble_draft(issue_date: str, cards: list[dict] | None = None, live: bool = False) -> dict[str, Any]:
    """Собрать локальный черновик на дату ГГГГ-ММ-ДД или вернуть сохранённый.

    Для 2026-12-05 доступны готовые карточки. На другую дату передай карточки в порядке
    приоритета. Поля: title, summary, section, source_id, links [{url, label?, match?}],
    tags и необязательный story_id. Ставь match=false у справочных ссылок, общих для
    разных сюжетов. Они останутся в выпуске и не повлияют на поиск дублей.
    С live=true сохраняется отдельный свежий выпуск и для первого запуска нужны готовые карточки.
    """
    return edition.assemble_draft(issue_date, cards=cards, live=live)


@server.tool(annotations={"readOnlyHint": True, "openWorldHint": True})
def list_telegram_candidates(issue_date: str, days: int = 2, limit_per_channel: int = 5) -> dict[str, Any]:
    """Прочитать посты публичных Telegram-каналов из реестра через DataToll.

    Дата выпуска и окно считаются по Москве. days от 1 до 7, limit_per_channel от 1 до 20.
    Статус и свежие посты возвращаются отдельно по каждому каналу.
    """
    return read_telegram(issue_date, days, limit_per_channel)


@server.tool(annotations={"readOnlyHint": True, "openWorldHint": False})
def get_ai_digest_context() -> dict[str, Any]:
    """Вернуть правила ai_digest и URL из последних 30 живых выпусков для отбора без повторов."""
    rules = edition.ROOT / "skills/assemble-morning-digest/references/ai-digest.md"
    return {"source_id": "ai_digest", "rules": rules.read_text(encoding="utf-8"),
            "recent_live_links": edition.recent_live_links()}


@server.tool(annotations={"readOnlyHint": True, "openWorldHint": False})
def list_reddit_and_mail_sources() -> dict[str, Any]:
    """Вернуть зарегистрированные Reddit и почтовые источники для чтения средствами текущего чата."""
    sources = edition.list_sources()
    return {"reddit": [s for s in sources if s["kind"].casefold() == "reddit"],
            "email": [s for s in sources if s["kind"].casefold() == "email"]}


@server.tool(annotations={"idempotentHint": True, "destructiveHint": False, "openWorldHint": False})
def assemble_combined_draft(issue_date: str, cards: list[dict] | None = None,
                            coverage: list[dict] | None = None,
                            base_card_indices: list[int] | None = None) -> dict[str, Any]:
    """Сохранить общий черновик рядом с live или повторно открыть его.

    Карточки из live этой даты переносятся и объединяются с cards. В cards передавай только
    публичные ссылки и редакционные пересказы. Если нужен выбор из live, укажи до пяти
    уникальных base_card_indices с отсчётом от нуля. Общий предел — пять карточек.
    coverage содержит source_id, status
    (checked, partial, no_items, no_match, unavailable) и необязательный count. Содержимое писем,
    заголовки писем, внутренние адреса и идентификаторы сообщений не передавай.
    """
    return edition.assemble_draft(issue_date, cards=cards, combined=True, coverage=coverage,
                                  base_card_indices=base_card_indices)


@server.tool(annotations={"readOnlyHint": True, "openWorldHint": False})
def list_sources() -> list[dict[str, Any]]:
    """Показать локальный реестр источников «Утреннего выпуска»."""
    return edition.list_sources()


@server.tool(annotations={"idempotentHint": True, "destructiveHint": False, "openWorldHint": False})
def add_source(source_id: str, title: str, kind: str, url: str | None = None) -> dict[str, Any]:
    """Добавить источник в локальный реестр. source_id уникален, kind — расширяемое название платформы или типа входа."""
    return edition.add_source(source_id, title, kind, url)


if __name__ == "__main__":
    server.run()
