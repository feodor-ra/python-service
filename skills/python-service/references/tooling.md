# Инструменты, тесты и поставка

## Начало работы

Скопируй [pyproject.toml](../assets/pyproject.toml), [Justfile](../assets/Justfile), [конфигурацию pre-commit](../assets/pre-commit-config.yaml) в `.pre-commit-config.yaml`, а [CI](../assets/ci.yaml) — в `.github/workflows/ci.yaml`. В шаблоне `orders` — пример имени пакета и CLI. Замени его в `[project]`, `[project.scripts]`, coverage, Import Linter, Docker и CI; укажи только используемые runtime-зависимости.

Для runtime-, dev- и тестовых зависимостей, а также сборочного бэкенда указывай явный диапазон: минимальную поддерживаемую версию включай через `>=`, первую неподдерживаемую исключай через `<`. Например, `aiosqlite>=0.22.1,<0.23.0` допускает патчи серии `0.22`, начиная с `0.22.1`. В `requires-python` задай `>=3.14.0,<3.15.0`. Сохрани `uv.lock` после `uv lock`. CI и чистый checkout используют `uv sync --locked`; отсутствие lockfile или расхождение — ошибка. При плановом обновлении выбери последние совместимые стабильные версии, обнови lockfile и повтори все проверки. В CI и Docker используй те же версии `uv` и Python, что и локально.

В `.pre-commit-config.yaml` подключай официальные удалённые репозитории Ruff и `ty`. Фиксируй `rev` на тех же версиях, что и в `uv.lock`. Хуки Ruff проверяют код без правок, а хук `ty` проверяет весь проект с зависимостями из lockfile, даже при удалении файла.

`[tool.ty.rules]` содержит ровно `all = "error"` и не ослабляет отдельные правила. Это обязательный режим: `warn` тоже валит `ty check`, но остаётся невидимым в редакторе и хуке, поэтому `non-exhaustive-match`, `invalid-argument-type` и `missing-override-decorator` читаются как ошибки на каждой поверхности. `[tool.ty.src]` включает `src` и `conftest.py`; `exclude` оставляет только каталог миграций. Тесты проверяются наравне с production-кодом — аннотации в них необязательны там, где `ty` выводит тип сам, а не потому что файл исключён.

