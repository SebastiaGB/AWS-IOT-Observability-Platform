from datetime import datetime, timedelta, timezone
from threading import Barrier
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, text, update

from app.main import create_app
from iot_common.database.connection import DATABASE_URL, SessionLocal, engine
from iot_common.incident_types import IncidentType
from iot_common.models import Incident, Room, RoomMetric, Server, ServerMetric
from iot_simulator.incident_manager import (
    generate_random_incident,
    get_active_incidents,
    group_active_incidents,
    resolve_expired_incidents,
)

TEST_DATABASE = "iot_platform_test"
INITIAL_SERVER_NAMES = ("SRV-01", "SRV-02", "SRV-03")
AUTH_HEADERS = {"Authorization": "Bearer dev-admin-token"}
VIEWER_HEADERS = {"Authorization": "Bearer dev-viewer-token"}


def progress(message):
    print(f"[INTEGRATION] {message}", flush=True)


def verify_test_database():
    progress(
        "Conexión configurada: "
        f"host={DATABASE_URL.host}, puerto={DATABASE_URL.port}, "
        f"base={DATABASE_URL.database}, usuario={DATABASE_URL.username}"
    )
    if DATABASE_URL.database != TEST_DATABASE:
        raise RuntimeError(
            f"Integración abortada: SQLAlchemy debe apuntar a {TEST_DATABASE}"
        )
    with SessionLocal() as db:
        actual_database = db.scalar(text("SELECT current_database()"))
    if actual_database != TEST_DATABASE:
        raise RuntimeError(
            f"Integración abortada: PostgreSQL confirmó {actual_database!r}, "
            f"se esperaba {TEST_DATABASE}"
        )
    progress(f"Aislamiento confirmado en {TEST_DATABASE}")


def table_counts():
    with SessionLocal() as db:
        return tuple(
            db.scalar(select(func.count()).select_from(model))
            for model in (Room, Server, RoomMetric, ServerMetric, Incident)
        )


def verify_initial_state():
    counts = table_counts()
    if counts != (1, 3, 0, 0, 0):
        raise RuntimeError(f"Estado inicial inesperado en test DB: {counts}")
    with SessionLocal() as db:
        room = db.get(Room, 1)
        servers = list(db.scalars(select(Server).order_by(Server.id)))
        if room is None or room.incident_mode != "MANUAL":
            raise RuntimeError("La sala de pruebas no está en modo MANUAL")
        if tuple(server.name for server in servers) != INITIAL_SERVER_NAMES:
            raise RuntimeError("Los servidores de pruebas no son los iniciales")
        if any(server.status != "ON" or server.deleted_at is not None for server in servers):
            raise RuntimeError("Los servidores iniciales deben estar activos y ON")
        room_mode = room.incident_mode
        server_snapshot = [(server.id, server.status, server.deleted_at) for server in servers]
    progress(f"Estado inicial confirmado: counts={counts}, mode={room_mode}")
    return room_mode, server_snapshot


