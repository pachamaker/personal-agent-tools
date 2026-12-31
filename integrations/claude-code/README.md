# Инструменты Claude Code

Этот marketplace заменяет claude-kit. Исходники, типы и тесты трёх модулей перенесены из ревизии dd1a4aee0ce5bc530aa8d3451abab9b9ee7710e9. Доступ к старому репозиторию не требуется. Для ship-bar сохранена исходная [лицензия](plugins/ship-bar/LICENSE).

- [prompt-enhancer](plugins/prompt-enhancer/README.md) редактирует черновик запроса.
- self-critique проверяет последний ответ и предлагает правки.
- [ship-bar](plugins/ship-bar/README.md) показывает состояние рабочей копии и предлагает Git-действия.

## Установка

Запускай из корня репозитория. Сохрани этот checkout, поскольку Claude Code регистрирует локальную папку. Если старые версии уже подключены, отключи их в соответствующей области перед включением новых, чтобы hooks не дублировались.

```sh
claude plugin marketplace add "$PWD/integrations/claude-code"
claude plugin install prompt-enhancer@toolkit-devx
claude plugin install self-critique@toolkit-devx
claude plugin install ship-bar@toolkit-devx
claude plugin list
```

## Проверка

```sh
for plugin in integrations/claude-code/plugins/*; do
  claude plugin validate "$plugin" && claude plugin test "$plugin" || exit 1
done
```

Проверено через Claude Code 2.1.358. Модули используют интерфейс claude-code. Тесты имитируют события и действия интерфейса, реальные публикации и слияния не выполняются.
