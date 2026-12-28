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
from app.services.reference_loader import ReferenceTemplateError, load_reference_template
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
            app.state.template = load_reference_template(settings.resolved_template_path)
            app.state.template_error = None
            logger.info(
                "Loaded reference template '%s' v%s (%d columns, %d rules).",
                app.state.template.name,
                app.state.template.version,
                len(app.state.template.expected_columns),
                len(app.state.template.rules),
            )
        except ReferenceTemplateError as exc:
            app.state.template = None
            app.state.template_error = str(exc)
            logger.error("Failed to load reference template: %s", exc)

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

    # Mount static frontend assets served directly by FastAPI
    frontend_dir: Path = PROJECT_ROOT / "frontend"
    if (frontend_dir / "css").exists():
        app.mount("/css", StaticFiles(directory=str(frontend_dir / "css")), name="css")
    if (frontend_dir / "js").exists():
        app.mount("/js", StaticFiles(directory=str(frontend_dir / "js")), name="js")

    @app.get("/", include_in_schema=False)
    def serve_index() -> FileResponse:
        index_path = frontend_dir / "index.html"
        return FileResponse(str(index_path))

    return app


app = create_app()
