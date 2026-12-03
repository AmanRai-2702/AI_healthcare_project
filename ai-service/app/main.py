"""Private backend-facing AI application; legacy public demo routes stay unmounted."""
from pathlib import Path
from dotenv import load_dotenv
from fastapi import FastAPI

load_dotenv(Path(__file__).resolve().parents[1] / '.env')
from app.api.integration import router
app = FastAPI(title='MedFusion AI Service', version='1.0.0')
app.include_router(router)

@app.get('/health')
def health():
    import importlib.util
    import shutil
    import os
    from app.llm.integrated_client import configuration
    provider, key, model = configuration()
    return {'status': 'healthy', 'chat_mode': provider,
            'retrieval': os.getenv('RAG_EMBEDDING_MODE', 'tfidf'),
            'llm_configured': provider == 'extractive' or bool(key and model),
            'workflow': 'langgraph',
            'pdf_extraction': bool(importlib.util.find_spec('pymupdf')),
            'image_ocr': bool(importlib.util.find_spec('rapidocr') or shutil.which(os.getenv('TESSERACT_CMD', 'tesseract')) or Path(r'C:\Program Files\Tesseract-OCR\tesseract.exe').exists()),
            'xray_checkpoint': (Path(__file__).resolve().parents[1] / 'models/pneumonia_resnet18.pth').is_file()}
