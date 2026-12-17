from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from unittest.mock import MagicMock

import app.auth as auth
from app.dependencies import get_db
from app.main import create_app


def make_test_app():
    db = MagicMock()
    db.get.return_value = SimpleNamespace(
        id=1,
        name="Data Center 01",
        incident_mode="MANUAL",
        cooling_status=True,
        power_status=True,
    )
    db.scalars.return_value = []
    db.execute.return_value.all.return_value = [(1, None, None)]
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db
    return app, db


@pytest.mark.parametrize("token", [None, "dev-admin-token", "wrong-token"])
def test_missing_auth_mode_fails_closed(monkeypatch, token):
    monkeypatch.delenv("AUTH_MODE", raising=False)
    app, db = make_test_app()
    headers = {} if token is None else {"Authorization": f"Bearer {token}"}
    with TestClient(app, headers=headers) as client:
        response = client.get("/api/servers")
    assert response.status_code == 401
    db.add.assert_not_called()
    db.commit.assert_not_called()


def test_mock_mode_rejects_invalid_bearer_without_echoing_it(monkeypatch):
    monkeypatch.setenv("AUTH_MODE", "mock")
    app, _ = make_test_app()
    secret_like_value = "not-a-real-local-token"
    with TestClient(
        app, headers={"Authorization": f"Bearer {secret_like_value}"}
    ) as client:
        response = client.get("/api/servers")
    assert response.status_code == 401
    assert secret_like_value not in response.text


@pytest.mark.parametrize("token", ["dev-admin-token", "dev-viewer-token"])
def test_admin_and_viewer_can_read_all_resources(monkeypatch, token):
    monkeypatch.setenv("AUTH_MODE", "mock")
    app, _ = make_test_app()
    headers = {"Authorization": f"Bearer {token}"}
    with TestClient(app, headers=headers) as client:
        responses = [
            client.get("/api/room"),
            client.get("/api/servers"),
            client.get("/api/metrics/latest"),
            client.get("/api/incidents"),
        ]
    assert [response.status_code for response in responses] == [200, 200, 200, 200]


def test_viewer_is_forbidden_from_every_write_and_writes_nothing(monkeypatch):
    monkeypatch.setenv("AUTH_MODE", "mock")
    app, db = make_test_app()
    headers = {"Authorization": "Bearer dev-viewer-token"}
    with TestClient(app, headers=headers) as client:
        responses = [
            client.patch("/api/room/mode", json={"incident_mode": "RANDOM"}),
            client.post("/api/servers", json={"name": "SRV-X", "size": "SMALL"}),
            client.patch("/api/servers/1/status", json={"status": "OFF"}),
            client.delete("/api/servers/1"),
            client.post("/api/incidents", json={"type": "POWER_FAILURE"}),
            client.patch("/api/incidents/1/resolve"),
        ]
    assert [response.status_code for response in responses] == [403] * 6
    for method in (db.add, db.delete, db.flush, db.commit, db.scalar, db.get, db.execute):
        method.assert_not_called()


def test_unknown_role_is_forbidden(monkeypatch):
    monkeypatch.setenv("AUTH_MODE", "mock")

    class UnknownRoleProvider:
        def authenticate(self, token):
            return auth.AuthenticatedUser(sub="test-user", role="operator")

    monkeypatch.setattr(auth, "_mock_provider", UnknownRoleProvider())
    app, _ = make_test_app()
    with TestClient(app, headers={"Authorization": "Bearer any-mock-token"}) as client:
        response = client.get("/api/room")
    assert response.status_code == 403


def test_identity_without_subject_is_unauthorized(monkeypatch):
    monkeypatch.setenv("AUTH_MODE", "mock")

    class MissingSubjectProvider:
        def authenticate(self, token):
            return auth.AuthenticatedUser(sub="", role="admin")

    monkeypatch.setattr(auth, "_mock_provider", MissingSubjectProvider())
    app, _ = make_test_app()
    with TestClient(app, headers={"Authorization": "Bearer any-mock-token"}) as client:
        response = client.get("/api/servers")
    assert response.status_code == 401


@pytest.mark.parametrize("mode", ["cognito", "unknown", ""])
def test_unavailable_or_invalid_auth_mode_is_safe(monkeypatch, mode):
    monkeypatch.setenv("AUTH_MODE", mode)
    app, db = make_test_app()
    with TestClient(app, headers={"Authorization": "Bearer dev-admin-token"}) as client:
        response = client.post("/api/incidents", json={"type": "POWER_FAILURE"})
    assert response.status_code == 503
    db.add.assert_not_called()
    db.commit.assert_not_called()


def test_mock_token_cannot_authenticate_outside_mock_mode(monkeypatch):
    monkeypatch.setenv("AUTH_MODE", "cognito")
    app, db = make_test_app()
    with TestClient(app, headers={"Authorization": "Bearer dev-admin-token"}) as client:
        response = client.get("/api/servers")
    assert response.status_code == 503
    db.scalars.assert_not_called()
