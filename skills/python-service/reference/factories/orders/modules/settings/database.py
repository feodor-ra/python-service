from pathlib import Path

from polyfactory.factories.pydantic_factory import ModelFactory

from orders.modules.settings import PostgresDatabaseSettings, SQLiteDatabaseSettings


class SQLiteDatabaseSettingsFactory(ModelFactory[SQLiteDatabaseSettings]):
    type = "sqlite"
    enable = True
    path = Path(":memory:")


class PostgresDatabaseSettingsFactory(ModelFactory[PostgresDatabaseSettings]):
    type = "postgres"
    enable = True

    @classmethod
    def host(cls) -> str:
        return cls.__faker__.hostname()

    @classmethod
    def port(cls) -> int:
        return cls.__faker__.port_number()
