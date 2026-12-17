from fastapi.testclient import TestClient

from app.config import APP_TITLE, APP_VERSION
from app.main import create_app


def test_openapi_metadata():
    with TestClient(create_app()) as client:
        response = client.get("/openapi.json")
        assert response.status_code == 200
        schema = response.json()
        assert schema["info"]["title"] == APP_TITLE
        assert schema["info"]["version"] == APP_VERSION
        assert "get" in schema["paths"]["/api/room"]
        assert "patch" in schema["paths"]["/api/room/mode"]
        assert "get" in schema["paths"]["/api/servers"]
        assert "post" in schema["paths"]["/api/servers"]
        assert "patch" in schema["paths"]["/api/servers/{server_id}/status"]
        assert "delete" in schema["paths"]["/api/servers/{server_id}"]
        assert "get" in schema["paths"]["/api/metrics/latest"]
        security_schemes = schema["components"]["securitySchemes"]
        assert any(
            scheme.get("type") == "http" and scheme.get("scheme") == "bearer"
            for scheme in security_schemes.values()
        )
        for path, operations in schema["paths"].items():
            if path.startswith("/api/"):
                assert all("security" in operation for operation in operations.values())


def test_swagger_ui():
    with TestClient(create_app()) as client:
        response = client.get("/docs")
        assert response.status_code == 200
        assert "text/html" in response.headers["content-type"]


def test_unknown_route_returns_404():
    with TestClient(create_app()) as client:
        assert client.get("/api/unknown").status_code == 404