Хук `ty` — это `uv check`, а не `ty check`: он читает метаданные зависимостей uv, поэтому только в нём включается `missing-direct-dependency`. Тесты лежат внутри `src/`, uv не относит их к коду пакета и не считает non-package файлами, поэтому хук требует `pytest` в runtime-зависимостях. Оба ослабления живут только в `[[tool.ty.overrides]]` с `include = ["**/*.test.py", "conftest.py"]`: `missing-direct-dependency = "ignore"` ради этой ошибки хука и `import-not-found = "ignore"` ради [относительных импортов в тестах](#тесты-рядом-с-кодом). Тесты остаются под всеми остальными правилами, а `import pytest` в production-коде хук по-прежнему отвергает. Не переноси тестовые зависимости в `[project.dependencies]`: они попадут в wheel. `all = "error"` остаётся без единого `ignore`/`warn` в `[tool.ty.rules]`.

### Исправление ошибок ty

Ошибка типизации — это вопрос к границе, а не к комментарию. Выбери исправление по причине ошибки:

- **Переопределяемый метод без `@override`** (`missing-override-decorator`): поставь `@typing.override` под `@classmethod`/`@property` и над `def`. После этого Ruff перестаёт ругаться на неиспользуемые параметры метода — убери лишние `# ruff: ignore[unused-class-method-parameter]`, иначе сработает `unused-suppression-comment`.
- **Фейк или заглушка с чужой сигнатурой** (`invalid-assignment`, `invalid-argument-type` к полю/атрибуту библиотеки): повтори сигнатуру замещаемого метода один в один — имя и тип параметра, а не `_timeout` с `**kwargs`. Параметр `timeout` в заглушке — чужая сигнатура: подави `async-function-with-timeout` на строке с пояснением.
- **Атрибут, которого нет у базового класса** (`missing-attribute` на `handler.subject` у `broker.subscribers`): `subscribers` типизирован базовым `SubscriberUsecase`, а `subject` живёт на `LogicSubscriber`. Сузь через `assert isinstance(handler, LogicSubscriber)`; `LogicSubscriber` — публичный класс `faststream.nats.subscriber`.
- **`Unknown` из нетипизированной библиотеки** (`unsound-return`, `invalid-argument-type: found object`): не аннотируй атрибут фейка как `object()` — дай ему реальный тип, который ждёт граница (`self.brokers: list[NatsBroker] = [NatsBroker()]`; брокер не стартует). Значение из фабрики с нетипизированными внутренностями сузь через `assert isinstance(app, AsgiFastStream)` перед `return`.
- **Непараметризованный generic** (`missing-type-argument` на `dict`, `list`): укажи аргументы (`dict[str, Any]`, `list[dict[str, Any]]`), а не `dict`.
- **Намеренно неверный тип** (проверка runtime-защиты: `get_url({"type": "mysql"})`, `SQLiteDatabaseSettings(..., host=...)`): подави на строке и назови правило `ty`: `# ty: ignore[invalid-argument-type]`, `# ty: ignore[unknown-argument]`. В комментарии `type: ignore` кода без префикса `ty:` читаются как mypy-коды и `ty` не подавляют; пиши `# type: ignore[arg-type, ty:invalid-argument-type]` только когда комментарий обслуживает оба инструмента, иначе — `# ty: ignore[...]`. Каждое подавление проверяется правилом `unused-ignore-comment`/`unused-type-ignore-comment`: если после исправления типизации комментарий перестал быть нужным, `ty` сам на него укажет — удали его. В тесте, где проверяемая функция импортирована относительно, ty не видит и неверный аргумент: подавление `ty:` там не нужно, комментарий `# type: ignore[arg-type]` остаётся только для mypy.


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
- **Относительные импорты в тестах.** Соседей по пакету импортируй относительно (`from .application import build_application`, `from . import subscribers`, `from .typer import app`), чужие пакеты — абсолютно (`from orders.modules.settings import Settings`). `pytest-dotted` задаёт тесту имя внутри пакета, поэтому pytest такие импорты выполняет. `ty` не может сопоставить файл с точкой в имени пакету (astral-sh/ty#839, открыто) и читает каждый относительный импорт в тесте как `import-not-found`; для тестовых файлов это правило отключено в `[[tool.ty.overrides]]`. Цена: все имена, импортированные в тесте относительно, имеют тип `Unknown` — `ty` не проверяет их вызовы, а подавления `ty:invalid-argument-type` рядом с ними станут неиспользуемыми. Поэтому у сложных фикстур и заглушек ставь явные типы, чтобы фейк совпадал с границей, которую подменяет, а результат функции с нетипизированными внутренностями сузь через `assert isinstance` перед `return`. Опечатка в абсолютном импорте теста тоже остаётся вне `ty` — её ловит `just test` (`ModuleNotFoundError`). В production-коде относительные импорты допустимы без ограничений.
- Используй [`pytest-dotted`](https://pypi.org/project/pytest-dotted/) как тестовую зависимость: обычный pytest не собирает `*.test.py` из пакета. В `[tool.pytest.ini_options]` шаблона `python_files = ["*.test.py"]` выбирает файлы, а `-p pytest_dotted` в `addopts` подключает сборщик, который загружает тест под именем внутри его пакета (поэтому и работают относительные импорты). Для `*.test.py` этот сборщик не использует assertion rewriting pytest. Проверь `pytest --collect-only` и `just test` с двумя xdist-воркерами.
- Общие ресурсы — pytest-фикстуры из корневого `conftest.py`, получаемые по имени параметра; не импортируй `conftest`. Тесты находятся под тем же `ty` с `all = "error"`, что и production; аннотации необязательны там, где тип выводится.
- Для фабрики, которая не хранит состояние между вызовами и не зависит от фикстур с более узким скоупом, используй `@pytest.fixture(scope="session")`. Определи вызываемую функцию внутри фикстуры и возвращай её; каждый вызов создаёт новый объект. Фикстуры с изменяемым состоянием на один тест или с `monkeypatch` оставляй с `function`-скоупом.
- Не подключай внешние сервисы: БД — SQLite in-memory с `Base.metadata.create_all`, async-движком и `StaticPool`, если соединение нужно разделять между сессиями. Фикстура закрывает движок. Для внешних HTTP/gRPC-клиентов подставь транспорт или stub, для Redis — Fake Redis, для FastStream — `Test…Broker` без сети. Утверждай только то, что имитатор способен доказать.
- `pytest-cov` включает `branch = true`, порог `fail_under = 100` для всего production-пакета. Исключай тесты, тестовую обвязку и весь каталог миграций, не CLI или рукописную диалектную ветку. Блокирующий запуск сервера подменяй на границе `run`, проверяя команду Typer, её валидацию и параметры запуска. Не измеряй только изменённые модули и не округляй порог.

## Wheel и контейнер

`uv build` создаёт sdist и wheel. Установи wheel в чистое окружение вне checkout; проверь `<команда> --help` и наличие ресурсов Alembic. Подготовь в этом каталоге [файлы конфигурации](settings-di.md#источники-настроек) и запусти нужные разовые команды без сетевых соединений. Активация окружения не требуется, если вызываешь установленные скрипты по пути.

Тесты держи в репозитории и sdist, но исключи `**/*.test.py` из wheel через `[tool.uv.build-backend] wheel-exclude`. Данные внутри каталога пакета (`env.py`, `script.py.mako`, ревизии) попадают в wheel автоматически; после сборки проверь их наличие списком архива.

Начальную ревизию Alembic генерируй реальным `env.py` на SQLite-файле (`alembic revision --autogenerate` при конфигурации БД через env). Затем примени `upgrade head` и повтори autogenerate: второй запуск должен найти ноль отличий — это проверяет, что ревизия и `Base.metadata` совпадают. Ревизия импортирует только `alembic.op` и `sqlalchemy`, ничего из текущего `models`, `services` или `infra`. В шаблоне команды `migrate` ошибка соединения с БД завершает процесс с ненулевым кодом и traceback драйвера: для одноразовой команды это приемлемо, не маскируй её под readiness-статус.

Скопируй [Dockerfile](../assets/Dockerfile), [compose.yaml](../assets/compose.yaml) и [.dockerignore](../assets/dockerignore) (как `.dockerignore`). Все долгоживущие роли используют один образ и один `ENTRYPOINT`, меняется только `command`.

Образ собирай на Alpine (`python:<версия>-alpine`): перед переходом проверь по lockfile, что у каждого компилируемого пакета есть wheel `musllinux_<…>_x86_64`/`aarch64` для нужного CPython, иначе добавь `build-base` в builder-этап. Базовые образы фиксируй по digest (`имя:тег@sha256:…`); тег рядом с digest документирует, на что он указывает, обновляй их парой через `docker buildx imagetools inspect <образ>`. `curl` в `python:*-alpine` отсутствует — установи его в runtime-этапе (`apk add --no-cache curl`); healthcheck в Compose задавай как `curl --fail --silent --output /dev/null <url>`.

Dockerfile содержит два финальных таргета с общим `runtime`:

- `development` — для локальной разработки и CI: содержит версионируемый `configuration.default.yaml`, поэтому `migrate` и проверки запускаются без монтирования файла. В Compose указывай `build.target: development`.
- `production` (последний этап, таргет по умолчанию) — файл дефолтов явно удаляется из образа; каждое значение поступает из env, смонтированного `configuration.yaml` или файловых секретов.

`.dockerignore` исключает `configuration.yaml`, `.env` и локальные артефакты, но оставляет `configuration.default.yaml` в контексте — он нужен таргету `development`. Секреты в образ не запекай: файл дефолтов содержит только плейсхолдеры.

Передавай настройки при запуске через env или монтируй `configuration.yaml` в `WORKDIR` только для чтения. Учитывай каскад: `deep_merge` подмешивает ключи дефолтов в локальный файл, поэтому для смены драйвера в `configuration.yaml` повтори всю секцию (см. [Источники настроек](settings-di.md#источники-настроек)). В Compose вынеси каждую используемую роль в отдельный сервис; outbox не масштабируй и обновляй без наложения старой и новой реплик. DB/broker URL, порты, профиль миграций и healthchecks подбирай по конфигурации проекта; шаблон Compose показывает только роль HTTP, а не готовый production-стек.

Проверь `docker compose config`, `docker build --target development` и `docker build` (production), наличие `configuration.default.yaml` только в development-образе (`test -s` / `test ! -e`), `docker run --rm <образ> --help` и переход healthcheck в `healthy`. Образ запускается от непривилегированного пользователя (uid задан в Dockerfile): файловые тома и каталоги для SQLite должны быть ему доступны, иначе `migrate`/`serve` упадут с `unable to open database file`, а readiness честно покажет `failed: ["database"]`. Миграции в контейнере выполняются отдельным запуском `docker run --rm <образ> migrate`, а не при старте сервера. При недоступном брокере `consume` не завершает startup: liveness отвечает, readiness возвращает `503` с `failed: ["lifecycle"]`, и SIGTERM корректно завершает процесс (FastStream пишет `shut down gracefully`, код выхода 0).
