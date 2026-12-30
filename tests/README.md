# Автоматические тесты

[Главная](../README.md) · [Сборка](../scripts/README.md) · [Поведенческие проверки](../evals/README.md)

Из корня репозитория с Git и Python 3.11 запустите весь набор так же, как [CI](../.github/workflows/check.yml).

```sh
python3 -m unittest discover -s tests -v
```

Для быстрой проверки одного файла используйте его имя в качестве фильтра.

```sh
python3 -m unittest discover -s tests -p 'test_hook_evidence.py' -v
```

Убедитесь, что выполнено больше нуля тестов и итог — `OK`. При нуле тестов проверьте текущий каталог и шаблон. При пропусках изучите причины `skipped`. Перед выпуском повторите полный прогон.

## Как выбрать тест

| Изменение | Какие файлы открыть |
|---|---|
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

После установки откройте новый чат в отдельном профиле. Сверьте [активные навыки](../integrations/codex/README.md#проверка-дублей), выполните [пробное задание](../evals/README.md) и отдельно проверьте [запуск hooks](../integrations/codex/hooks/README.md#проверка-запуска), если они подключены. Запишите ревизию, клиент, фактическое наблюдение и пропущенные сценарии.
