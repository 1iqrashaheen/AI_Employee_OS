from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

from app.api.routes import analytics, customers, health, invoices, products
from app.core.config import get_settings
from app.db.database import get_db_session, init_db
from app.services.dataset_importer import ensure_dataset_seeded


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    with get_db_session() as conn:
        ensure_dataset_seeded(conn)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Invoice Generator module for AI Employee OS with UCI Online Retail II support.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list + ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router)
    app.include_router(customers.router)
    app.include_router(products.router)
    app.include_router(invoices.router)
    app.include_router(analytics.router)

    @app.get("/", include_in_schema=False)
    def root_redirect():
        return RedirectResponse(url="/docs")

    return app


app = create_app()
