from polyfactory.factories.sqlalchemy_factory import SQLAlchemyFactory, SQLAlchemyPersistenceMethod
from polyfactory.fields import Ignore, Require

from orders.modules.database.models import OrderRow, OutboxRow


class OrderRowFactory(SQLAlchemyFactory[OrderRow]):
    __persistence_method__ = SQLAlchemyPersistenceMethod.FLUSH
    __set_primary_key__ = False

    created_at = Ignore()
    status = Ignore()


class OutboxRowFactory(SQLAlchemyFactory[OutboxRow]):
    __persistence_method__ = SQLAlchemyPersistenceMethod.FLUSH
    __set_primary_key__ = False

    attempts = Ignore()
    created_at = Ignore()
    status = Ignore()
    payload = Require()
