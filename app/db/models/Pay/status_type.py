from sqlalchemy import Enum

from app.domain.PaymentStatus import PaymentStatus

PAYMENT_STATUS_DB_TYPE = Enum(
    PaymentStatus,
    name="payment_status_enum",
    native_enum=True,
    values_callable=lambda statuses: [status.value for status in statuses],
)