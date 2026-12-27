# Инструменты, тесты и поставка

## Начало работы

Скопируй [pyproject.toml](../assets/pyproject.toml), [Justfile](../assets/Justfile), [конфигурацию pre-commit](../assets/pre-commit-config.yaml) в `.pre-commit-config.yaml`, а [CI](../assets/ci.yaml) — в `.github/workflows/ci.yaml`. В шаблоне `orders` — пример имени пакета и CLI. Замени его в `[project]`, `[project.scripts]`, coverage, Import Linter, Docker и CI; укажи только используемые runtime-зависимости. Сохрани `uv.lock` после `uv lock`. CI и чистый checkout используют `uv sync --locked`; отсутствие lockfile или расхождение — ошибка. При плановом обновлении выбери последние совместимые стабильные версии, обнови lockfile и повтори все проверки. Для Python используй 3.14; в CI и Docker используй те же версии `uv` и Python, что и локально.

```bash
uv python install 3.14
uv lock
just sync
uv run --locked pre-commit install
just lint test build
```

Ruff: `ALL` и `preview`, 120 колонок, двойные кавычки. Исключения в шаблоне отделены от послаблений для тестовых файлов. Не выключай правило глобально из-за одной сигнатуры фреймворка: маленькое исключение ставь на строке и поясняй причину. `just lint` не меняет файлы. Import Linter проверяет прямые импорты согласно [матрице слоёв](architecture.md); при изменении контракта убедись, что он отвергает запрещённый импорт, а не только принимает текущее дерево. Alembic `env.py` и его ревизии — разные границы.

## Тесты рядом с кодом

- `src/orders/services/orders.py` → `src/orders/services/orders.test.py`; в тесте `from .orders import create_order`. Рядом с тестом и в каждом родительском каталоге пакета должен быть `__init__.py`.
- Скопируй [сборщик](../assets/dotted.py) в `src/orders/pytest_plugin/dotted.py` и создай `src/orders/pytest_plugin/__init__.py`. В корневом `conftest.py` объяви `pytest_plugins = ["orders.pytest_plugin.dotted"]`. Обычное правило `python_files` только выбирает файл, но не даёт ему безопасное имя импорта. Сборщик использует имя `orders.services.orders__test`: не создавай в этом пакете модуль `orders__test.py` и не переиспользуй суффикс `__test` в соседнем production-коде. Проверь сбор с `pytest --collect-only` и запуск с двумя xdist-воркерами; относительный импорт не должен подменять `orders.services.orders`.
- Общие ресурсы — pytest-фикстуры из корневого `conftest.py`, получаемые по имени параметра; не импортируй `conftest`. Типизация тестов мягче: аннотации необязательны, `ty` пропускает `**/*.test.py`; production остаётся под проверкой. Оставляй полезные типы у сложных фикстур и заглушек.
- Не подключай внешние сервисы: БД — SQLite in-memory с `Base.metadata.create_all`, async-движком и `StaticPool`, если соединение нужно разделять между сессиями. Фикстура закрывает движок. Для внешних HTTP/gRPC-клиентов подставь транспорт или stub, для Redis — Fake Redis, для FastStream — `Test…Broker` без сети. Утверждай только то, что имитатор способен доказать.
- `pytest-cov` включает `branch = true`, порог `fail_under = 100` для всего production-пакета. Исключай тесты, тестовую обвязку и весь каталог миграций, не CLI или рукописную диалектную ветку. Блокирующий запуск сервера подменяй на границе `run`, проверяя команду Typer, её валидацию и параметры запуска. Не измеряй только изменённые модули и не округляй порог.

## Wheel и контейнер

`uv build` создаёт sdist и wheel. Установи wheel в чистое окружение вне checkout; проверь `<команда> --help`, чтение packaged `configure.default.yaml`, наличие ресурсов Alembic и smoke нужных разовых команд без сетевых соединений. Активация окружения не требуется, если вызываешь установленные скрипты по пути.

Тесты и сборщик pytest — разработческие входы: держи их в репозитории и sdist, но исключи из wheel через `[tool.uv.build-backend] wheel-exclude` (это `**/*.test.py` и каталог `pytest_plugin`). Данные внутри каталога пакета (`configure.default.yaml`, `env.py`, `script.py.mako`, ревизии) попадают в wheel автоматически; после сборки проверь их наличие списком архива.

Начальную ревизию Alembic генерируй реальным `env.py` на SQLite-файле (`alembic revision --autogenerate` при конфигурации БД через env). Затем примени `upgrade head` и повтори autogenerate: второй запуск должен найти ноль отличий — это проверяет, что ревизия и `Base.metadata` совпадают. Ревизия импортирует только `alembic.op` и `sqlalchemy`, ничего из текущего `models`, `services` или `infra`. В шаблоне команды `migrate` ошибка соединения с БД завершает процесс с ненулевым кодом и traceback драйвера: для одноразовой команды это приемлемо, не маскируй её под readiness-статус.

Скопируй [Dockerfile](../assets/Dockerfile), [compose.yaml](../assets/compose.yaml) и [.dockerignore](../assets/dockerignore) (как `.dockerignore`). Все долгоживущие роли используют один образ и один `ENTRYPOINT`, меняется только `command`. В Compose вынеси каждую используемую роль в отдельный сервис; outbox не масштабируй и обновляй без наложения старой и новой реплик. DB/broker URL, порты, профиль миграций и healthchecks подбирай по конфигурации проекта; шаблон Compose показывает только роль HTTP, а не готовый production-стек. Не запекай секреты в образ. Проверь `docker compose config`, сборку и `docker run --rm <образ> --help`. Образ запускается от непривилегированного пользователя (uid задан в Dockerfile): файловые тома и каталоги для SQLite должны быть ему доступны, иначе `migrate`/`serve` упадут с `unable to open database file`, а readiness честно покажет `failed: ["database"]`. Миграции в контейнере выполняются отдельным запуском `docker run --rm <образ> migrate`, а не при старте сервера. При недоступном брокере `consume` не завершает startup: liveness отвечает, readiness возвращает `503` с `failed: ["lifecycle"]`, и SIGTERM корректно завершает процесс (FastStream пишет `shut down gracefully`, код выхода 0).
