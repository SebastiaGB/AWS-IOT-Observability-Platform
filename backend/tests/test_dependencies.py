from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.dependencies import DbSession, get_db


def make_session_factory():
    session = MagicMock(spec=Session)
    factory = MagicMock()
    factory.return_value.__enter__.return_value = session
    factory.return_value.__exit__.return_value = False
    return factory, session


def test_session_lifecycle():
    factory, session = make_session_factory()
    with patch("app.dependencies.SessionLocal", factory):
        dependency = get_db()
        assert next(dependency) is session
        with pytest.raises(StopIteration):
            next(dependency)

    factory.assert_called_once_with()
    factory.return_value.__exit__.assert_called_once()
    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_session_rolls_back_on_error():
    factory, session = make_session_factory()
    with patch("app.dependencies.SessionLocal", factory):
        dependency = get_db()
        assert next(dependency) is session
        with pytest.raises(RuntimeError, match="test error"):
            dependency.throw(RuntimeError("test error"))

    session.rollback.assert_called_once_with()
    session.commit.assert_not_called()
    factory.return_value.__exit__.assert_called_once()


def test_fastapi_injects_one_session_per_request():
    factory, session = make_session_factory()
    test_app = FastAPI()

    @test_app.get("/test")
    def read_test(first: DbSession, second: DbSession):
        return {"same_session": first is second}

    with patch("app.dependencies.SessionLocal", factory):
        with TestClient(test_app) as client:
            for _ in range(2):
                response = client.get("/test")
                assert response.status_code == 200
                assert response.json() == {"same_session": True}

    assert factory.call_count == 2
    assert factory.return_value.__exit__.call_count == 2
    session.commit.assert_not_called()
