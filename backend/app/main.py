"""FastAPI application entrypoint for Kisan Saathi."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from api.admin import router as admin_router
from api.auth import router as auth_router
from api.complaints import router as complaints_router
from api.voice_ws import router as voice_router
from api.webcall import router as webcall_router
from api.whatsapp import router as whatsapp_router
from app.config import settings
from app.db import check_db_health
from app.security import MaxRequestBodyMiddleware, install_pii_log_filter
from app.storage import check_storage_health

install_pii_log_filter()

app = FastAPI(
    title=settings.APP_NAME,
    version="0.1.0",
    description="Multilingual, voice-first AI farmer grievance assistant.",
)

allowed_origins = [
    o.strip() for o in settings.CORS_ALLOWED_ORIGINS.split(",") if o.strip() and o.strip() != "*"
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)
app.add_middleware(MaxRequestBodyMiddleware, max_bytes=settings.MAX_REQUEST_BODY_BYTES)
app.include_router(whatsapp_router)
app.include_router(voice_router)
app.include_router(webcall_router)
app.include_router(complaints_router)
app.include_router(auth_router)
app.include_router(admin_router)


@app.get("/health")
def health() -> JSONResponse:
    """Return service, database, and object storage health status."""
    db_status = check_db_health()
    storage_status = check_storage_health()
    overall = "ok" if (db_status == "ok" and storage_status == "ok") else "degraded"
    status_code = 200 if overall == "ok" else 503
    return JSONResponse(
        status_code=status_code,
        content={
            "status": overall,
            "db": db_status,
            "storage": storage_status,
        },
    )


def _mount_admin_ui() -> None:
    """Serve built React admin-ui/dist from backend when present."""
    dist_dir = Path(__file__).resolve().parents[2] / "admin-ui" / "dist"
    if not dist_dir.exists():
        return
    assets_dir = dist_dir / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="admin-assets")

    @app.get("/", include_in_schema=False)
    @app.get("/admin", include_in_schema=False)
    @app.get("/track", include_in_schema=False)
    def serve_admin_index() -> FileResponse:
        return FileResponse(str(dist_dir / "index.html"))

    @app.get("/call.html", include_in_schema=False)
    def serve_call_html() -> FileResponse:
        call_file = dist_dir / "call.html"
        if call_file.exists():
            return FileResponse(str(call_file))
        return FileResponse(str(dist_dir.parent / "public" / "call.html"))


_mount_admin_ui()
