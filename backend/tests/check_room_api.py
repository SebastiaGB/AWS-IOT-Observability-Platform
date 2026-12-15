from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.main import create_app
from iot_common.database.connection import SessionLocal, engine
from iot_common.models import Room


def snapshot():
    with SessionLocal() as db:
        room = db.get(Room, 1)
        assert room is not None
        return (room.incident_mode, room.cooling_status, room.power_status)


def check_room_api():
    assert engine.url.host == "127.0.0.1"
    assert engine.url.database == "iot_platform"
    original = snapshot()
    assert original[0] == "MANUAL", "Use the initial local test state"
    initial_pool = engine.pool.checkedout()
    try:
        with TestClient(create_app()) as client:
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
