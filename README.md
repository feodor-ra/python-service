# python-service

Скилл для создания, развития и ревью Python-сервисов: HTTP API на FastAPI, обработчики сообщений на FastStream и отдельный провайдер transactional outbox. Скилл описывает архитектуру и критерии проверки, а не генерирует одинаковый набор файлов для всех проектов.

## Подключение

Клонируйте приватный репозиторий с учётной записью, у которой есть доступ, и подключите каталог `skills/python-service` как Agent Skill. Например, для Freehand:

```bash
git clone git@github.com:feodor-ra/python-service.git
ln -s "$PWD/python-service/skills/python-service" "$HOME/.freehand/skills/python-service"
```

Вызов: `/python-service`. Начните с [SKILL.md](skills/python-service/SKILL.md). Поддерживающие материалы хранятся рядом и нужны при установке.

Примеры в справочниках показывают отдельные решения, а не являются готовым приложением. `skills/python-service/assets/` содержит базовую конфигурацию инструментов. Сборку соседних тестов `<module>.test.py` обеспечивает отдельная тестовая зависимость [`pytest-dotted`](https://pypi.org/project/pytest-dotted/).

## Эталонный сервис

Каталог `skills/python-service/reference/` — полный эталонный сервис `orders` (FastAPI + FastStream + Alembic), живущий внутри скилла: агенты сверяют с ним правила, люди — запускают его локально из этого каталога. 100% покрытия строк и ветвей production-кода, зелёные Ruff/`ty`/Import Linter, проверенные wheel и Docker-образ; ограничения описаны в его `AGENTS.md` (Core NATS, нет outbox-раннера).

Сервис, создаваемый по скиллу, берёт CI и хуки из шаблонов `skills/python-service/assets/` — они рассчитаны на сервис в корне репозитория. В этом репозитории эталон вложен, поэтому его рабочие проверки лежат в корне: [CI](.github/workflows/reference.yaml) и [хуки](.pre-commit-config.yaml) (`uv run --project skills/python-service/reference --locked pre-commit run --all-files`); оба переходят в каталог эталона перед запуском инструментов.
