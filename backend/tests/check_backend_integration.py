"""End-to-end API/PostgreSQL/simulator check, restricted to iot_platform_test."""

import os
from datetime import datetime, timezone
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, text, update

from app.main import create_app
from iot_common.database.connection import DATABASE_URL, SessionLocal, engine
from iot_common.models import Incident, Room, RoomMetric, Server, ServerMetric
from iot_simulator.engine import SimulationEngine

TEST_DATABASE = "iot_platform_test"
ADMIN = {"Authorization": "Bearer dev-admin-token"}
VIEWER = {"Authorization": "Bearer dev-viewer-token"}


def progress(message: str) -> None:
    print(f"[INTEGRATION] {message}", flush=True)


def verify_isolation() -> None:
    progress(
        "DB configuration: "
        f"host={DATABASE_URL.host}, port={DATABASE_URL.port}, "
        f"database={DATABASE_URL.database}, user={DATABASE_URL.username}"
    )
    if DATABASE_URL.database != TEST_DATABASE:
        raise RuntimeError(f"Aborting: configured database must be {TEST_DATABASE}")
    with SessionLocal() as db:
        actual = db.scalar(text("SELECT current_database()"))
    if actual != TEST_DATABASE:
        raise RuntimeError(f"Aborting: PostgreSQL confirmed {actual!r}")
    if os.getenv("AUTH_MODE", "").strip().lower() != "mock":
        raise RuntimeError("Aborting: AUTH_MODE=mock is required for this integration")
    progress(f"Isolation and AUTH_MODE confirmed for {actual}")


def counts() -> tuple[int, ...]:
    with SessionLocal() as db:
        return tuple(
            db.scalar(select(func.count()).select_from(model))
            for model in (Room, Server, RoomMetric, ServerMetric, Incident)
        )


def verify_initial_state() -> tuple[tuple, list[tuple]]:
    observed = counts()
    if observed != (1, 3, 0, 0, 0):
        raise RuntimeError(f"Unexpected initial test DB counts: {observed}")
    with SessionLocal() as db:
        room = db.get(Room, 1)
        servers = list(db.scalars(select(Server).order_by(Server.id)))
        if room is None or room.incident_mode != "MANUAL":
            raise RuntimeError("Test room must start in MANUAL mode")
        if [server.name for server in servers] != ["SRV-01", "SRV-02", "SRV-03"]:
            raise RuntimeError("Test DB does not contain its three original servers")
        if any(server.status != "ON" or server.deleted_at is not None for server in servers):
            raise RuntimeError("Original test servers must be undeleted and ON")
        room_snapshot = (
            room.incident_mode,
            room.cooling_status,
            room.power_status,
        )
        server_snapshot = [
            (server.id, server.status, server.deleted_at) for server in servers
        ]
    progress(f"Initial state confirmed: {observed}")
    return room_snapshot, server_snapshot


