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
# dependencies/fastapi/database.py
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from example.dependencies.settings import SettingsDependency
from example.domain.errors.configuration import DatabaseDisabledError
from example.modules.database import AsyncSessionFactory, open_session_factory
from example.modules.settings import Disabled


@asynccontextmanager
async def provide_sessions(settings: SettingsDependency) -> AsyncIterator[AsyncSessionFactory]:
    database = settings.database
    if isinstance(database, Disabled):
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

from example.dependencies.fastapi.database import provide_sessions
from example.modules.database import AsyncSessionFactory

SessionFactory = Annotated[
    AsyncSessionFactory,
    Depends(provide_sessions, scope="lifespan"),
    Context("session_factory"),
]
```

`Context` — метаданные, не значение, возвращаемое из обычной функции-зависимости. У каждого провайдера свой способ разрешения маркера. Сервис использует `session_factory: SessionFactory`, при прямом вызове получает `async_sessionmaker` обычным аргументом. Совместимость двух маркеров закрепляй тестом вызова и публичной схемы на зафиксированных версиях. Если провайдер не понимает общую аннотацию, его явная транспортная точка входа получает значение своим DI и передаёт его того же типа в обычную сервисную функцию. Не генерируй аннотации и фабрики бизнес-функций, не патчь контейнер, не вводи доменный адаптер.

## Источники настроек

`Settings` наследует `BaseSettings`. Каскад в `settings_customise_sources` — **env → `./configure.yaml` → пакетный `configure.default.yaml`**, в порядке убывания приоритета. Библиотека объединяет вложенные словари по ключам, заменяет списки и скаляры; явный `null` заменяет прежнее значение. Не реализуй отдельный merge. Локальный YAML — только diff, может отсутствовать, в `.gitignore`; пакетные дефолты обязательны и доступны из установленного wheel независимо от CWD. Объявляй обязательные поля без дефолта, для опциональных допускается `= None`. Реальные секреты не коммить: в дефолтах допустим понятный плейсхолдер вроде `<database-password>`, без специальной проверки плейсхолдеров; ошибка может проявиться при подключении.

Используй `snake_case` в Python. При camelCase в YAML и `SECTION__FIELD_NAME` в env убедись, что оба источника дают библиотеке одинаковые ключи **до** слияния. Если `EnvSettingsSource` возвращает имена полей, нормализуй только ключи полей модели к YAML-алиасам, не ключи пользовательских словарей. Это нормализация одного источника, не алгоритм слияния. Простой проект с единым snake_case может использовать встроенный env-источник без нормализации. Для `null` через env задавай явный `env_parse_none_str`, если публично поддерживаешь такое переопределение. Для булевых `Literal` из env преобразуй строки флага в `bool` до выбора ветки (например, `TypeAdapter(bool)`); некорректное значение должно остаться ошибкой. Проверяй приоритет именно на вложенном поле и реальном имени переменной.

```python
# Метод Settings; source для defaults получает путь к ресурсу пакета.
@classmethod
def settings_customise_sources(
    cls,
    settings_cls: type[BaseSettings],
    init_settings: PydanticBaseSettingsSource,
    env_settings: PydanticBaseSettingsSource,
    dotenv_settings: PydanticBaseSettingsSource,
    file_secret_settings: PydanticBaseSettingsSource,
) -> tuple[PydanticBaseSettingsSource, ...]:
    return (
        env_settings,
        YamlConfigSettingsSource(settings_cls, yaml_file=Path("configure.yaml")),
        YamlConfigSettingsSource(settings_cls, yaml_file=packaged_config_path()),
    )
```

Резолвь ресурс через `importlib.resources`; если нужен `as_file()`, держи контекст открытым до окончания чтения. В тестах подменяй рабочий каталог/env либо используй валидированную тестовую модель из тех же пакетных дефолтов. Не выдавай конструкторные overrides за источник продакшн-каскада.

## Секции включения

```python
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Discriminator


class Integration[Enabled: bool](BaseModel):
    enable: Enabled


class Disabled(Integration[Literal[False]]):
    model_config = ConfigDict(extra="ignore")


class RedisSettings(Integration[Literal[True]]):
    url: str


RedisSection = Annotated[Disabled | RedisSettings, Discriminator("enable")]
```

`Disabled` одна на весь пакет; не объявляй `RedisOff`, `DatabaseOff` и их копии. У `Disabled` только обязательный `enable`; остатки полей после deep merge не должны препятствовать отключению. Если enabled-веток несколько, внешний дискриминатор по `enable` разделяет `Disabled` и вложенный union включённых веток по `type`. Pydantic поддерживает вложенные `Annotated` с отдельным дискриминатором на каждый уровень: SQLite и PostgreSQL нельзя объявить двумя плоскими ветками одного `Discriminator("enable")`. Смена драйвера не отменяет согласованное слияние: в новой ветке не используй поля старой, а если строгая валидация запрещает остатки, явно нормализуй поля секции до проверки, не подменяя алгоритм слияния. Тестируй отключение одним флагом и обе включённые ветки.
