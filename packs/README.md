# Каталог наборов

Каждый компонент имеет одну основную категорию. Профили объединяют категории по имени. Файлы pack.yaml и profiles/*.yaml используют JSON-подмножество YAML 1.2, поэтому достаточно стандартного Python. Исходники остаются рядом с манифестами соответствующих плагинов и клиентов. Версии пакетов берутся из их манифестов, у отдельных ролей и навыков используется ревизия toolkit.

[Установка и выбор профиля](../integrations/mac/README.md) · [Claude Code](../integrations/claude-code/README.md)

## [core](core/pack.yaml) — Базовые правила и контекст

- **Навыки** — `personal-agent-instructions`, `personal-skill-selection`, `personal-context-transfer`, `personal-session-handoff`, `personal-lessons`

## [engineering](engineering/pack.yaml) — Разработка и архитектура

- **Навыки** — `personal-architecture`, `personal-feature-work`, `personal-debugging`, `personal-mobile`, `personal-react-dev`, `personal-commit-work`, `personal-project-bootstrap`, `personal-pr-follow-up`, `feature-contract`
- **Роли** — `personal-architect`, `senior-architect-adr`, `codebase-speed-searcher`
- **Плагины** — `context7`, `feature-dev`, `mcp-server-dev`, `mcp-apps`
- **Для отдельного проекта** — `apple-development-principle`

## [planning](planning/pack.yaml) — Планирование и исполнение

- **Навыки** — `personal-delivery-loop`, `personal-briefing`, `personal-idea-review`
- **Роли** — `senior-dev-planner`
- **Облако** — `engineering-suite-grill-me` (подключается отдельно)

## [quality](quality/pack.yaml) — Проверка результата

- **Навыки** — `personal-code-review`, `personal-test-plan`, `personal-readiness-check`, `personal-browser-check`, `personal-visual-check`, `change-impact-review`
- **Роли** — `personal-reviewer`, `regression-reviewer`, `readiness-reviewer`, `evidence-auditor`
- **Плагины** — `code-review`, `security-guidance`

## [product](product/pack.yaml) — Продукт и аналитика

- **Навыки** — `personal-product-brief`, `personal-ideation`, `personal-metrics`, `personal-ux-research`

## [growth](growth/pack.yaml) — Маркетинг и продажи

- **Навыки** — `marketing-strategy`, `product-page`, `personal-naming`

## [design](design/pack.yaml) — Дизайн и прототипы

- **Навыки** — `personal-design-system`, `personal-visual-brief`, `personal-web-artifact`, `personal-diagrams`, `ui-prototype`
- **Роли** — `ui-prototype-designer`
- **Плагины** — `frontend-design`, `chrome-devtools`

## [research](research/pack.yaml) — Исследования

- **Навыки** — `personal-research`, `personal-evidence-map`

## [writing](writing/pack.yaml) — Документация и тексты

- **Навыки** — `personal-writing`, `personal-docs`
- **Роли** — `technical-writer`
- **Плагины** — `humanizer`

## [personal](personal/pack.yaml) — Личные инструменты

- **Навыки** — `things-project`, `surprise-me`
- **Плагины** — `consigliere`, `morning-digest`
- **По выбору** — `integrations/mac/guards.py`

## [developer-experience](developer-experience/pack.yaml) — Среда разработки

- **Плагины** — `prompt-enhancer`, `self-critique`, `ship-bar`, `ponytail`, `superpowers`

## [community](community/pack.yaml) — Внешние роли

183 роли по направлениям — academic, design, engineering, finance, game-development, marketing, paid-media, product, project-management, sales, spatial-computing, specialized, support, testing.
