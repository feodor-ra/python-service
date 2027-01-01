from polyfactory.factories.pydantic_factory import ModelFactory

from orders.modules.settings import Disabled


class DisabledFactory(ModelFactory[Disabled]):
    enable = False
