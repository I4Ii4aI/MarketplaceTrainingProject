"""ORM-модель обработанного события платёжного провайдера."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, String, UniqueConstraint, true
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.model_base import Base, UUIDMixin


class Webhook(UUIDMixin, Base):
    __tablename__ = "webhook_events"
    __table_args__ = (
        # Одно событие провайдера можно обработать только один раз.
        UniqueConstraint("provider", "external_id", name="uq_webhook_provider_event"),
    )

    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    external_id: Mapped[str] = mapped_column(String(255), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    signature_valid: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=true(), nullable=False
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
