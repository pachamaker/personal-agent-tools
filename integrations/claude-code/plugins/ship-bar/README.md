# ship-bar

Строка над полем ввода Claude Code: где ты сейчас и что осталось, чтобы изменения уехали в main.

```
⎇ feat/x · worktree nifty-khayyam · 3 uncommitted · 2 unpushed · PR #46 open   [Commit]
```

- **Состояние:** ветка, worktree (или «main checkout» жёлтым), число незакоммиченных файлов и незапушенных коммитов, номер и статус PR. Обновляется при старте сессии и после каждого хода.
- **Кнопки** отправляют Claude промпт от твоего имени и видны, только когда к месту, и не во время работы Claude:
  - **Commit** (`c`) — есть незакоммиченные файлы: коммиты по Conventional Commits, по одному на логическое изменение.
  - **Push + PR** (`p`) — дерево чистое, ветка не запушена или PR ещё нет: push и PR в main. При открытом PR кнопка называется **Push**.
  - **Merge #N** (`m`) — PR открыт и всё запушено: squash-merge в main.
- **Защита worktree:** если сессия работает в worktree, Bash-команда с `cd` в основной checkout (или папку внутри него) отклоняется, а Claude получает путь внутри worktree. Если защита сама упадёт, команды проходят как обычно.

Горячие клавиши работают, когда строка с кнопками в фокусе (клик или ctrl+x tab). Статус PR берётся из `gh pr view` с таймаутом 5 секунд: без сети или без `gh` эта часть просто не показывается.

## Установка

```bash
claude plugin install ship-bar@toolkit-devx
```

Маркетплейс `toolkit-devx` подключается один раз на каждом Mac — см. [инструкцию для Claude Code](../../README.md#установка).

## Проверка

```bash
claude plugin validate integrations/claude-code/plugins/ship-bar
claude plugin test integrations/claude-code/plugins/ship-bar
```
