from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.dependencies import DbSession, get_db
from iot_common.database.connection import engine


def check_db_sessions():
    assert engine.url.host == "127.0.0.1", "Use local IPv4 for this test"
    assert engine.url.database == "iot_platform", "Use the local test database"
    initial_checked_out = engine.pool.checkedout()
    test_app = FastAPI()

    @test_app.get("/test/database")
    def read_database(db: DbSession):
        return {
            "database": db.execute(text("SELECT current_database()"))
            .scalar_one(),
            "room_count": db.execute(text("SELECT COUNT(*) FROM room"))
            .scalar_one(),
        }

    with TestClient(test_app) as client:
        for _ in range(3):
            response = client.get("/test/database")
            assert response.status_code == 200
            assert response.json() == {"database": "iot_platform", "room_count": 1}
            assert engine.pool.checkedout() == initial_checked_out

    print("Database dependency and connection release checks passed")

    dependency = get_db()
    db = next(dependency)
    try:
        backend_pid = db.execute(text("SELECT pg_backend_pid()"))
        backend_pid = backend_pid.scalar_one()
        db.execute(text("CREATE TEMP TABLE iot_042_rollback_probe (id integer)"))
        db.execute(text("INSERT INTO iot_042_rollback_probe VALUES (1)"))
        assert db.execute(
            text("SELECT COUNT(*) FROM iot_042_rollback_probe")
        ).scalar_one() == 1
    finally:
        try:
            dependency.throw(RuntimeError("intentional rollback probe"))
        except RuntimeError as exc:
            assert str(exc) == "intentional rollback probe"
        finally:
            dependency.close()

    assert engine.pool.checkedout() == initial_checked_out
    with engine.connect() as conn:
        assert conn.execute(text("SELECT pg_backend_pid()")).scalar_one() == backend_pid
        assert conn.execute(
            text("SELECT to_regclass('pg_temp.iot_042_rollback_probe')")
        ).scalar_one() is None

    assert engine.pool.checkedout() == initial_checked_out
    print("Rollback and pool checks passed")
    print("All database session checks passed")


if __name__ == "__main__":
    try:
        check_db_sessions()
    finally:
        engine.dispose()
