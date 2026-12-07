from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Body, Depends, Header, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_session
from app.errors import EntityNotFoundError, ForbiddenActionError
from app.models import PassRequest, PassRequestHistory, generate_number
from app.schemas import (
    ActionRequest,
    ActionsOut,
    HistoryOut,
    ListOut,
    PassRequestCreate,
    PassRequestOut,
)
from app.states import get_state

router = APIRouter(tags=["pass-requests"])


def _get_entity(
    session: Session,
    request_id: uuid.UUID,
    lock: bool = False,
) -> PassRequest:
    stmt = select(PassRequest).where(PassRequest.id == request_id)
    if lock:
        stmt = stmt.with_for_update()
    entity = session.execute(stmt).scalar_one_or_none()
    if entity is None:
        raise EntityNotFoundError(f"Pass request {request_id} not found")
    return entity


@router.post(
    "/pass-requests",
    status_code=201,
    response_model=PassRequestOut,
)
def create_pass_request(
    payload: PassRequestCreate,
    session: Session = Depends(get_session),
    x_role: str = Header(..., alias="X-Role"),
    x_actor: str = Header(..., alias="X-Actor"),
):
    if x_role not in {"visitor", "host_employee"}:
        raise ForbiddenActionError(
            f"Role '{x_role}' cannot create pass requests"
        )

    visit_at = payload.visit_at
    if visit_at.tzinfo is None:
        visit_at = visit_at.replace(tzinfo=timezone.utc)

    entity = PassRequest(
        number=generate_number(),
        status="created",
        visitor_name=payload.visitor_name,
        visitor_document=payload.visitor_document,
        host_employee=payload.host_employee,
        visit_at=visit_at,
        purpose=payload.purpose,
    )
    session.add(entity)
    session.flush()

    session.add(
        PassRequestHistory(
            pass_request_id=entity.id,
            action="create",
            from_status=None,
            to_status="created",
            actor_role=x_role,
            actor=x_actor,
            comment=None,
        )
    )
    session.commit()
    session.refresh(entity)
    return entity


@router.get("/pass-requests", response_model=ListOut)
def list_pass_requests(
    status: Optional[list[str]] = Query(default=None),
    created_from: Optional[datetime] = Query(default=None),
    created_to: Optional[datetime] = Query(default=None),
    host_employee: Optional[str] = Query(default=None),
    visitor_name: Optional[str] = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
):
    conditions = []
    if status:
        conditions.append(PassRequest.status.in_(status))
    if created_from:
        conditions.append(PassRequest.created_at >= created_from)
    if created_to:
        conditions.append(PassRequest.created_at <= created_to)
    if host_employee:
        conditions.append(PassRequest.host_employee == host_employee)
    if visitor_name:
        conditions.append(PassRequest.visitor_name.ilike(f"%{visitor_name}%"))

    stmt = select(PassRequest)
    count_stmt = select(func.count()).select_from(PassRequest)
    for cond in conditions:
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    stmt = stmt.order_by(PassRequest.created_at.desc()).limit(limit).offset(offset)
    items = session.execute(stmt).scalars().all()
    total = session.execute(count_stmt).scalar_one()
    return ListOut(items=items, total=total)


@router.get("/pass-requests/{request_id}", response_model=PassRequestOut)
def get_pass_request(
    request_id: uuid.UUID,
    session: Session = Depends(get_session),
):
    return _get_entity(session, request_id)


@router.get("/pass-requests/{request_id}/actions", response_model=ActionsOut)
def list_actions(
    request_id: uuid.UUID,
    session: Session = Depends(get_session),
    x_role: str = Header(..., alias="X-Role"),
):
    entity = _get_entity(session, request_id)
    state = get_state(entity.status)
    return ActionsOut(actions=state.list_actions(x_role))


@router.post(
    "/pass-requests/{request_id}/actions/{action_code}",
    response_model=PassRequestOut,
)
def perform_action(
    request_id: uuid.UUID,
    action_code: str,
    payload: Optional[ActionRequest] = Body(default=None),
    session: Session = Depends(get_session),
    x_role: str = Header(..., alias="X-Role"),
    x_actor: str = Header(..., alias="X-Actor"),
):
    body = (payload or ActionRequest()).model_dump()

    entity = _get_entity(session, request_id, lock=True)
    state = get_state(entity.status)
    action = state.get_action(action_code, x_role, entity, body)

    from_status = entity.status

    if action.effect is not None:
        action.effect(entity, body)

    if action.target_status is not None:
        entity.status = action.target_status

    entity.updated_at = datetime.now(timezone.utc)

    session.add(
        PassRequestHistory(
            pass_request_id=entity.id,
            action=action_code,
            from_status=from_status,
            to_status=entity.status,
            actor_role=x_role,
            actor=x_actor,
            comment=(payload.comment if payload else None),
        )
    )
    session.commit()
    session.refresh(entity)
    return entity


@router.get(
    "/pass-requests/{request_id}/history",
    response_model=list[HistoryOut],
)
def get_history(
    request_id: uuid.UUID,
    session: Session = Depends(get_session),
):
    _get_entity(session, request_id)
    stmt = (
        select(PassRequestHistory)
        .where(PassRequestHistory.pass_request_id == request_id)
        .order_by(PassRequestHistory.occurred_at.asc())
    )
    return session.execute(stmt).scalars().all()