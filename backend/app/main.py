
from fastapi import FastAPI

from app.api.v1.router import api_router
from app.core.config import settings
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

PROJECT_ROOT = Path(__file__).resolve().parents[2]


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
    index = PROJECT_ROOT / 'frontend' / 'dist' / 'index.html'
    if index.is_file():
        return FileResponse(index)
    return {
        "application": settings.APP_NAME,
        "message": "Welcome to MedFusion API",
        "docs": "/docs",
    }


@app.get('/demo/sample-lab-report.pdf', include_in_schema=False)
def sample_report():
    from app.services.pdf_service import build_pdf
    from fastapi.responses import Response
    return Response(build_pdf('SYNTHETIC LAB REPORT — classroom demo only', [
        ('Sample information', 'Fictional patient. Synthetic measurements for software testing only.'),
        ('Measurements', 'Hemoglobin: 13.5 g/dL\nGlucose: 95 mg/dL\nTotal cholesterol: 170 mg/dL\nCreatinine: 0.9 mg/dL'),
        ('Notice', 'Not a real patient report. No clinical interpretation is provided.')]), media_type='application/pdf')


@app.get('/api/v1/demo-info', include_in_schema=False)
def demo_info():
    import os
    import shutil
    import importlib.util
    return {'storage_mode': settings.STORAGE_PROVIDER, 'chat_mode': os.getenv('LLM_PROVIDER', 'extractive'),
            'retrieval': os.getenv('RAG_EMBEDDING_MODE', 'tfidf'),
            'xray_checkpoint': (PROJECT_ROOT / 'ai-service/models/pneumonia_resnet18.pth').is_file(),
            'image_ocr': bool(importlib.util.find_spec('rapidocr') or shutil.which(os.getenv('TESSERACT_CMD', 'tesseract')) or Path(r'C:\Program Files\Tesseract-OCR\tesseract.exe').is_file())}


assets = PROJECT_ROOT / 'frontend' / 'dist' / 'assets'
if assets.is_dir():
    app.mount('/assets', StaticFiles(directory=assets), name='frontend-assets')
