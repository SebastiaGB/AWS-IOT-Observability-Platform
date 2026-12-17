from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.main import create_app
from iot_common.database.connection import DATABASE_URL, SessionLocal, engine
from iot_common.models import Room

AUTH_HEADERS = {"Authorization": "Bearer dev-admin-token"}
TEST_DATABASE = "iot_platform_test"


def verify_test_database():
    print(
        f"DB config host={DATABASE_URL.host}, port={DATABASE_URL.port}, "
        f"database={DATABASE_URL.database}, user={DATABASE_URL.username}",
        flush=True,
    )
    if DATABASE_URL.database != TEST_DATABASE:
        raise RuntimeError(f"Aborting: expected {TEST_DATABASE}")
    with SessionLocal() as db:
        actual = db.scalar(text("SELECT current_database()"))
    if actual != TEST_DATABASE:
        raise RuntimeError(f"Aborting: PostgreSQL confirmed {actual!r}")
    print(f"Database isolation confirmed: {actual}", flush=True)


def snapshot():
    with SessionLocal() as db:
        room = db.get(Room, 1)
        assert room is not None
        return (room.incident_mode, room.cooling_status, room.power_status)


def check_room_api():
    verify_test_database()
    original = snapshot()
    assert original[0] == "MANUAL", "Use the initial local test state"
    initial_pool = engine.pool.checkedout()
    try:
        with TestClient(create_app(), headers=AUTH_HEADERS) as client:
            assert client.get("/api/room").json()["incident_mode"] == original[0]
            for mode in ("RANDOM", "RANDOM", "MANUAL"):
                response = client.patch(
                    "/api/room/mode", json={"incident_mode": mode}
                )
                assert response.status_code == 200
                assert response.json()["incident_mode"] == mode
                assert snapshot() == (mode, original[1], original[2])
                assert engine.pool.checkedout() == initial_pool
            response = client.patch(
                "/api/room/mode", json={"incident_mode": "INVALID"}
            )
            assert response.status_code == 422
            assert snapshot() == original
        print("Room API persistence and pool checks passed")

        with SessionLocal() as first, SessionLocal() as second:
            first.scalar(select(Room).where(Room.id == 1).with_for_update())
            second.execute(text("SET LOCAL lock_timeout = '300ms'"))
            from sqlalchemy.exc import OperationalError

            try:
                second.scalar(select(Room).where(Room.id == 1).with_for_update())
            except OperationalError as exc:
                assert getattr(exc.orig, "sqlstate", None) == "55P03"
                second.rollback()
            else:
                raise AssertionError("Expected room row lock conflict")
            finally:
                first.rollback()
        print("Room row lock contention checks passed")
    finally:
        with SessionLocal.begin() as db:
            room = db.scalar(select(Room).where(Room.id == 1).with_for_update())
            room.incident_mode = original[0]
    assert snapshot() == original
    assert engine.pool.checkedout() == initial_pool
    print("All room API integration checks passed; original mode restored")


if __name__ == "__main__":
    try:
        check_room_api()
    finally:
        engine.dispose()
