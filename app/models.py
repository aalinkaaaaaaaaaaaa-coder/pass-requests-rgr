from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


ALLOWED_STATUSES = (
    "created",
    "in_progress",
    "approved",
    "rejected",
    "issued",
    "expired",
    "cancelled",
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def generate_number() -> str:
    return f"PR-{_utcnow():%Y%m%d}-{uuid.uuid4().hex[:6].upper()}"


class PassRequest(Base):
    __tablename__ = "pass_requests"
    __table_args__ = (
        CheckConstraint(
            "status IN ('created','in_progress','approved','rejected','issued','expired','cancelled')",
            name="ck_pass_requests_status",
        ),
        Index("ix_pass_requests_status", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    number: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    visitor_name: Mapped[str] = mapped_column(String(255), nullable=False)
    visitor_document: Mapped[str] = mapped_column(String(64), nullable=False)
    host_employee: Mapped[str] = mapped_column(String(255), nullable=False)
    visit_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    purpose: Mapped[str] = mapped_column(String(500), nullable=False)

    security_approved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    host_confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    reject_reason: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    history: Mapped[list["PassRequestHistory"]] = relationship(
        back_populates="pass_request",
        order_by="PassRequestHistory.occurred_at",
        cascade="all, delete-orphan",
    )


class PassRequestHistory(Base):
    __tablename__ = "pass_request_history"
    __table_args__ = (
        Index("ix_pass_request_history_pass_request_id", "pass_request_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    pass_request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("pass_requests.id", ondelete="CASCADE"), nullable=False
    )

    action: Mapped[str] = mapped_column(String(64), nullable=False)
    from_status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(32), nullable=False)
    actor: Mapped[str] = mapped_column(String(255), nullable=False)
    comment: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )

    pass_request: Mapped[PassRequest] = relationship(back_populates="history")