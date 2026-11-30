from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import annotations, auth, catalog, health, projects
from app.core.config import get_settings


def create_app() -> FastAPI:
    app = FastAPI(title="Burmese-NestedNER Annotation Platform", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    for module in (health, auth, catalog, projects, annotations):
        app.include_router(module.router)
    return app


app = create_app()
