
from fastapi import FastAPI

from app.api.v1.router import api_router
from app.core.config import settings
from contextlib import asynccontextmanager


@asynccontextmanager
async def lifespan(app):
    if settings.ENVIRONMENT != "development" and (
        len(settings.JWT_SECRET_KEY) < 32
        or settings.JWT_SECRET_KEY == "development-only-change-this-secret"
        or settings.JWT_SECRET_KEY.startswith("GENERATE_")
    ):
        raise RuntimeError("Configure a strong JWT_SECRET_KEY before running outside development.")
    yield

app = FastAPI(
    title=settings.APP_NAME,
    description="Multimodal AI-Based Healthcare System",
    version="1.0.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def private_responses(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response

app.include_router(
    api_router,
    prefix=settings.API_V1_PREFIX,
)


@app.get("/", tags=["Root"])
def root():
    return {
        "application": settings.APP_NAME,
        "message": "Welcome to MedFusion API",
        "docs": "/docs",
    }
