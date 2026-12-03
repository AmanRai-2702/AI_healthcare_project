"""Member 1 transport contract, with no independent patient/conversation store."""
import os
import tempfile
from pathlib import Path
from secrets import compare_digest
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool


def service_auth(authorization: str = Header(default='')):
    token = os.getenv('AI_SERVICE_TOKEN', '')
    if token and not compare_digest(authorization.encode(), ('Bearer ' + token).encode()):
        raise HTTPException(401, 'Invalid service credentials.')


router = APIRouter(prefix='/v1', dependencies=[Depends(service_auth)])


def analyze_bytes(content, suffix, analysis_type):
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / ('document' + suffix)
        path.write_bytes(content)
        if analysis_type == 'xray':
            try:
                from app.api.images import get_xray_model
                from app.xray_analysis.inference import predict_xray
                model = get_xray_model()
                result = predict_xray(model, path, class_names=['normal', 'pneumonia'], image_size=(224, 224))
            except Exception as exc:
                raise HTTPException(503, 'X-ray inference unavailable. Supply the trained checkpoint and model dependencies; no prediction was generated.') from exc
            return {'model_name': 'experimental-resnet18', 'summary': 'Experimental X-ray classification; clinician review required.', 'result_data': result}
        from app.document_processing.pipeline import process_medical_document
        result = process_medical_document(path)
        if result['status'] != 'success':
            raise HTTPException(422, 'No readable text extracted. For scanned PDFs/images install Tesseract; try the supplied text-based sample PDF.')
        text, findings = result['text'], result['findings']
        return {'model_name': 'PDF/RapidOCR/Tesseract + rule-based-extraction',
                'summary': f'Extracted document text and {len(findings)} recognized measurement(s). Clinician review required.',
                'result_data': {'text': text[:100000], 'findings': findings,
                                'method': 'rule_based', 'extraction_version': 2, 'clinician_verified': False}}


@router.post('/analyze')
async def analyze(document_id: UUID = Form(...), patient_id: UUID = Form(...),
                  document_type: str = Form(...), analysis_type: Literal['ocr', 'nlp', 'xray', 'multimodal'] = Form(...),
                  file: UploadFile = File(...)):
    suffix = {'application/pdf': '.pdf', 'image/png': '.png', 'image/jpeg': '.jpg'}.get(file.content_type)
    if suffix is None:
        raise HTTPException(415, 'Unsupported document media type.')
    content = await file.read(20 * 1024 * 1024 + 1)
    if not content or len(content) > 20 * 1024 * 1024:
        raise HTTPException(413 if content else 400, 'Empty file or file exceeds 20 MiB.')
    if analysis_type == 'multimodal':
        raise HTTPException(422, 'Single-file multimodal inference is not configured. Analyze individual documents and view combined evidence in chat/report.')
    if analysis_type == 'xray' and document_type != 'chest_xray':
        raise HTTPException(422, 'X-ray analysis requires a chest_xray document.')
    if analysis_type == 'xray' and suffix == '.pdf':
        raise HTTPException(415, 'Upload a PNG or JPEG chest image for X-ray inference.')
    try:
        return await run_in_threadpool(analyze_bytes, content, suffix, analysis_type)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(422, 'Document processing unavailable. Check OCR dependencies and file contents.') from exc


class ChatRequest(BaseModel):
    patient_id: UUID
    conversation_id: UUID | None = None
    question: str = Field(min_length=1, max_length=5000)
    messages: list[dict] = Field(default_factory=list, max_length=20)
    context: dict = Field(default_factory=dict)


@router.post('/chat')
def chat(request: ChatRequest):
    if not request.question.strip():
        raise HTTPException(422, 'Question cannot be blank.')
    from app.orchestration.integrated_workflow import run
    return run(request)