def main() -> None:
    progress("01 - Verifying isolation and initial state before writes")
    verify_isolation()
    original_room, original_servers = verify_initial_state()
    pool_baseline = engine.pool.checkedout()
    fixture_server_id = None
    fixture_incident_ids: set[int] = set()
    fixture_timestamp = datetime.now(timezone.utc)
    app = create_app()

    try:
        with TestClient(app) as anonymous:
            assert anonymous.get("/health").status_code == 200
            assert anonymous.get("/api/room").status_code == 401
            assert anonymous.get("/api/room").headers.get("x-request-id")
            assert anonymous.get(
                "/api/room", headers={"Authorization": "Bearer invalid-secret"}
            ).status_code == 401

        with TestClient(app, headers=ADMIN) as admin, TestClient(
            app, headers=VIEWER
        ) as viewer:
            progress("02 - Checking read permission matrix and viewer write denial")
            read_responses = [
                viewer.get("/api/room"),
                viewer.get("/api/servers"),
                viewer.get("/api/metrics/latest"),
                viewer.get("/api/incidents"),
            ]
            assert [response.status_code for response in read_responses] == [200] * 4
            original_server_id = original_servers[0][0]
            denied = [
                viewer.patch("/api/room/mode", json={"incident_mode": "RANDOM"}),
                viewer.post(
                    "/api/servers", json={"name": "unauthorized", "size": "SMALL"}
                ),
                viewer.patch(
                    f"/api/servers/{original_server_id}/status", json={"status": "OFF"}
                ),
                viewer.delete(f"/api/servers/{original_server_id}"),
                viewer.post("/api/incidents", json={"type": "POWER_FAILURE"}),
                viewer.patch("/api/incidents/1/resolve"),
            ]
            assert [response.status_code for response in denied] == [403] * 6
            assert all(response.headers.get("x-request-id") for response in denied)
            assert counts() == (1, 3, 0, 0, 0)

            progress("03 - Exercising room and server APIs")
            assert admin.get("/api/room").json()["incident_mode"] == "MANUAL"
            changed_room = admin.patch(
                "/api/room/mode", json={"incident_mode": "RANDOM"}
            )
            assert changed_room.status_code == 200
            assert admin.patch(
                "/api/room/mode", json={"incident_mode": "MANUAL"}
            ).status_code == 200
            assert len(admin.get("/api/servers").json()) == 3
            server_response = admin.post(
                "/api/servers",
                json={"name": f"INTEGRATION-{uuid4().hex}", "size": "SMALL"},
            )
            assert server_response.status_code == 201, server_response.text
            fixture_server_id = server_response.json()["id"]
            assert admin.patch(
                f"/api/servers/{fixture_server_id}/status", json={"status": "OFF"}
            ).json()["status"] == "OFF"
            assert admin.patch(
                f"/api/servers/{fixture_server_id}/status", json={"status": "ON"}
            ).json()["status"] == "ON"

            progress("04 - Creating API incident and verifying conflict/resolution")
            incident_response = admin.post(
                "/api/incidents",
                json={"type": "SERVER_DOWN", "server_id": fixture_server_id},
            )
            assert incident_response.status_code == 201, incident_response.text
            incident = incident_response.json()
            fixture_incident_ids.add(incident["id"])
            assert incident["origin"] == "MANUAL"
            assert incident["status"] == "ACTIVE"
            assert incident["server_id"] == fixture_server_id
            assert incident["expires_at"] and incident["created_at"]
            duplicate = admin.post(
                "/api/incidents",
                json={"type": "SERVER_DOWN", "server_id": fixture_server_id},
            )
            assert duplicate.status_code == 409
            with SessionLocal() as db:
                stored = db.get(Incident, incident["id"])
                assert stored is not None
                assert (stored.expires_at - stored.created_at).total_seconds() == 300

            progress("05 - Running one real simulator engine cycle in-process")
            cycle = SimulationEngine().run_cycle(fixture_timestamp)
            assert cycle.server_count == 4
            assert cycle.resolved_incidents == 0
            metric_response = admin.get("/api/metrics/latest")
            assert metric_response.status_code == 200
            metrics = metric_response.json()
            test_server_metrics = next(
                entry["metrics"]
                for entry in metrics["servers"]
                if entry["server_id"] == fixture_server_id
            )
            assert test_server_metrics["operational_status"] == "OFF"
            assert test_server_metrics["alert"] is True
            assert metrics["room"] is not None
            with SessionLocal() as db:
                room_metric_ids = list(
                    db.scalars(
                        select(RoomMetric.id).where(
                            RoomMetric.timestamp == fixture_timestamp
                        )
                    )
                )
                server_metric_ids = list(
                    db.scalars(
                        select(ServerMetric.id).where(
                            ServerMetric.timestamp == fixture_timestamp
                        )
                    )
                )
            assert len(room_metric_ids) == 1
            assert len(server_metric_ids) == 4

            progress("06 - Checking manual resolution and soft deletion")
            resolved = admin.patch(f"/api/incidents/{incident['id']}/resolve")
            assert resolved.status_code == 200
            assert resolved.json()["status"] == "RESOLVED"
            assert resolved.json()["resolution_type"] == "MANUAL"
            resolved_at = resolved.json()["resolved_at"]
            repeated = admin.patch(f"/api/incidents/{incident['id']}/resolve")
            assert repeated.status_code == 200
            assert repeated.json()["resolved_at"] == resolved_at
            assert any(
                item["id"] == incident["id"] and item["status"] == "RESOLVED"
                for item in admin.get("/api/incidents").json()
            )
            assert admin.delete(f"/api/servers/{fixture_server_id}").status_code == 204
            assert fixture_server_id not in {
                item["id"] for item in admin.get("/api/servers").json()
            }
            assert fixture_server_id not in {
                item["server_id"] for item in admin.get("/api/metrics/latest").json()["servers"]
            }
            with SessionLocal() as db:
                assert db.scalar(
                    select(func.count()).select_from(ServerMetric).where(
                        ServerMetric.server_id == fixture_server_id
                    )
                ) == 1

            assert engine.pool.checkedout() == pool_baseline
            progress("Integral API/PostgreSQL/simulator flow passed")
    finally:
        app.dependency_overrides.clear()
        with SessionLocal.begin() as db:
            db.execute(delete(Incident).where(Incident.id.in_(fixture_incident_ids)))
            db.execute(
                delete(ServerMetric).where(ServerMetric.timestamp == fixture_timestamp)
            )
            db.execute(delete(RoomMetric).where(RoomMetric.timestamp == fixture_timestamp))
            if fixture_server_id is not None:
                db.execute(
                    delete(Server).where(Server.id == fixture_server_id)
                )
            db.execute(
                update(Room)
                .where(Room.id == 1)
                .values(
                    incident_mode=original_room[0],
                    cooling_status=original_room[1],
                    power_status=original_room[2],
                )
            )
        engine.dispose()

    final_counts = counts()
    if final_counts != (1, 3, 0, 0, 0):
        raise AssertionError(f"Test DB was not restored: {final_counts}")
    with SessionLocal() as db:
        room = db.get(Room, 1)
        servers = list(db.scalars(select(Server).order_by(Server.id)))
    assert room.incident_mode == original_room[0]
    assert room.cooling_status == original_room[1]
    assert room.power_status == original_room[2]
    assert [(s.id, s.status, s.deleted_at) for s in servers] == original_servers
    assert engine.pool.checkedout() == 0
    progress(f"Cleanup verified; final counts={final_counts}; pool returned to zero")


if __name__ == "__main__":
    main()
