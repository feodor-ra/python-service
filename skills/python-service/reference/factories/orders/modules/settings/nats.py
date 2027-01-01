from polyfactory.factories.pydantic_factory import ModelFactory

from orders.modules.settings import NATSSettings


class NATSSettingsFactory(ModelFactory[NATSSettings]):
    enable = True

    @classmethod
    def url(cls) -> str:
        return f"nats://{cls.__faker__.hostname()}:{cls.__faker__.port_number()}"
