# Personal Agent Kit · 0.2.3

12 самостоятельных навыков; установка через [корневой README](../../README.md).

| Навык | Когда применять |
|---|---|
| personal-agent-instructions | AGENTS.md и CLAUDE.md |
| personal-architecture | Архитектурное решение и ADR |
| personal-code-review | Ревью конкретных изменений |
| personal-commit-work | Подготовка разрешённого коммита |
| personal-debugging | Воспроизведение и поиск причины |
| personal-feature-work | Реализация функции |
| personal-project-bootstrap | Подготовка проекта |
| personal-react-dev | React с TypeScript |
| personal-readiness-check | Проверка готовности по доказательствам |
| personal-session-handoff | Сохранение точки продолжения |
| personal-test-plan | План проверок |
| ui-prototype | Кликабельный прототип с отдельным дизайнером |

Вызывайте навык явно, например `$personal-code-review`, либо через доступный селектор клиента. Навыки не дают разрешения на публикацию, внешние действия или расширение доступа.

`ui-prototype` требует роль `ui-prototype-designer`: [отдельная установка](../../integrations/codex/README.md). При отсутствии роли навык должен сообщить ограничение. Остальные навыки и пакет Консильери эту роль не требуют.
