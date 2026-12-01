"""FastAPI endpoints for medical document processing."""

import os
import tempfile
from pathlib import Path
from secrets import compare_digest
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, File, Form, Header, HTTPException, UploadFile
from starlette.concurrency import run_in_threadpool

from app.document_processing.loader import MAX_FILE_SIZE, SUPPORTED_EXTENSIONS
from app.document_processing.pipeline import process_medical_document

router = APIRouter(prefix="/documents", tags=["Documents"])
analysis_router = APIRouter(prefix="/v1", tags=["Analysis"])

MIME_EXTENSIONS = {
    "application/pdf": ".pdf",
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/tiff": ".tiff",
    "image/webp": ".webp",
}


def process_upload(content: bytes, suffix: str):
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / f"upload{suffix}"
        path.write_bytes(content)
        return process_medical_document(str(path))


async def read_and_process(file: UploadFile, suffix: str):
    content = await file.read(MAX_FILE_SIZE + 1)
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="File exceeds the 20 MB size limit.")

    try:
        return await run_in_threadpool(process_upload, content, suffix)
    except Exception as exc:
        raise HTTPException(
            status_code=422, detail="Document processing failed."
        ) from exc


@router.post("/process")
async def process_document(file: UploadFile = File(...)):
    """Upload a medical document and extract its text and findings."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="Filename is required.")

    suffix = Path(file.filename).suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Unsupported document format.")

    result = await read_and_process(file, suffix)
    result["filename"] = Path(file.filename).name
    return result


@analysis_router.post("/analyze")
async def analyze_document(
    document_id: UUID = Form(...),
    patient_id: UUID = Form(...),
    analysis_type: Literal["ocr"] = Form(...),
    document_type: str = Form(...),
    file: UploadFile = File(...),
    authorization: str = Header(default=""),
):
    """Process an OCR request from the main backend."""
    token = os.getenv("AI_SERVICE_TOKEN")
    if token:
        scheme, _, supplied = authorization.partition(" ")
        if scheme.lower() != "bearer" or not compare_digest(
            supplied.encode(), token.encode()
        ):
            raise HTTPException(
                status_code=401,
                detail="Invalid service credentials.",
                headers={"WWW-Authenticate": "Bearer"},
            )

    content_type = (file.content_type or "").split(";", 1)[0].strip().lower()
    suffix = MIME_EXTENSIONS.get(content_type)
    if suffix is None:
        raise HTTPException(status_code=415, detail="Unsupported document media type.")

    result = await read_and_process(file, suffix)
    if result["status"] == "no_text_detected":
        raise HTTPException(status_code=422, detail="No text detected in the document.")
    if result["status"] != "success":
        raise HTTPException(status_code=422, detail="Document processing failed.")

    return {
        "model_name": "MedFusion document text extraction",
        "summary": "Document text and structured findings extracted.",
        "result_data": {"text": result["text"], "findings": result["findings"]},
    }
