from fastapi import FastAPI

from app.config import APP_TITLE, APP_VERSION
from app.routers.metrics import router as metrics_router
from app.routers.room import router as room_router
from app.routers.servers import router as servers_router


def create_app() -> FastAPI:
    application = FastAPI(
        title=APP_TITLE,
        version=APP_VERSION,
        description="API de gestión de una sala de servidores simulada",
    )
    application.include_router(metrics_router)
    application.include_router(room_router)
    application.include_router(servers_router)
    return application


app = create_app()
