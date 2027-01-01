# Настройки, DI и время жизни

## Один загрузчик, два чтения, одна зависимость

Точка входа вызывает обычную синхронную функцию из `dependencies/settings.py`. Это первое чтение: настройки нужны для выбора ролей, проверки обязательных интеграций и параметров запуска. Фабрика `infra/<provider>/application.py` получает этот объект аргументом. При старте долгоживущего приложения фреймворк вызывает **ту же функцию** как lifespan-зависимость: это второе чтение. Значение второго чтения разделяется внутри данного lifespan. Не добавляй кэш процесса, ручное управление async-генератором или отдельную зависимость настроек на запрос. Для настроек без освобождаемых ресурсов `yield` не нужен.

```python
# dependencies/settings.py
from typing import Annotated

from fastapi import Depends

from example.modules.settings import Settings, load_settings


def get_settings() -> Settings:
    return load_settings()


SettingsDependency = Annotated[Settings, Depends(get_settings, scope="lifespan")]
```

```python
# dependencies/database.py
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from example.dependencies.settings import SettingsDependency
from example.domain.errors.configuration import DatabaseDisabledError
from example.modules.database import AsyncSessionFactory, open_session_factory


@asynccontextmanager
async def provide_sessions(settings: SettingsDependency) -> AsyncIterator[AsyncSessionFactory]:
    database = settings.database
    if not database.enable:
        raise DatabaseDisabledError("Для этого провайдера нужна база данных")
    async with open_session_factory(database) as factory:
        yield factory
```

Функция `provide_sessions` владеет фабрикой сессий, не отдельной сессией. Когда зависимость необходима даже без запроса, регистрируй тот же callable на корневом FastAPI через `Depends(provide_sessions, scope="lifespan")`. Его дочерние зависимости тоже должны иметь `scope="lifespan"`. Для действительно опциональной интеграции можно иметь ресурс `T | None`; обязательный DI-алиас должен гарантировать `T` через проверку, а не маскировать `None` другой аннотацией. Liveness не запрашивает опциональные ресурсы.

Для FastStream открывай ресурсы в lifespan из `dependencies/<provider>/`, вызывая `get_settings()` один раз при входе и передавая значение ресурсным фабрикам. Контекст провайдера содержит только ресурсы своего экземпляра приложения: опубликуй их до старта подписок, убери при выходе, закрой через `async with` или `AsyncExitStack` в обратном порядке. Не закрывай БД раньше остановки активных обработчиков. Для settings-only CLI-команды второго чтения нет, если она не запускает lifespan. Не меняй файлы/env между двумя чтениями при обычном запуске; если состояние обязательного компонента изменилось, проверь инвариант при открытии ресурса, а не обслуживай неполную конфигурацию.

В тестах фабрика принимает тестовые настройки, а lifespan получает их через `app.dependency_overrides[get_settings] = fixture_callable` до `with TestClient(app)`. Ключ и значение — вызываемые функции, не объекты `Depends`. Не заводи альтернативную фабрику приложения, глобальные держатели и дублирующие фикстуры.

## Общий ресурс для нескольких провайдеров

Алиас ресурса локального провайдера собирай рядом с его DI. Когда ресурс разделяют HTTP и consumer, экспортируй один алиас из `dependencies/domain.py`:

```python
from typing import Annotated

from fastapi import Depends
from faststream import Context

from example.dependencies.database import provide_sessions
from example.modules.database import AsyncSessionFactory

SessionFactory = Annotated[
    AsyncSessionFactory,
    Depends(provide_sessions, scope="lifespan"),
    Context("session_factory"),
]
```

`Context` — метаданные, не значение, возвращаемое из обычной функции-зависимости. У каждого провайдера свой способ разрешения маркера. Сервис использует `session_factory: SessionFactory`, при прямом вызове получает `async_sessionmaker` обычным аргументом. Совместимость двух маркеров закрепляй тестом вызова и публичной схемы на зафиксированных версиях. Если провайдер не понимает общую аннотацию, его явная транспортная точка входа получает значение своим DI и передаёт его того же типа в обычную сервисную функцию. Не генерируй аннотации и фабрики бизнес-функций, не патчь контейнер, не вводи доменный адаптер.

## Источники настроек

