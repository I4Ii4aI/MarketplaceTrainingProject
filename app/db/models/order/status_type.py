from sqlalchemy import Enum

from app.domain.OrderStatus import OrderStatus

ORDER_STATUS_DB_TYPE = Enum(
    OrderStatus,
    name="order_status_enum",
    native_enum=True,
    values_callable=lambda statuses: [status.value for status in statuses],
)
