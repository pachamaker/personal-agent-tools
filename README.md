# Personal Agent Tools

Переносимый набор инструкций для Codex. Изменения вносите в исходники, а установленные копии обновляйте из проверенной ревизии.

| Пакет | Версия | Назначение |
|---|---|---|
| [Consigliere](plugins/consigliere/README.md) | 3.10.0 | Диалог, пять дополнительных сценариев и Council по запросу |
| [Personal Agent Kit](plugins/personal-agent-kit/README.md) | 0.5.0 | 32 навыка для разработки, продукта, исследований, текстов и дизайна |

Пакеты независимы. Отображаемое имя — Consigliere (Консильери), техническое имя пакета и навыка — `consigliere`. Репозиторий не содержит MCP, ключей, автоматической памяти, пользовательских историй или конфигурации аккаунта. Версии пакетов меняются отдельно.

## Быстрый выбор

- Проверить гипотезу до разработки — `$personal-idea-review`. Подготовить постановку — `$personal-product-brief`.
- Выбрать архитектуру — `$personal-architecture`. Показать поток данных — `$personal-diagrams`.
- Найти причину сбоя — `$personal-debugging`. Сверить готовность с критериями — `$personal-readiness-check`.
- Для нового проекта используйте [переносимые правила](integrations/codex/core/README.md). [Пробные задания](evals/README.md) помогают проверить выбор навыка после установки.

## Исходники и установленные копии

Версии в таблице относятся к исходникам. Команды для v0.5.0 ниже устанавливают Kit 0.5.0 и Consigliere 3.10.0. Для проверки текущих исходников в отдельном профиле из корня этой копии выполните `codex plugin marketplace add .`, затем `codex plugin add personal-agent-kit@personal-agent-tools`. [Роли и выбор сценария](integrations/codex/README.md) поставляются отдельно.

## Автоматические обновления

Для отдельного профиля Codex доступен [обновлятор стабильных релизов](integrations/codex/updates.md) с резервным копированием, откатом и проверкой дублей. Выберите его до ручной установки тех же компонентов.

## Установка в Codex на другом компьютере

Нужен Codex с командами `codex plugin`. Команды сверены с установленным CLI; поддержка зависит от версии клиента.

Для [проверки дублей](integrations/codex/README.md#проверка-дублей) используйте [check_duplicates.py](scripts/check_duplicates.py) из исходников v0.5.0. При установке через marketplace скачайте скрипт отдельно через **Download raw file** на GitHub. Выполните проверку до и после установки или обновления.

1. Зарегистрируйте [репозиторий](https://github.com/pachamaker/personal-agent-tools), закрепив релиз, и установите нужные пакеты:

```sh
codex plugin marketplace add pachamaker/personal-agent-tools --ref v0.5.0
codex plugin add consigliere@personal-agent-tools
codex plugin add personal-agent-kit@personal-agent-tools
codex plugin list
```

Либо [скачайте исходники v0.5.0](https://github.com/pachamaker/personal-agent-tools/archive/refs/tags/v0.5.0.zip), распакуйте, откройте терминал в корне папки и выполните `codex plugin marketplace add .`, затем те же команды установки пакетов. Для получения текущей ветки разработки вместо `--ref v0.5.0` укажите `--ref main`.

2. Откройте новый чат. Выберите Консильери в списке плагинов или явно запросите `$consigliere`. Для Kit используйте, например, `$personal-debugging` или `$personal-code-review`. Проверьте, что клиент обнаружил именно установленный навык. Не оставляйте одновременно несколько установок одного пакета из разных источников.
3. Только для `ui-prototype` установите отдельную роль по [инструкции](integrations/codex/README.md). Другие навыки Kit от неё не зависят.

Установка из GitHub не переносит вход в аккаунт, права и возможности запуска агентов. Обновление исходников не следует считать обновлением кэша установленного плагина: используйте доступный в вашей версии клиента механизм обновления/переустановки и проверяйте версию в новом чате.

## Готовые ZIP: релиз v0.5.0

- [Consigliere 3.10.0](https://github.com/pachamaker/personal-agent-tools/releases/download/v0.5.0/consigliere-3.10.0.zip)
- [Personal Agent Kit 0.5.0](https://github.com/pachamaker/personal-agent-tools/releases/download/v0.5.0/personal-agent-kit-0.5.0.zip)
- [SHA256SUMS](https://github.com/pachamaker/personal-agent-tools/releases/download/v0.5.0/SHA256SUMS)
- [Описание релиза](https://github.com/pachamaker/personal-agent-tools/releases/tag/v0.5.0)

Версия релиза набора и версии отдельных пакетов независимы.

## Переход с personal-council

В версии 3.0.1 технический идентификатор пакета и навыка изменён на `consigliere`. Обновите источник marketplace до релиза v0.5.0, установите `consigliere@personal-agent-tools`, проверьте новую версию, затем удалите прежний `personal-council@personal-agent-tools` поддерживаемой командой клиента. Не держите обе установки активными. В новом чате используйте `$consigliere`. Это переименование не переносит историю разговоров. Обновление приватного плагина аккаунта выполняется отдельно и не заменяется установкой marketplace.

## ChatGPT и iPhone

Локальный marketplace Codex не является установкой в ChatGPT или iPhone. Для клиента с поддержкой импорта плагинов соберите отдельные ZIP и используйте его поддерживаемый способ установки/обновления. GitHub не гарантирует доступность вызова через `@` или субагентов на телефоне. Сквозная установка на iPhone здесь не проверена.

Консильери ведёт обычный диалог без субагентов. Настоящий Council требует нативных отдельных контекстов и отдельного арбитра; если их нет, он сообщает ограничение и не подменяет исполнение ролевой симуляцией.

## Проверка и сборка

Python 3.9+, только стандартная библиотека:

```sh
python3 scripts/check.py
python3 -m unittest discover -s tests -v
python3 scripts/build.py
```

В `dist/` появятся два самостоятельных ZIP и `SHA256SUMS`. Marketplace и роли поставляются только в исходниках.

Проверяются состав файлов, JSON, frontmatter навыков, локальные ссылки, версии, лицензии, пути marketplace, отсутствие известных форм секретов и личных путей, целостность архивов. Это статические проверки, а не доказательство поведения модели или отсутствия любых персональных данных.

## Перед публикацией в GitHub

- Выполнить три команды проверки/сборки выше.
- Просмотреть `git diff --cached` и убедиться, что нет истории чатов, приватных адресов, ключей и машинных конфигураций.
- Добавлять только исходники этой папки; `dist/`, профили устройств, кэш и история чатов не входят в Git.
- Для релиза приложить оба ZIP и `SHA256SUMS` из `dist/`.
- Проверить установку на чистом устройстве по инструкции выше; текущие границы проверки указаны в [VALIDATION.md](VALIDATION.md). Состояние автоматических проверок — в [GitHub Actions](https://github.com/pachamaker/personal-agent-tools/actions).

## Лицензии

Собственные инструкции и код — [MIT](LICENSE). Дизайн-референсы Bergside сохраняют свою [MIT-лицензию](plugins/personal-agent-kit/skills/ui-prototype/references/LICENSE); происхождение указано в [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
