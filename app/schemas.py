from __future__ import annotations

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class PassRequestCreate(BaseModel):
    visitor_name: str = Field(min_length=1, max_length=255)
    visitor_document: str = Field(min_length=1, max_length=64)
    host_employee: str = Field(min_length=1, max_length=255)
    visit_at: datetime
    purpose: str = Field(min_length=1, max_length=500)


class ActionRequest(BaseModel):
    comment: Optional[str] = Field(default=None, max_length=500)
    reject_reason: Optional[str] = Field(default=None, max_length=500)


class PassRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    number: str
    status: str
    created_at: datetime
    updated_at: datetime
    visitor_name: str
    visitor_document: str
    host_employee: str
    visit_at: datetime
    purpose: str
    security_approved: bool
    host_confirmed: bool
    reject_reason: Optional[str] = None


class HistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    action: str
    from_status: Optional[str]
    to_status: str
    actor_role: str
    actor: str
    comment: Optional[str]
    occurred_at: datetime


class ListOut(BaseModel):
    items: list[PassRequestOut]
    total: int


class ActionsOut(BaseModel):
    actions: list[str]