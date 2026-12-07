from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Optional

from app.errors import (
    ConditionFailedError,
    ForbiddenActionError,
    InvalidTransitionError,
)
from app.models import PassRequest


Effect = Callable[[PassRequest, dict], None]
Condition = Callable[[PassRequest, dict], bool]


@dataclass
class Action:
    code: str
    allowed_roles: set[str]
    target_status: Optional[str] = None
    condition: Optional[Condition] = None
    effect: Optional[Effect] = None


@dataclass
class State:
    code: str
    actions: dict[str, Action] = field(default_factory=dict)

    def get_action(
        self,
        action_code: str,
        role: str,
        entity: PassRequest,
        body: dict,
    ) -> Action:
        action = self.actions.get(action_code)
        if action is None:
            raise InvalidTransitionError(
                f"Action '{action_code}' is not allowed in state '{self.code}'"
            )
        if role not in action.allowed_roles:
            raise ForbiddenActionError(
                f"Role '{role}' cannot perform action '{action_code}' "
                f"in state '{self.code}'"
            )
        if action.condition is not None and not action.condition(entity, body):
            raise ConditionFailedError(
                f"Condition for action '{action_code}' not met"
            )
        return action

    def list_actions(self, role: str) -> list[str]:
        return [
            code
            for code, action in self.actions.items()
            if role in action.allowed_roles
        ]


def _set_security_approved(entity: PassRequest, body: dict) -> None:
    entity.security_approved = True


def _set_host_confirmed(entity: PassRequest, body: dict) -> None:
    entity.host_confirmed = True


def _reject_security(entity: PassRequest, body: dict) -> None:
    entity.reject_reason = body.get("reject_reason") or "Security service rejected"


def _reject_host(entity: PassRequest, body: dict) -> None:
    entity.reject_reason = body.get("reject_reason") or "Host employee rejected"


def _rework(entity: PassRequest, body: dict) -> None:
    entity.security_approved = False
    entity.host_confirmed = False
    entity.reject_reason = None


def _visit_in_future(entity: PassRequest, body: dict) -> bool:
    return entity.visit_at > datetime.now(timezone.utc)


class CreatedState(State):
    def __init__(self):
        super().__init__(
            code="created",
            actions={
                "submit": Action("submit", {"visitor", "host_employee"}, target_status="in_progress"),
                "cancel": Action("cancel", {"visitor", "host_employee"}, target_status="cancelled"),
            },
        )


class InProgressState(State):
    def __init__(self):
        super().__init__(
            code="in_progress",
            actions={
                "approve_security": Action(
                    "approve_security", {"security_service"}, effect=_set_security_approved,
                ),
                "reject_security": Action(
                    "reject_security", {"security_service"},
                    target_status="rejected", effect=_reject_security,
                ),
                "confirm_host": Action(
                    "confirm_host", {"host_employee"}, effect=_set_host_confirmed,
                ),
                "reject_host": Action(
                    "reject_host", {"host_employee"},
                    target_status="rejected", effect=_reject_host,
                ),
                "finalize": Action(
                    "finalize", {"system"}, target_status="approved",
                    condition=lambda e, b: e.security_approved and e.host_confirmed,
                ),
                "cancel": Action("cancel", {"visitor", "host_employee"}, target_status="cancelled"),
            },
        )


class ApprovedState(State):
    def __init__(self):
        super().__init__(
            code="approved",
            actions={
                "issue": Action(
                    "issue", {"pass_bureau"}, target_status="issued",
                    condition=_visit_in_future,
                ),
                "expire": Action("expire", {"system"}, target_status="expired"),
                "cancel": Action("cancel", {"visitor", "host_employee"}, target_status="cancelled"),
            },
        )


class RejectedState(State):
    def __init__(self):
        super().__init__(
            code="rejected",
            actions={
                "rework": Action(
                    "rework", {"visitor", "host_employee"},
                    target_status="created", effect=_rework,
                ),
            },
        )


class IssuedState(State):
    def __init__(self):
        super().__init__(code="issued", actions={})


class ExpiredState(State):
    def __init__(self):
        super().__init__(code="expired", actions={})


class CancelledState(State):
    def __init__(self):
        super().__init__(code="cancelled", actions={})


STATES: dict[str, State] = {
    "created": CreatedState(),
    "in_progress": InProgressState(),
    "approved": ApprovedState(),
    "rejected": RejectedState(),
    "issued": IssuedState(),
    "expired": ExpiredState(),
    "cancelled": CancelledState(),
}


def get_state(status: str) -> State:
    state = STATES.get(status)
    if state is None:
        raise InvalidTransitionError(f"Unknown status '{status}'")
    return state