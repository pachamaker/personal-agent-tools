# Плагины

[Главная](../README.md) · [Интеграция с Codex](../integrations/codex/README.md) · [Пробные задания](../evals/README.md)

Для восстановления всего окружения используйте [профили Codex](../integrations/mac/README.md). В Founder к 41 навыку двух пакетов добавляются три [отдельных навыка](../integrations/mac/skills) и один навык [Morning Digest](../integrations/mac/morning-digest/skills/assemble-morning-digest/SKILL.md). [Расширения Claude Code](../integrations/claude-code/README.md) устанавливаются отдельно в этом клиенте.

| Пакет | С чего начать | Пример запроса |
|---|---|---|
| [Personal Agent Kit](personal-agent-kit/README.md) | Выбрать один из 35 навыков по задаче | `$personal-debugging Почему повторный запрос создаёт вторую запись? Сначала только диагностика.` |
| [Consigliere](consigliere/README.md) | Начать разговор или выбрать один из пяти дополнительных сценариев | `$consigliere Что изменится в моём решении, если срок сократится вдвое?` |

Оба пакета можно установить независимо. Полные плагины вместе дают 41 навык. [Обновлятор](../integrations/codex/updates.md#первый-запуск) с компонентами `kit` и `advisor` устанавливает 40, поскольку в `advisor` не входит Wishlist. Роли, общие инструкции и hooks подключаются отдельно.

## Установка через marketplace

Нужны Codex CLI с командами `codex plugin` и доступ к GitHub. Если профиль уже обслуживается обновлятором, проверьте его состав до установки. Для каждого компонента оставьте один источник. До и после установки выполните [проверку дублей](../integrations/codex/README.md#проверка-дублей) в том же проекте.

Зарегистрируйте источник один раз. В примере зафиксирован [релиз v0.8.0](https://github.com/pachamaker/personal-agent-tools/releases/tag/v0.8.0).

```sh
codex plugin marketplace add pachamaker/personal-agent-tools --ref v0.8.0
```

Для локальной установки скачайте [исходники этого тега](https://github.com/pachamaker/personal-agent-tools/archive/refs/tags/v0.8.0.zip), распакуйте их и из корня выполните `codex plugin marketplace add .` вместо команды выше. Этот же способ подходит для проверки рабочей копии в отдельном профиле. Для отслеживания ветки разработки при регистрации удалённого источника можно указать `--ref main`.

Выполните только строки `add` для нужных пакетов и проверьте список.

```sh
codex plugin add personal-agent-kit@personal-agent-tools
codex plugin add consigliere@personal-agent-tools
codex plugin list --marketplace personal-agent-tools
```

Откройте новый чат и проверьте выбор навыка на примере из таблицы. Для `ui-prototype` предварительно [установите роль дизайнера](../integrations/codex/README.md#установка-одной-роли). Если доступна старая версия, сверьте профиль и источник, обновите или переустановите пакет средствами клиента. Изменения в Git не обновляют кэш установленной копии. Вход в аккаунт и разрешения остаются локальными.

## Архивы

Для клиента с импортом ZIP скачайте в пустой каталог все три файла одной версии. Для v0.8.0 это [Kit 0.8.0](https://github.com/pachamaker/personal-agent-tools/releases/download/v0.8.0/personal-agent-kit-0.8.0.zip), [Consigliere 3.10.0](https://github.com/pachamaker/personal-agent-tools/releases/download/v0.8.0/consigliere-3.10.0.zip) и [SHA256SUMS](https://github.com/pachamaker/personal-agent-tools/releases/download/v0.8.0/SHA256SUMS).

В этом каталоге выполните `shasum -a 256 -c SHA256SUMS` на macOS или `sha256sum -c SHA256SUMS` на Linux. Ожидаются две строки с `OK`. При расхождении остановите установку и заново сверьте источник и версию. Импортируйте только нужный ZIP.

## Как устроен пакет

[Marketplace](../.agents/plugins/marketplace.json) связывает имя пакета с его каталогом. В каждом каталоге есть основной манифест, совместимый манифест Codex и по одному `SKILL.md` на навык. Имя каталога навыка совпадает с полем `name`. Файлы `references/` содержат дополнительные материалы.

| Пакет | Манифесты | История и условия |
|---|---|---|
| Kit | [plugin.json](personal-agent-kit/plugin.json) · [Codex](personal-agent-kit/.codex-plugin/plugin.json) | [Изменения](personal-agent-kit/CHANGELOG.md) · [MIT](personal-agent-kit/LICENSE) |
| Consigliere | [plugin.json](consigliere/plugin.json) · [Codex](consigliere/.codex-plugin/plugin.json) · [Интерфейс навыка](consigliere/skills/consigliere/agents/openai.yaml) | [Изменения](consigliere/CHANGELOG.md) · [MIT](consigliere/LICENSE) |

## Переход с personal-council

В версии 3.0.1 технический идентификатор пакета и навыка изменён на `consigliere`. Обновите источник marketplace до релиза v0.8.0, установите `consigliere@personal-agent-tools`, проверьте новую версию, затем удалите прежний `personal-council@personal-agent-tools` поддерживаемой командой клиента. Не держите обе установки активными. В новом чате используйте `$consigliere`. Это переименование не переносит историю разговоров. Обновление приватного плагина аккаунта выполняется отдельно и не заменяется установкой marketplace.

## ChatGPT и iPhone

Локальный marketplace Codex не является установкой в ChatGPT или iPhone. Для клиента с поддержкой импорта плагинов соберите отдельные ZIP и используйте его поддерживаемый способ установки/обновления. GitHub не гарантирует доступность вызова через `@` или субагентов на телефоне. Сквозная установка на iPhone здесь не проверена.

Консильери ведёт обычный диалог без субагентов. Настоящий Council требует нативных отдельных контекстов и отдельного арбитра. Если их нет, он сообщает ограничение и не подменяет исполнение ролевой симуляцией.
