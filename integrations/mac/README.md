# Восстановление Codex на новом Mac

Нужны Git, Python 3.11+, Codex CLI с командами plugin и app-server. Для запуска Morning Digest нужны uv и Python 3.12+. Проверено с Codex CLI 0.180.0. Сохрани этот checkout в постоянном каталоге. Установщик регистрирует локальные пути. Запускай команды из корня проверенной ревизии.

## Новый профиль

Выбери один вариант и укажи ещё не существующий каталог. Для основного профиля нового Mac можно выбрать "$HOME/.codex", если Codex ещё не создавал его. Скрипт отказывается менять существующие каталоги.

Базовый вариант устанавливает три плагина, три отдельных навыка и десять ролей.

```sh
python3 scripts/restore_mac.py "$HOME/.codex-toolkit"
```

Полный вариант включает ещё 14 плагинов и 183 роли. Нужен доступ Git по HTTPS к закрытому marketplace. Укажи owner/repository без токена. При наличии локальных Git-зеркал можно передать --mirrors с каталогами agency-agents, claude-kit, claude-plugins-official, humanizer, ponytail. Вложенные зависимости могут требовать сети. Перед установкой проверь доверие к подключаемым пакетам, особенно к исполняемым hooks.

```sh
export TOOLKIT_PRIVATE_REPO='owner/repository'
python3 scripts/restore_mac.py "$HOME/.codex-toolkit" --full
```

Проверка и запуск из терминала (для базы убери --full):

```sh
python3 scripts/restore_mac.py "$HOME/.codex-toolkit" --full --verify
export CODEX_HOME="$HOME/.codex-toolkit"
codex
```

Переменная относится к этому терминалу. Для отката верни прежнее значение CODEX_HOME или открой новый терминал. Вход в аккаунт выполняется отдельно. При ошибке сохрани вывод, устрани причину, повтори с другим пустым путём. Для постоянной работы сохрани исходный checkout и каталог toolkit-sources. Для обновления собери соседний профиль из нового checkout, проверь и переключись. Не накладывай update_harness на те же компоненты.

## Что входит

- Основной marketplace содержит [Kit и Consigliere](../../plugins/README.md), включая Wishlist. Проверка сверяет файлы и 41 активное имя.
- Morning Digest — отдельный локальный marketplace с одним навыком и сервером stdio. Исходники и uv.lock находятся в morning-digest. База выпусков и почтовые сессии не входят. Перед первым живым выпуском проверь demo/sources.json и доступ к источникам. Для Telegram используется внешний DataToll. Демонстрационные данные не подтверждают работу живых источников.
- skills содержит marketing-strategy для кампаний, product-page для текста страниц и init-project для личного Project Kit. Для последнего отдельно нужны доступ к Obsidian и Things и актуальный регламент. Инициализацию репозитория выполняет personal-project-bootstrap. Старая общая копия init-project при наличии отключается только в создаваемом профиле.
- Семь ролей [основного набора](../codex/agents/README.md) и три дополнительные роли в roles. personal-architect даёт консультацию только для чтения, senior-architect-adr готовит ADR. personal-reviewer проверяет diff, regression-reviewer ищет регрессии. codebase-speed-searcher заново описан как поиск только для чтения.
- [Файл ревизий](external.json) фиксирует четыре marketplace. Адаптация имён Chrome и источника Ponytail выполняется в новом checkout профиля. У Chrome имя Codex — chrome-devtools, прежнее имя Claude — chrome-devtools-mcp.
- [Agency Agents](agency/roles.json) восстанавливается из Git по фиксированной ревизии. Для каждого текста проверяется SHA-256 после адаптации названия клиента. [Лицензия MIT](agency/LICENSE) распространяется также на производные роли personal-architect и personal-reviewer.
- [Правило переноса](policy.md) устанавливается в AGENTS.md нового профиля. Старые настройки, авторизации, базы, история и расписания автоматически не копируются. Встроенные инструменты и облачные подключения зависят от клиента и аккаунта.
- guards.py — переносимые аналоги двух старых проверок. По умолчанию выключены. Перед отдельным подключением через PreToolUse сверь имена инструментов и пути. Ограничение пути не проверяет существование файла, не защищает другие интерфейсы записи и не заменяет проверку версии.
- [Claude Code](claude.json) — отдельная опись версий и областей установки. Для восстановления используй marketplace из external.json и [Apple Development Principle](https://github.com/pachamaker/apple-development-principle) только на уровне соответствующего Apple-проекта. Скрипт не настраивает Claude Code.

## Проверка после изменений

Запусти python3 scripts/check.py, python3 -m unittest discover -s tests, python3 -m unittest discover -s integrations/mac/morning-digest и python3 scripts/build.py. После сборки проверь новый профиль. CI проверяет локальные тесты без авторизации в закрытом marketplace. Проверка каталога не запускает сторонние сервисы или Council.
