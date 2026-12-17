from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Barrier
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, text

from app.main import create_app
from iot_common.database.connection import DATABASE_URL, SessionLocal, engine
from iot_common.models import Incident, Room, RoomMetric, Server, ServerMetric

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


def counts():
    with SessionLocal() as db:
        return tuple(
            db.scalar(select(func.count()).select_from(model))
            for model in (Room, Server, RoomMetric, ServerMetric, Incident)
        )


def active_count():
    with SessionLocal() as db:
        return db.scalar(
            select(func.count())
            .select_from(Server)
            .where(Server.deleted_at.is_(None))
        )


def check_servers_api():
    verify_test_database()
    assert counts() == (1, 3, 0, 0, 0), "Use the clean local database"
    with SessionLocal() as db:
        assert db.get(Room, 1).incident_mode == "MANUAL"
        isolation = db.execute(text("SHOW transaction_isolation")).scalar_one()
        assert isolation == "read committed"
    assert active_count() == 3
    initial_pool = engine.pool.checkedout()
    prefix = "TEST045-" + uuid4().hex + "-"
    print("Test data prefix:", prefix, flush=True)

    def add(client, name):
        return client.post(
            "/api/servers", json={"name": prefix + name, "size": "LARGE"}
        )

    try:
        with TestClient(create_app(), headers=AUTH_HEADERS) as client:
            assert len(client.get("/api/servers").json()) == 3
            response = add(client, "history")
            assert response.status_code == 201
            server_id = response.json()["id"]
            for status in ("OFF", "OFF", "ON"):
                response = client.patch(
                    f"/api/servers/{server_id}/status", json={"status": status}
                )
                assert response.status_code == 200
                with SessionLocal() as db:
                    assert db.get(Server, server_id).status == status
            with SessionLocal.begin() as db:
                db.add(
                    ServerMetric(
                        server_id=server_id,
                        timestamp=datetime.now(timezone.utc),
                        cpu_usage=25,
                        ram_usage=40,
                        storage_usage=30,
                        operational_status="ON",
                        alert=False,
                    )
                )
            response = client.delete(f"/api/servers/{server_id}")
            assert response.status_code == 204 and not response.content
            with SessionLocal() as db:
                assert db.get(Server, server_id).deleted_at is not None
                metric_count = db.scalar(
                    select(func.count())
                    .select_from(ServerMetric)
                    .where(ServerMetric.server_id == server_id)
                )
                assert metric_count == 1
            listed_ids = {server["id"] for server in client.get("/api/servers").json()}
            assert server_id not in listed_ids
            assert client.delete(f"/api/servers/{server_id}").status_code == 404
            response = client.patch(
                f"/api/servers/{server_id}/status", json={"status": "ON"}
            )
            assert response.status_code == 404
            assert active_count() == 3
            print("CRUD, soft deletion and historical preservation checks passed")

            for i in range(8):
                assert add(client, f"fill-{i}").status_code == 201
            assert active_count() == 11

            barrier = Barrier(2, timeout=15)

            def contender(i):
                with TestClient(create_app(), headers=AUTH_HEADERS) as concurrent_client:
                    barrier.wait()
                    return add(concurrent_client, f"race-{i}").status_code

            with ThreadPoolExecutor(max_workers=2) as executor:
                results = list(executor.map(contender, (1, 2)))
            assert sorted(results) == [201, 409], results
            assert active_count() == 12
            assert add(client, "overflow").status_code == 409
            print("Concurrent capacity checks passed:", results)

            test_server = next(
                server
                for server in client.get("/api/servers").json()
                if server["name"].startswith(prefix)
            )
            target = test_server["id"]
            response = client.patch(
                f"/api/servers/{target}/status", json={"status": "OFF"}
            )
            assert response.status_code == 200
            assert add(client, "still-full").status_code == 409
            assert client.delete(f"/api/servers/{target}").status_code == 204
            assert active_count() == 11
            assert add(client, "replacement").status_code == 201
            assert active_count() == 12
            print("Stopped server capacity and slot reuse checks passed")
    finally:
        with SessionLocal.begin() as db:
            db.scalar(select(Room).where(Room.id == 1).with_for_update())
            ids = select(Server.id).where(Server.name.startswith(prefix, autoescape=True))
            db.execute(delete(ServerMetric).where(ServerMetric.server_id.in_(ids)))
            db.execute(delete(Incident).where(Incident.server_id.in_(ids)))
            db.execute(
                delete(Server).where(Server.name.startswith(prefix, autoescape=True))
            )
    assert counts() == (1, 3, 0, 0, 0)
    assert active_count() == 3
    assert engine.pool.checkedout() == initial_pool
    print("All servers API integration checks passed; test data removed")


if __name__ == "__main__":
    try:
        check_servers_api()
    finally:
        engine.dispose()
