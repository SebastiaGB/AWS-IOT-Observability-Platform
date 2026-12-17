from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, text, update

from app.dependencies import get_db
from app.main import create_app
from iot_common.database.connection import DATABASE_URL, SessionLocal, engine
from iot_common.models import Incident, Room, RoomMetric, Server, ServerMetric

TEST_DATABASE = "iot_platform_test"
AUTH_HEADERS = {"Authorization": "Bearer dev-admin-token"}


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


def counts():
    progress("Consultando recuentos de tablas")
    with SessionLocal() as db:
        result = tuple(
            db.scalar(select(func.count()).select_from(model))
            for model in (Room, Server, RoomMetric, ServerMetric, Incident)
        )
    progress(f"Recuentos obtenidos: {result}")
    return result


def room_metric(timestamp, alert=False):
    return RoomMetric(
        room_id=1,
        timestamp=timestamp,
        temperature=23,
        humidity=45,
        power_consumption=600,
        active_servers=3,
        cooling_status=False,
        power_status=True,
        alert=alert,
    )


def server_metric(server_id, timestamp, alert=False, cpu=25, status="ON"):
    return ServerMetric(
        server_id=server_id,
        timestamp=timestamp,
        cpu_usage=cpu,
        ram_usage=0,
        storage_usage=30,
        operational_status=status,
        alert=alert,
    )


def main():
    progress("01 - Iniciando integración")
    verify_test_database()
    progress("Comprobando estado inicial de tablas")
    assert counts() == (1, 3, 0, 0, 0)
    progress("Midiendo conexiones ocupadas del pool")
    baseline = engine.pool.checkedout()
    progress(f"Pool inicial: {baseline}; creando aplicación FastAPI")
    app = create_app()
    progress("03 - Comprobando petición inicial GET /api/metrics/latest")
    with TestClient(app, headers=AUTH_HEADERS) as client:
        progress("Enviando petición HTTP inicial")
        response = client.get("/api/metrics/latest")
        progress(f"Petición inicial recibida: HTTP {response.status_code}")
        assert response.status_code == 200
        empty = response.json()
        progress("Respuesta inicial decodificada; validando métricas vacías")
        assert empty["room"] is None and empty["alert"] is None
        assert len(empty["servers"]) == 3
        assert all(server["metrics"] is None for server in empty["servers"])
    progress("Petición inicial y TestClient finalizados")
    assert engine.pool.checkedout() == baseline
    progress("Pool volvió al nivel inicial")

    progress("Preparando IDs de servidores originales")
    with SessionLocal() as db:
        ids = list(db.scalars(select(Server.id).order_by(Server.id)))
    progress(f"IDs originales obtenidos: {ids}")
    now = datetime.now(timezone.utc)
    old = now - timedelta(seconds=10)
    fixture_ids = {"room": [], "server": []}

    def override_get_db():
        with SessionLocal() as request_db:
            yield request_db

    app.dependency_overrides[get_db] = override_get_db
    try:
        progress("Insertando y confirmando fixtures de integración")
        with SessionLocal.begin() as db:
            fixtures = [
                room_metric(old, True),
                room_metric(now),
                server_metric(ids[0], old, True, 90),
                server_metric(ids[0], now),
                server_metric(ids[1], now, status="OFF", cpu=0),
            ]
            db.add_all(fixtures)
            db.flush()
            fixture_ids["room"].extend(
                metric.id for metric in fixtures if isinstance(metric, RoomMetric)
            )
            fixture_ids["server"].extend(
                metric.id for metric in fixtures if isinstance(metric, ServerMetric)
            )
        progress(f"Fixtures creadas: {fixture_ids}")

        progress("Abriendo TestClient para consultas con métricas")
        with TestClient(app, headers=AUTH_HEADERS) as client:

            def latest():
                progress("Enviando GET /api/metrics/latest con fixtures")
                response = client.get("/api/metrics/latest")
                progress(f"Respuesta HTTP recibida: {response.status_code}")
                assert response.status_code == 200, response.text
                return response.json()

            progress("04 - Leyendo últimas métricas por entidad")
            result = latest()
            progress("05 - Validando métricas iniciales y alertas")
            assert result["room"]["alert"] is False
            assert result["servers"][0]["metrics"]["cpu_usage"] == 25
            assert result["servers"][1]["metrics"]["operational_status"] == "OFF"
            assert result["servers"][2]["metrics"] is None
            assert result["alert"] is None

            progress("Insertando métrica para el tercer servidor")
            with SessionLocal.begin() as db:
                metric = server_metric(ids[2], now)
                db.add(metric)
                db.flush()
                fixture_ids["server"].append(metric.id)
            progress("Consultando agregado de alertas sin alertas activas")
            assert latest()["alert"] is False

            progress("Insertando métrica con alerta para el primer servidor")
            with SessionLocal.begin() as db:
                metric = server_metric(ids[0], now + timedelta(seconds=10), True, 95)
                db.add(metric)
                db.flush()
                fixture_ids["server"].append(metric.id)
            progress("Consultando agregado de alertas activas")
            assert latest()["alert"] is True

            progress("Marcando primer servidor como eliminado lógicamente")
            with SessionLocal.begin() as db:
                db.get(Server, ids[0]).deleted_at = now
            progress("Consultando respuesta sin el primer servidor")
            result = latest()
            assert [server["server_id"] for server in result["servers"]] == ids[1:]
            assert result["alert"] is False
            progress("Verificando que el histórico del servidor sigue almacenado")
            with SessionLocal() as db:
                history_count = db.scalar(
                    select(func.count())
                    .select_from(ServerMetric)
                    .where(ServerMetric.server_id == ids[0])
                )
                assert history_count == 3

            progress("Marcando los demás servidores como eliminados lógicamente")
            with SessionLocal.begin() as db:
                for server_id in ids[1:]:
                    db.get(Server, server_id).deleted_at = now
            progress("Consultando respuesta sin servidores activos")
            result = latest()
            assert result["servers"] == [] and result["alert"] is False
    finally:
        progress("06 - Limpiando métricas de prueba por sus IDs")
        app.dependency_overrides.clear()
        progress("Restaurando deleted_at de los servidores originales")
        with SessionLocal.begin() as db:
            db.execute(delete(RoomMetric).where(RoomMetric.id.in_(fixture_ids["room"])))
            db.execute(delete(ServerMetric).where(ServerMetric.id.in_(fixture_ids["server"])))
            db.execute(update(Server).where(Server.id.in_(ids)).values(deleted_at=None))
        progress("Fixtures eliminadas y servidores restaurados")

    progress("07 - Verificando estado final de tablas")
    assert counts() == (1, 3, 0, 0, 0)
    progress("Verificando que las sesiones se liberaron")
    with TestClient(app, headers=AUTH_HEADERS) as client:
        progress("Comprobando otra vez el endpoint sin métricas")
        assert client.get("/api/metrics/latest").json() == empty
    assert engine.pool.checkedout() == baseline
    progress("08 - Integración finalizada correctamente")
    print("Integración de métricas y restauración: OK")


if __name__ == "__main__":
    main()
