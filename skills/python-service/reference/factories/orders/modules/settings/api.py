from polyfactory.factories.pydantic_factory import ModelFactory

from orders.modules.settings import APISettings


class APISettingsFactory(ModelFactory[APISettings]):
    __use_defaults__ = True

    @classmethod
    def host(cls) -> str:
        return cls.__faker__.ipv4()

    @classmethod
    def port(cls) -> int:
        return cls.__faker__.port_number()