def parse_datetime(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def main():
    progress("01 - Iniciando integración de incidencias")
    verify_test_database()
    original_room_mode, original_servers = verify_initial_state()
    pool_baseline = engine.pool.checkedout()
    fixture_ids = []
    app = create_app()

    def post_incident(client, payload):
        response = client.post("/api/incidents", json=payload)
        if response.status_code == 201:
            fixture_ids.append(response.json()["id"])
        return response

    try:
        progress("02 - Consultando listado inicial vacío")
        with TestClient(app, headers=AUTH_HEADERS) as client:
            response = client.get("/api/incidents")
            assert response.status_code == 200 and response.json() == []

            progress("02a - Verificando autenticación y permisos de viewer")
            with TestClient(app) as anonymous_client:
                assert anonymous_client.get("/api/incidents").status_code == 401
            with TestClient(app, headers=VIEWER_HEADERS) as viewer_client:
                assert viewer_client.get("/api/incidents").status_code == 200
                assert viewer_client.post(
                    "/api/incidents", json={"type": "POWER_FAILURE"}
                ).status_code == 403
            assert table_counts() == (1, 3, 0, 0, 0)

            progress("03 - Validando tipos y destinos inválidos")
            assert client.post("/api/incidents", json={"type": "UNKNOWN"}).status_code == 422
            assert client.post("/api/incidents", json={"type": "CPU_OVERLOAD"}).status_code == 422
            assert client.post(
                "/api/incidents", json={"type": "POWER_FAILURE", "server_id": 1}
            ).status_code == 422
            assert client.post(
                "/api/incidents", json={"type": "CPU_OVERLOAD", "server_id": 9999}
            ).status_code == 404

            progress("04 - Creando incidencia manual de sala en modo MANUAL")
            room_response = post_incident(client, {"type": "POWER_FAILURE"})
            assert room_response.status_code == 201, room_response.text
            room_incident = room_response.json()
            assert room_incident["origin"] == "MANUAL"
            assert room_incident["status"] == "ACTIVE"
            assert room_incident["server_id"] is None
            assert parse_datetime(room_incident["expires_at"]) - parse_datetime(
                room_incident["created_at"]
            ) == timedelta(minutes=5)
            room_id = room_incident["id"]
            assert post_incident(client, {"type": "POWER_FAILURE"}).status_code == 409

            progress("05 - Resolviendo y repitiendo resolución idempotente")
            resolved_response = client.patch(f"/api/incidents/{room_id}/resolve")
            assert resolved_response.status_code == 200
            resolved_at = resolved_response.json()["resolved_at"]
            assert resolved_response.json()["resolution_type"] == "MANUAL"
            repeated = client.patch(f"/api/incidents/{room_id}/resolve")
            assert repeated.status_code == 200
            assert repeated.json()["resolved_at"] == resolved_at

            progress("06 - Comprobando incidencia inexistente")
            assert client.patch("/api/incidents/999999/resolve").status_code == 404

            progress("07 - Cambiando la sala a RANDOM y creando incidencia manual")
            mode_response = client.patch("/api/room/mode", json={"incident_mode": "RANDOM"})
            assert mode_response.status_code == 200
            server_response = post_incident(
                client, {"type": "CPU_OVERLOAD", "server_id": 1}
            )
            assert server_response.status_code == 201, server_response.text
            server_incident = server_response.json()
            assert server_incident["origin"] == "MANUAL"
            assert server_incident["server_id"] == 1
            assert parse_datetime(server_incident["expires_at"]) - parse_datetime(
                server_incident["created_at"]
            ) == timedelta(minutes=5)

            progress("08 - Validando exclusión de duplicados bajo concurrencia")
            barrier = Barrier(2, timeout=15)

            def contender():
                with TestClient(create_app(), headers=AUTH_HEADERS) as concurrent_client:
                    barrier.wait()
                    response = concurrent_client.post(
                        "/api/incidents",
                        json={"type": "RAM_OVERLOAD", "server_id": 3},
                    )
                    if response.status_code == 201:
                        fixture_ids.append(response.json()["id"])
                    return response.status_code

            with ThreadPoolExecutor(max_workers=2) as executor:
                results = list(executor.map(lambda _: contender(), range(2)))
            assert sorted(results) == [201, 409], results

            progress("09 - Comprobando interoperabilidad con el gestor del simulador")
            now = datetime.now(timezone.utc)
            with SessionLocal.begin() as db:
                active = get_active_incidents(db)
                room_types, server_types = group_active_incidents(active)
                assert IncidentType.POWER_FAILURE not in room_types
                assert IncidentType.CPU_OVERLOAD in server_types[1]
                generated = generate_random_incident(db, now)
                assert generated is not None
                fixture_ids.append(generated.id)
                assert (generated.type, generated.server_id) != (
                    server_incident["type"], server_incident["server_id"]
                )
                random_duration = (generated.expires_at - generated.created_at).total_seconds()
                assert 120 <= random_duration <= 300
                progress(
                    f"Simulador creó incidente compatible id={generated.id}, "
                    f"type={generated.type}, server_id={generated.server_id}"
                )

            progress("10 - Verificando consulta ordenada con activas y resueltas")
            listed = client.get("/api/incidents")
            assert listed.status_code == 200
            assert {item["id"] for item in listed.json()} == set(fixture_ids)
            assert all("_sa_instance_state" not in item for item in listed.json())

            progress("11 - Verificando resolución automática de expires_at por simulador")
            with SessionLocal.begin() as db:
                resolved_count = resolve_expired_incidents(
                    db, now + timedelta(minutes=6)
                )
                assert resolved_count == len(fixture_ids) - 1
            with SessionLocal() as db:
                auto_resolved = db.get(Incident, server_incident["id"])
                assert auto_resolved.status == "RESOLVED"
                assert auto_resolved.resolution_type == "AUTOMATIC"

            progress("12 - Restaurando modo y limpiando solo fixtures por ID")
            with SessionLocal.begin() as db:
                db.execute(
                    update(Room)
                    .where(Room.id == 1)
                    .values(incident_mode=original_room_mode)
                )
                db.execute(delete(Incident).where(Incident.id.in_(fixture_ids)))
            assert engine.pool.checkedout() == pool_baseline
            with SessionLocal() as db:
                current_servers = list(db.scalars(select(Server).order_by(Server.id)))
                current_mode = db.get(Room, 1).incident_mode
            assert current_mode == original_room_mode
            assert [
                (server.id, server.status, server.deleted_at)
                for server in current_servers
            ] == original_servers
            assert table_counts() == (1, 3, 0, 0, 0)
            assert engine.pool.checkedout() == pool_baseline
            progress("13 - Integración completada; estado inicial restaurado")
            print("Integración de incidencias: OK")
    finally:
        app.dependency_overrides.clear()
        if fixture_ids:
            with SessionLocal.begin() as db:
                db.execute(
                    update(Room)
                    .where(Room.id == 1)
                    .values(incident_mode=original_room_mode)
                )
                db.execute(delete(Incident).where(Incident.id.in_(fixture_ids)))
        engine.dispose()


if __name__ == "__main__":
    main()
