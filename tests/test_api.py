from datetime import datetime, timedelta, timezone
from uuid import uuid4


def _headers(role="visitor", actor="test-user"):
    return {"X-Role": role, "X-Actor": actor}


def _payload(visit_at=None):
    if visit_at is None:
        visit_at = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    return {
        "visitor_name": "Иван Иванов",
        "visitor_document": "1234 567890",
        "host_employee": "Петров Пётр",
        "visit_at": visit_at,
        "purpose": "Встреча",
    }


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "db": "ok"}


def test_create_pass_request(client):
    r = client.post("/api/v1/pass-requests", json=_payload(), headers=_headers("visitor"))
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "created"
    assert body["number"].startswith("PR-")
    assert body["visitor_name"] == "Иван Иванов"
    assert body["security_approved"] is False


def test_get_pass_request(client):
    r = client.post("/api/v1/pass-requests", json=_payload(), headers=_headers("visitor"))
    rid = r.json()["id"]
    r2 = client.get(f"/api/v1/pass-requests/{rid}")
    assert r2.status_code == 200
    assert r2.json()["id"] == rid


def test_get_not_found(client):
    r = client.get(f"/api/v1/pass-requests/{uuid4()}")
    assert r.status_code == 404
    assert r.json()["error"] == "NOT_FOUND"


def test_action_forbidden(client):
    r = client.post("/api/v1/pass-requests", json=_payload(), headers=_headers("visitor"))
    rid = r.json()["id"]
    r2 = client.post(
        f"/api/v1/pass-requests/{rid}/actions/submit",
        json={},
        headers=_headers("pass_bureau"),
    )
    assert r2.status_code == 403
    assert r2.json()["error"] == "FORBIDDEN"


def test_invalid_transition(client):
    r = client.post("/api/v1/pass-requests", json=_payload(), headers=_headers("visitor"))
    rid = r.json()["id"]
    r2 = client.post(
        f"/api/v1/pass-requests/{rid}/actions/finalize",
        json={},
        headers=_headers("system"),
    )
    assert r2.status_code == 409
    assert r2.json()["error"] == "INVALID_STATE"


def test_condition_failed(client):
    r = client.post("/api/v1/pass-requests", json=_payload(), headers=_headers("visitor"))
    rid = r.json()["id"]
    client.post(f"/api/v1/pass-requests/{rid}/actions/submit", json={}, headers=_headers("visitor"))
    r2 = client.post(
        f"/api/v1/pass-requests/{rid}/actions/finalize",
        json={},
        headers=_headers("system"),
    )
    assert r2.status_code == 422
    assert r2.json()["error"] == "CONDITION_FAILED"


def test_full_flow(client):
    r = client.post("/api/v1/pass-requests", json=_payload(), headers=_headers("visitor"))
    rid = r.json()["id"]
    client.post(f"/api/v1/pass-requests/{rid}/actions/submit", json={}, headers=_headers("visitor"))
    client.post(
        f"/api/v1/pass-requests/{rid}/actions/approve_security",
        json={},
        headers=_headers("security_service"),
    )
    client.post(
        f"/api/v1/pass-requests/{rid}/actions/confirm_host",
        json={},
        headers=_headers("host_employee"),
    )
    r2 = client.post(
        f"/api/v1/pass-requests/{rid}/actions/finalize",
        json={},
        headers=_headers("system"),
    )
    assert r2.status_code == 200
    assert r2.json()["status"] == "approved"