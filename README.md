# Personal Agent Tools

Репозиторий собирает переносимые профили Codex и расширения Claude Code. Выберите готовый профиль или добавьте отдельные наборы к базовому. Исходники и правила установки хранятся вместе.

[Каталог 12 наборов](packs/README.md) · [Инструкция для нового Mac](integrations/mac/README.md) · [Claude Code](integrations/claude-code/README.md) · [Добавление компонентов](AGENTS.md)

## Переносимый профиль

Для разработки и запуска собственных продуктов начните с `founder`. Понадобятся Git, Python 3.11+ и Codex CLI. Внешние зависимости скачиваются из GitHub. Для Morning Digest нужны также uv и Python 3.12+.

```sh
git clone https://github.com/pachamaker/personal-agent-tools.git
cd personal-agent-tools
./toolkit list
./toolkit install --profile founder --dry-run
```

Просмотрите состав и источники. Для первой установки выполните следующий блок из корня репозитория.

```sh
./toolkit install --profile founder
./toolkit doctor
CODEX_HOME="$HOME/.codex-toolkit/current" codex
```

Проверка Founder должна показать 48 навыков toolkit, 10 ролей и 17 плагинов. Команда запуска использует отдельный профиль только для этой сессии. Для уже установленного профиля откройте [обновление и откат](integrations/mac/README.md#обновление-и-восстановление).

| Профиль | Для каких задач |
|---|---|
| [minimal](profiles/minimal.yaml) | Базовые правила и передача контекста |
| [developer](profiles/developer.yaml) | Разработка, планирование, проверки, дизайн и документация |
| [personal](profiles/personal.yaml) | Личные проекты в Things, Consigliere, дайджест и исследования |
| [founder](profiles/founder.yaml) | Все собственные направления, включая продукт и маркетинг |
| [full](profiles/full.yaml) | Founder и все 183 роли Agency Agents |

[Сравнение профилей](integrations/mac/README.md#выбор-профиля) · [Последний релиз](https://github.com/pachamaker/personal-agent-tools/releases/latest) · [GitHub Actions](https://github.com/pachamaker/personal-agent-tools/actions)

## С чего начать

| Цель | Первый шаг | Как проверить результат |
|---|---|---|
| Попробовать навык | Установить [Personal Agent Kit](plugins/README.md#установка-через-marketplace) | В новом чате выполнить пример ниже |
| Обсудить решение | Выбрать [Consigliere](plugins/consigliere/README.md) и [способ установки](plugins/README.md) | Сравнить ответ с [пробным диалогом](evals/consigliere-decisions.md) |
| Управлять компонентами через отдельный обновлятор | Выбрать [компоненты обновлятора](integrations/codex/updates.md#первый-запуск) | Выполнить `check`, затем проверить навыки и роли в новом чате |
| Добавить правила в один проект | Сопоставить [шаблон AGENTS.md](integrations/codex/core/README.md) с правилами проекта | Попросить назвать источник и критерий готовности |
| Изменить набор | Начать с [руководства по сборке](scripts/README.md) | Пройти [тесты](tests/README.md) и [пробные задания](evals/README.md) |

**Выберите один способ установки для каждого компонента.** Команда `./toolkit update` собирает профиль из текущей копии репозитория. Marketplace и ZIP подходят для установки двух самостоятельных пакетов. Скрипт `update_harness.py` ведёт отдельный профиль из стабильных релизов. Не направляйте оба установщика в один каталог.

## Первая проверка за один запрос

Если установлен полный Kit или профиль с набором `quality`, откройте новый чат и отправьте текст целиком.

```text
$personal-readiness-check Нужно выпустить версию B.
Обязательный тест прошёл на версии A. Других сведений нет.
Какой статус у версии B и чего не хватает для выпуска?
```

Ожидается `not_verified`. Агент должен указать, что нужен результат обязательного теста на B. Если дать ему воспроизводимый сбой этого теста на B, статус изменится на `not_ready`. Если навык не появился, проверьте [профиль и дубли](integrations/codex/README.md#проверка-дублей).

## Карта репозитория

| Раздел | Что внутри |
|---|---|
| [Профили](profiles) и [наборы](packs/README.md) | Состав пяти профилей и распределение компонентов |
| [Перенос на Mac](integrations/mac/README.md) | Установка, диагностика, обновление и откат |
| [Расширения Claude Code](integrations/claude-code/README.md) | Prompt Enhancer, Self-Critique и Ship Bar |
| [Плагины](plugins/README.md) | Marketplace, ZIP, версии пакетов, переход со старого имени |
| ↳ [Personal Agent Kit](plugins/personal-agent-kit/README.md) | 35 навыков для разработки, исследований, продукта, дизайна и текстов |
| ↳ [Consigliere](plugins/consigliere/README.md) | Диалог, решения, дополнительные сценарии и Council |
| [Интеграция с Codex](integrations/codex/README.md) | Установка ролей, выбор способа работы, диагностика дублей |
| ↳ [Роли](integrations/codex/agents/README.md) | Семь базовых ролей и [три дополнительные](integrations/mac/roles) для переносимого профиля |
| ↳ [Общие правила](integrations/codex/core/README.md) | Шаблон проекта и инструкции по типам задач |
| ↳ [Hooks](integrations/codex/hooks/README.md) | События Codex, предупреждения, проверка доверия |
| ↳ [Обновления](integrations/codex/updates.md) | Установка, расписание, резервные копии, конфликты и откат |
| [Пробные задания](evals/README.md) | Как оценить выбор навыка и качество ответа модели |
| [Скрипты](scripts/README.md) | Проверки исходников, сборка ZIP и обслуживание профиля |
| [Тесты](tests/README.md) | Как запустить весь набор или выбрать тест по изменению |
| [GitHub Actions](.github/workflows/README.md) | CI, пробный запуск, публикация и проверка релиза |

## Как сочетать компоненты

Например, при исправлении ошибки [personal-debugging](plugins/personal-agent-kit/skills/personal-debugging/SKILL.md) помогает воспроизвести сбой. После правки [personal-test-plan](plugins/personal-agent-kit/skills/personal-test-plan/SKILL.md) помогает выбрать регрессионные проверки. Их нужно выполнить и сохранить результат для конкретной ревизии.

Для независимой оценки передайте критерии, ревизию и результаты роли [readiness-reviewer](integrations/codex/agents/readiness-reviewer.toml). Если включены [hooks](integrations/codex/hooks/README.md), можно дополнительно запросить предупреждение об отсутствии теста на итоговой версии. Разрешения на запись и публикацию задаются отдельно.

## Версии и лицензии

Версии пакетов независимы. В [v0.8.0](https://github.com/pachamaker/personal-agent-tools/releases/tag/v0.8.0) входят Kit 0.8.0 и Consigliere 3.10.0. Для воспроизведения установки открывайте документацию из того же тега. [История проверок](VALIDATION.md) относится к указанным в ней версиям.

Собственные инструкции и код — [MIT](LICENSE). Дизайн-референсы Bergside сохраняют свою [MIT-лицензию](plugins/personal-agent-kit/skills/ui-prototype/references/LICENSE). Происхождение указано в [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Проверка установленного Codex

`./toolkit audit` сравнивает основной профиль Desktop с Founder. Для проверки локальных переопределений добавь `--project /path/to/repo` для каждого проекта. [Границы проверки и облачные зависимости](integrations/mac/README.md#аудит-codex).
