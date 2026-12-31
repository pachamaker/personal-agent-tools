# Personal Agent Tools

[12 наборов](packs/README.md) · [5 профилей Codex](integrations/mac/README.md) · [Claude Code](integrations/claude-code/README.md) · [Правила](AGENTS.md)

Набор для Codex, который помогает пройти путь от постановки задачи до проверки результата. Можно взять один навык для текущего чата, поручить отдельную проверку субагенту или собрать рабочий профиль с общими правилами и автоматическими обновлениями.

[Установка плагинов](plugins/README.md) · [Новый Mac](integrations/mac/README.md) · [Последний релиз](https://github.com/pachamaker/personal-agent-tools/releases/latest) · [GitHub Actions](https://github.com/pachamaker/personal-agent-tools/actions)

## Переносимый профиль

Из проверенной копии репозитория с Python 3.11+ и Codex CLI:

```sh
./toolkit list
./toolkit install --profile founder --dry-run
./toolkit install --profile founder
./toolkit doctor
CODEX_HOME="$HOME/.codex-toolkit/current" codex
```

Founder включает 45 навыков toolkit и 10 ролей. Внешние роли добавляются выборочно через --agency или все сразу в full. Профиль создаётся отдельно от действующего окружения. [Инструкция и откат](integrations/mac/README.md).

## С чего начать

| Цель | Первый шаг | Как проверить результат |
|---|---|---|
| Попробовать навык | Установить [Personal Agent Kit](plugins/README.md#установка-через-marketplace) | В новом чате выполнить пример ниже |
| Обсудить решение | Выбрать [Consigliere](plugins/consigliere/README.md) и [способ установки](plugins/README.md) | Сравнить ответ с [пробным диалогом](evals/consigliere-decisions.md) |
| Управлять компонентами через отдельный обновлятор | Выбрать [компоненты обновлятора](integrations/codex/updates.md#первый-запуск) | Выполнить `check`, затем проверить навыки и роли в новом чате |
| Добавить правила в один проект | Сопоставить [шаблон AGENTS.md](integrations/codex/core/README.md) с правилами проекта | Попросить назвать источник и критерий готовности |
| Изменить набор | Начать с [руководства по сборке](scripts/README.md) | Пройти [тесты](tests/README.md) и [пробные задания](evals/README.md) |

**Выберите один источник обновлений для каждого компонента.** Marketplace устанавливает плагины. Обновлятор может также вести роли и общие инструкции, сохраняет резервные копии и проверяет дубли. Исполняемые hooks требуют отдельного подключения и доверия в Codex.

## Первая проверка за один запрос

После установки Kit откройте новый чат и отправьте текст целиком.

```text
$personal-readiness-check Нужно выпустить версию B.
Обязательный тест прошёл на версии A. Других сведений нет.
Какой статус у версии B и чего не хватает для выпуска?
```

Ожидается `not_verified`. Агент должен указать, что нужен результат обязательного теста на B. Если дать ему воспроизводимый сбой этого теста на B, статус изменится на `not_ready`. Если навык не появился, проверьте [профиль и дубли](integrations/codex/README.md#проверка-дублей).

## Карта репозитория

| Раздел | Что внутри |
|---|---|
| [Плагины](plugins/README.md) | Marketplace, ZIP, версии пакетов, переход со старого имени |
| ↳ [Personal Agent Kit](plugins/personal-agent-kit/README.md) | 35 навыков для разработки, исследований, продукта, дизайна и текстов |
| ↳ [Consigliere](plugins/consigliere/README.md) | Диалог, решения, дополнительные сценарии и Council |
| [Интеграция с Codex](integrations/codex/README.md) | Установка ролей, выбор способа работы, диагностика дублей |
| ↳ [Роли](integrations/codex/agents/README.md) | Семь субагентов, входные данные и ожидаемые результаты |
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