`Settings` наследует `BaseSettings`. Загружай доверенную конфигурацию через `Settings.model_validate({})`. Порядок приоритета: **аргументы инициализации → env → `.env` → `configuration.yaml` → `configuration.default.yaml` → файловые секреты → дефолты модели**. Сохраняй `init_settings` и `file_secret_settings`; для env и `.env` используй штатные источники с точечной адаптацией флага [включения](#модели-и-секции-включения). Дефолты модели библиотека добавляет сама. Файловые секреты читаются, если настроен каталог секретов.

Для YAML используй один `YamlConfigSettingsSource` с `yaml_file=[DEFAULT_FILE, LOCAL_FILE]` и `deep_merge=True`: внутри источника последний файл имеет приоритет. Файлы читаются из рабочего каталога. Версионируй `configuration.default.yaml` для разработки и CI; держи его рабочим без секретов и внешних сервисов (SQLite `:memory:`, интеграции выключены), чтобы процесс запускался на одних дефолтах: его содержит только development-таргет образа, production-таргет собирается без него ([Wheel и контейнер](tooling.md#wheel-и-контейнер)). Добавляй `.env` и `configuration.yaml` в `.gitignore`. При запуске установленного wheel предоставляй файлы в рабочем каталоге, а не внутри пакета.

Используй `snake_case` в моделях и YAML, а в env — имена тех же полей с префиксом сервиса и разделителем вложенности `__`, например `ORDERS__API__PORT`. Проверяй приоритет на вложенном поле. Оставь слияние штатным источникам: оно объединяет вложенные словари и не выбрасывает поля прежнего драйвера. Поэтому смена драйвера поверх файла дефолтов с другим драйвером невозможна ни через `configuration.yaml`, ни через env — `extra="forbid"` отвергнет оставшиеся поля; для другой СУБД предоставь полную конфигурацию без нижележащих ключей дефолтов (в production-образе файла дефолтов нет, поэтому там это единственный режим). Обязательные поля объявляй без дефолта; для опциональных допускается `= None`. Реальные секреты не коммить.

**Проверка каскада.** Для тестов загрузчика используй настоящие источники: `tmp_path` и `monkeypatch.chdir` для файлов, `monkeypatch.setenv` / `delenv` для env. Задай одному полю разные значения в нескольких источниках и убирай побеждающий источник, чтобы проверить следующий. При частичном YAML-переопределении проверь и изменённое поле, и соседнее унаследованное поле. Для проверки пути загрузи настройки из двух рабочих каталогов в одном процессе; для проверки production-конфигурации — из каталога с полным `configuration.yaml`, но без дефолтов. Примеры: [тесты загрузчика](../../../demo/src/orders/modules/settings/loader.test.py).

## Модели и секции включения

Размещай модели по секциям: `api.py`, `database.py`, `nats.py` и т. п.; порядок элементов внутри файлов — в [архитектуре](architecture.md#порядок-элементов-в-python-файле). В `base.py` оставляй общие модели, в `settings.py` — корневой `Settings` и сборку источников. Все модели настроек, кроме корневой, наследуют `BaseSettingsModel(BaseModel)` с `extra="forbid"`: секции без флага включения — напрямую, включаемые — через `Integration[Enable]`. В CamelCase сохраняй аббревиатуры в верхнем регистре: `APISettings`, `NATSSettings`, `SQLiteDatabaseSettings`. Включённую модель называй `<Имя>Settings`, а объединение включённой и выключенной веток при необходимости выноси в отдельное имя, например `NATSSection`.

`Disabled(Integration[Literal[False]])` — одна общая выключенная ветка; включённая модель параметризуется как `class NATSSettings[Enable: bool = Literal[True]](Integration[Enable])`. Значение `enable` остаётся обязательным. Строковый флаг из env или dotenv штатный источник передаёт без преобразования, а `Discriminator("enable")` требует реальный `bool`. Для этого в подклассах `EnvSettingsSource` и `DotEnvSettingsSource` приведи только листья `enable` через `TypeAdapter(bool).validate_python`, как в [эталонном загрузчике](../../../demo/src/orders/modules/settings/settings.py). Используй `Discriminator("enable")` без строковых меток и не объявляй `enable` повторно в наследниках: достаточно `enable: Enable` в `Integration` и значения `Literal` в параметре дженерика. Нераспознанное значение оставь в своём источнике: оно должно вызвать ошибку, если победит в каскаде, но не помешать валидному значению из более приоритетного источника. Проверь оба исхода, например `.env` с `enable=maybe` без env-переопределения и с `enable=off` в env.

**Сужение по `enable`.** В точках входа, фабриках приложений, зависимостях и пробах проверяй сам флаг: `if not section.enable` для выключенной ветки и `if section.enable` для включённой. При отказе через `raise` или `return` код после проверки относится к включённой ветке, как в примере `provide_sessions` выше. `ty` сужает union по `Literal[False]` и `Literal[True]`: после проверки можно читать поля включённой модели (`settings.nats.url`) или передавать БД в функцию, ожидающую только включённые драйверы. Самого флага достаточно: импорт `Disabled`, `TypeGuard`, `cast` и подавление диагностики не требуются. Если сужение не сработало, проверь, что в типе секции сохранены литералы, а не общий `bool`. Имя `enable` одинаково в Python, YAML и дискриминаторе; в env это лист `<ПРЕФИКС>__<СЕКЦИЯ>__ENABLE`.

Не нормализуй всю модель и не удаляй поля перед валидацией. Для БД внутри включённой ветки сохрани дискриминатор `type` с `Literal` по умолчанию для каждого драйвера. Проверяй отключение одним флагом, обе ветки драйвера и отказ на несовместимых полях.

Уровень логирования объявляй через `Literal` поддерживаемых значений (`debug`, `info`, `warning`, `error`, `critical`). Длительности объявляй как `datetime.timedelta`, без единицы измерения в имени поля: `readiness_timeout`. В YAML используй ISO 8601 (например, `PT2S`); преобразуй в секунды через `total_seconds()` только на границе API, которое ожидает число.
