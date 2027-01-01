"""Database settings: an off branch and one enabled branch per driver."""

from pathlib import Path
from typing import Annotated, Literal, LiteralString

from pydantic import Discriminator, GetPydanticSchema, SecretStr

from .base import Disabled, Integration

type DatabaseType = Annotated[LiteralString, GetPydanticSchema(lambda _, h: h(str))]


class SQLiteDatabaseSettings[Type: DatabaseType = Literal["sqlite"], Enable: bool = Literal[True]](Integration[Enable]):
    type: Type
    path: Path


class PostgresDatabaseSettings[Type: DatabaseType = Literal["postgres"], Enable: bool = Literal[True]](
    Integration[Enable]
):
    type: Type
    host: str
    port: int
    user: str
    password: SecretStr
    name: str


DatabaseSettings = Annotated[
    Disabled | Annotated[SQLiteDatabaseSettings | PostgresDatabaseSettings, Discriminator("type")],
    Discriminator("enable"),
]
type DatabaseEnabled = SQLiteDatabaseSettings | PostgresDatabaseSettings
