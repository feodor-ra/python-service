from polyfactory.factories.pydantic_factory import ModelFactory

from orders.domain.orders import CreateOrderRequest, OrderCreatedEvent


class CreateOrderRequestFactory(ModelFactory[CreateOrderRequest]):
    pass


class OrderCreatedEventFactory(ModelFactory[OrderCreatedEvent]):
    @classmethod
    def order_id(cls) -> str:
        return cls.__faker__.uuid4()
