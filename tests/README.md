# Автоматические тесты

[Главная](../README.md) · [Сборка](../scripts/README.md) · [Поведенческие проверки](../evals/README.md)

Из корня репозитория с Git и Python 3.11 запустите весь набор так же, как [CI](../.github/workflows/check.yml).

```sh
python3 -m unittest discover -s tests -v
python3 -m unittest discover -s integrations/mac/morning-digest -v
```

Для быстрой проверки одного файла используйте его имя в качестве фильтра.

```sh
python3 -m unittest discover -s tests -p 'test_hook_evidence.py' -v
```

Убедитесь, что выполнено больше нуля тестов и итог — `OK`. При нуле тестов проверьте текущий каталог и шаблон. При пропусках изучите причины `skipped`. Перед выпуском повторите полный прогон.

## Как выбрать тест

| Изменение | Какие файлы открыть |
|---|---|
| Состав профилей, Things, модули Claude и сохранение активной сборки при ошибке | [test_mac_profile.py](test_mac_profile.py) |
| Дайджест и обработка источников | [test_edition.py](../integrations/mac/morning-digest/test_edition.py), [test_telegram_source.py](../integrations/mac/morning-digest/test_telegram_source.py) |
| Структура пакета, ссылки, приватные данные и воспроизводимость ZIP | [test_publication.py](test_publication.py) |
| Проверка версии и публикация релиза | [test_release.py](test_release.py) |
| Установка, повторное обновление и восстановление | [test_update_harness.py](test_update_harness.py) |
| Общие инструкции и локальные правки | [test_core.py](test_core.py) |
| Каталог активных навыков | [test_duplicates.py](test_duplicates.py) |
| Отдельная регистрация hooks | [test_manage_hooks.py](test_manage_hooks.py) |
| Обновление hooks вместе с профилем | [test_managed_hooks.py](test_managed_hooks.py) |
| События тестов, ревью и CI | [test_hook_evidence.py](test_hook_evidence.py) |
| Границы действий и проверка публикации | [test_hook_guards.py](test_hook_guards.py) |
| Согласованность запросов, критериев, имён навыков и ролей | [test_quality_evals.py](test_quality_evals.py) |

## Что проверить в клиенте

Пробная установка в изолированном каталоге с Codex CLI. При ошибке цепочка останавливается. Удалять прежний профиль не требуется.

```sh
root="$(mktemp -d)" &&
./toolkit --root "$root" install --profile minimal &&
./toolkit --root "$root" backup &&
./toolkit --root "$root" install --pack growth &&
./toolkit --root "$root" doctor &&
./toolkit --root "$root" rollback --backup &&
./toolkit --root "$root" doctor
```

Ожидается 5 активных навыков toolkit в Minimal, 8 после добавления Growth и 5 после отката. Для модулей Claude Code выполните [проверки клиента](../integrations/claude-code/README.md#проверка).

После установки откройте новый чат в отдельном профиле. Сверьте [активные навыки](../integrations/codex/README.md#проверка-дублей), выполните [пробное задание](../evals/README.md) и отдельно проверьте [запуск hooks](../integrations/codex/hooks/README.md#проверка-запуска), если они подключены. Запишите ревизию, клиент, фактическое наблюдение и пропущенные сценарии.
