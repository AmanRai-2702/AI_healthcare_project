from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models import Analysis, User
from app.schemas.analysis import AnalysisResponse
from app.services.access_service import document_access, analysis_access
from app.services.ai_client import get_ai_client
from app.services.audit_service import audit, audit_read
from app.services.document_service import read_document
from app.services.file_storage import get_storage
from app.services.unit_of_work import commit

router = APIRouter(tags=["Analysis"])


class AnalysisRequest(BaseModel):
    analysis_type: Literal["ocr", "nlp", "xray", "multimodal"]


@router.post("/documents/{document_id}/analyses", response_model=AnalysisResponse, status_code=201)
def start_analysis(document_id: UUID, data: AnalysisRequest, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db), storage=Depends(get_storage), ai=Depends(get_ai_client)):
    document = document_access(db, user, document_id)
    if data.analysis_type == "xray" and document.document_type != "chest_xray":
        raise HTTPException(422, "X-ray analysis requires a chest_xray document.")
    # Lock this document so two workers cannot start competing requests at the same time.
    db.execute(select(type(document)).where(type(document).id == document.id).with_for_update())
    if db.scalar(select(Analysis.id).where(Analysis.document_id == document.id,
                 Analysis.status.in_(["pending", "processing"]))) is not None:
        raise HTTPException(409, "This document already has an analysis in progress.")
    row = Analysis(document_id=document.id, analysis_type=data.analysis_type, status="processing",
                   started_at=datetime.now(timezone.utc))
    db.add(row)
    db.flush()
    document.processing_status = "processing"
    audit(db, user.id, "analysis.start", "analysis", row.id)
    commit(db)
    try:
        result = ai.analyze(document, data.analysis_type, read_document(document, storage))
        row.model_name, row.summary, row.result_data = result.model_name, result.summary, result.result_data
        row.status = document.processing_status = "completed"
    except HTTPException as exc:
        row.status = document.processing_status = "failed"
        row.error_message = "Upstream processing failed; retry after checking the configured service."
        row.completed_at = datetime.now(timezone.utc)
        audit(db, user.id, "analysis.failed", "analysis", row.id)
        commit(db)
        raise HTTPException(exc.status_code, detail={"message": str(exc.detail), "analysis_id": str(row.id)})
    row.completed_at = datetime.now(timezone.utc)
    audit(db, user.id, "analysis.complete", "analysis", row.id)
    commit(db)
    db.refresh(row)
    return row


@router.get("/analyses/{analysis_id}", response_model=AnalysisResponse)
def get_analysis(analysis_id: UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = analysis_access(db, user, analysis_id)
    audit_read(db, user.id, "analysis.read", "analysis", row.id)
    return row


@router.get("/documents/{document_id}/analyses", response_model=list[AnalysisResponse])
def document_analyses(document_id: UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    document_access(db, user, document_id)
    rows = list(db.scalars(select(Analysis).where(Analysis.document_id == document_id)
                          .order_by(Analysis.created_at.desc()).limit(100)))
    audit_read(db, user.id, "analysis.list", "document", document_id)
    return rows
