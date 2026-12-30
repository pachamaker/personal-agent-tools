# Personal Agent Kit · 0.8.0

[Главная](../../README.md) · [Плагины](../README.md) · [История версий](CHANGELOG.md)

35 навыков для отдельных задач. Установите [пакет](../README.md#установка-через-marketplace), затем в новом чате укажите имя навыка с префиксом `$` или выберите его в клиенте. Если сомневаетесь, начните с `$personal-skill-selection`.

## Примеры работы

- **До разработки** попросите `$personal-idea-review` найти слабое допущение, затем передайте выводы в `$personal-product-brief`. Сохраните открытые вопросы в постановке.
- **При ревью** передайте `$personal-code-review` базу и проверяемую ревизию. Для разбора ответов на замечания используйте `$personal-pr-follow-up` с новой ревизией.
- **При смене чата** попросите `$personal-session-handoff` сохранить проверенную версию и оставшиеся шаги. В новом чате передайте сводку в `$personal-delivery-loop`.

Навыки не дают разрешения на публикацию, внешние действия или расширение доступа.

## Управление задачей

| Навык | Когда применять |
|---|---|
| [personal-skill-selection](skills/personal-skill-selection/SKILL.md) | Выбор навыка |
| [personal-delivery-loop](skills/personal-delivery-loop/SKILL.md) | Выполнение и возобновление многоэтапной задачи |
| [personal-session-handoff](skills/personal-session-handoff/SKILL.md) | Сохранение точки продолжения |
| [personal-context-transfer](skills/personal-context-transfer/SKILL.md) | Перенос контекста |
| [personal-agent-instructions](skills/personal-agent-instructions/SKILL.md) | AGENTS.md и CLAUDE.md |
| [personal-lessons](skills/personal-lessons/SKILL.md) | Уроки из изменений |

## Разработка

| Навык | Когда применять |
|---|---|
| [personal-project-bootstrap](skills/personal-project-bootstrap/SKILL.md) | Подготовка проекта |
| [personal-architecture](skills/personal-architecture/SKILL.md) | Архитектурное решение и ADR |
| [personal-diagrams](skills/personal-diagrams/SKILL.md) | Архитектурные схемы |
| [personal-feature-work](skills/personal-feature-work/SKILL.md) | Реализация функции |
| [personal-react-dev](skills/personal-react-dev/SKILL.md) | React с TypeScript |
| [personal-mobile](skills/personal-mobile/SKILL.md) | Мобильный сценарий |
| [personal-naming](skills/personal-naming/SKILL.md) | Имена в коде |
| [personal-commit-work](skills/personal-commit-work/SKILL.md) | Подготовка разрешённого коммита |

## Диагностика и проверка

| Навык | Когда применять |
|---|---|
| [personal-debugging](skills/personal-debugging/SKILL.md) | Воспроизведение и поиск причины |
| [personal-code-review](skills/personal-code-review/SKILL.md) | Ревью конкретных изменений |
| [personal-pr-follow-up](skills/personal-pr-follow-up/SKILL.md) | Разобрать замечания к PR и риск регрессии |
| [personal-test-plan](skills/personal-test-plan/SKILL.md) | План проверок |
| [personal-readiness-check](skills/personal-readiness-check/SKILL.md) | Проверка готовности по доказательствам |
| [personal-browser-check](skills/personal-browser-check/SKILL.md) | Проверка веб-сценария |
| [personal-visual-check](skills/personal-visual-check/SKILL.md) | Визуальная приёмка |

## Продукт и исследования

| Навык | Когда применять |
|---|---|
| [personal-ideation](skills/personal-ideation/SKILL.md) | Поиск вариантов |
| [personal-idea-review](skills/personal-idea-review/SKILL.md) | Проверка идеи |
| [personal-product-brief](skills/personal-product-brief/SKILL.md) | Продуктовая постановка |
| [personal-ux-research](skills/personal-ux-research/SKILL.md) | Пользовательские исследования |
| [personal-research](skills/personal-research/SKILL.md) | Проверка источников |
| [personal-metrics](skills/personal-metrics/SKILL.md) | Метрики и отчёты |
| [personal-evidence-map](skills/personal-evidence-map/SKILL.md) | Сверить состав сводки и основания выводов |

## Дизайн и прототипы

| Навык | Когда применять |
|---|---|
| [personal-design-system](skills/personal-design-system/SKILL.md) | Эволюция дизайн-системы |
| [personal-visual-brief](skills/personal-visual-brief/SKILL.md) | Композиция и тема |
| [ui-prototype](skills/ui-prototype/SKILL.md) | Кликабельный прототип с отдельным дизайнером |
| [personal-web-artifact](skills/personal-web-artifact/SKILL.md) | Автономный веб-артефакт |

## Документы и коммуникация

| Навык | Когда применять |
|---|---|
| [personal-briefing](skills/personal-briefing/SKILL.md) | Краткая сводка |
| [personal-docs](skills/personal-docs/SKILL.md) | Совместная документация |
| [personal-writing](skills/personal-writing/SKILL.md) | Редактура и рабочая переписка |

## Что нужно для ui-prototype

До запуска [установите роль ui-prototype-designer](../../integrations/codex/README.md#установка-одной-роли). Если роль недоступна, навык сообщает об этом. Другие навыки Kit от неё не зависят.

Варианты оформления описаны в [Clean](skills/ui-prototype/references/clean/DESIGN.md), [Claude](skills/ui-prototype/references/claude/DESIGN.md) и [shadcn](skills/ui-prototype/references/shadcn/DESIGN.md). Проверьте прототип по [сценариям приёмки](../../evals/ui-prototype.md).
