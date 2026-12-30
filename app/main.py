"""FastAPI application entrypoint serving both API endpoints and static frontend."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api import jobs, templates, upload, validation
from app.config import PROJECT_ROOT, Settings, get_settings
from app.services.reference_loader import (
    ReferenceTemplateError,
    load_template_registry,
)
from app.storage.database import JobDatabase
from app.storage.file_storage import FileStorage


logger = logging.getLogger(__name__)


def create_app(settings_override: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = settings_override or get_settings()

    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = settings
        app.state.storage = FileStorage(
            upload_dir=settings.resolved_upload_dir,
            reports_dir=settings.resolved_reports_dir,
            retention_days=settings.retention_days,
        )
        app.state.db = JobDatabase(settings.resolved_database_path)
        app.state.storage.cleanup_expired_files()

        try:
            ref_path = settings.resolved_template_path
            registry, default_id = load_template_registry(
                reference_dir=ref_path.parent,
                default_template_path=ref_path,
            )
            app.state.template_registry = registry
            app.state.default_template_id = default_id
            app.state.template = registry[default_id]
            app.state.template_error = None
            logger.info(
                "Loaded %d reference template(s): %s (default: %s).",
                len(registry),
                sorted(registry.keys()),
                default_id,
            )
        except ReferenceTemplateError as exc:
            app.state.template_registry = {}
            app.state.default_template_id = ""
            app.state.template = None
            app.state.template_error = str(exc)
            logger.error("Failed to load reference templates: %s", exc)

        yield

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Hybrid Python + optional AI Excel data-quality triage MVP.",
        lifespan=lifespan,
    )

    # Ensure state exists for direct test usage even before lifespan triggers
    app.state.settings = settings

    @app.get("/health", tags=["health"])
    def health_check() -> JSONResponse:
        template_ready = getattr(app.state, "template", None) is not None
        payload = {
            "status": "healthy" if template_ready else "degraded",
            "app_name": settings.app_name,
            "version": settings.app_version,
            "reference_template_ready": template_ready,
            "ai_enabled": settings.ai_configured,
        }
        if template_ready:
            tpl = app.state.template
            payload["template"] = {"name": tpl.name, "version": tpl.version}
        else:
            payload["error"] = getattr(app.state, "template_error", "Template not loaded.")
        return JSONResponse(status_code=200 if template_ready else 503, content=payload)

    # Mount API routers
    app.include_router(templates.router)
    app.include_router(upload.router)
    app.include_router(jobs.router)
    app.include_router(validation.router)

    # Mount frontend assets — prefer built React (Vite) app when present, fallback to legacy static frontend
    react_dist: Path = PROJECT_ROOT / "frontend-react" / "dist"
    legacy_dir: Path = PROJECT_ROOT / "frontend"

    if (react_dist / "index.html").exists():
        if (react_dist / "assets").exists():
            app.mount("/assets", StaticFiles(directory=str(react_dist / "assets")), name="assets")

        @app.get("/", include_in_schema=False)
        def serve_react_index() -> FileResponse:
            return FileResponse(str(react_dist / "index.html"))
    else:
        if (legacy_dir / "css").exists():
            app.mount("/css", StaticFiles(directory=str(legacy_dir / "css")), name="css")
        if (legacy_dir / "js").exists():
            app.mount("/js", StaticFiles(directory=str(legacy_dir / "js")), name="js")

        @app.get("/", include_in_schema=False)
        def serve_legacy_index() -> FileResponse:
            return FileResponse(str(legacy_dir / "index.html"))

    return app


app = create_app()
