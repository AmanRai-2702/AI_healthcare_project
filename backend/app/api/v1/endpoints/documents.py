from datetime import date
from uuid import UUID
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.db.session import get_db
from app.models import Document, User
from app.schemas.document import DocumentResponse, DocumentType
from app.services.access_service import patient_access, document_access
from app.services.audit_service import audit_read
from app.services.document_service import create_document, read_document
from app.services.file_storage import get_storage

router = APIRouter(tags=["Documents"])


@router.post("/patients/{patient_id}/documents", response_model=DocumentResponse, status_code=201)
def upload_document(patient_id: UUID, document_type: DocumentType = Form(...),
                    clinical_date: date | None = Form(None), file: UploadFile = File(...),
                    user: User = Depends(get_current_user), db: Session = Depends(get_db),
                    storage=Depends(get_storage)):
    patient_access(db, user, patient_id)
    try:
        data = file.file.read(settings.MAX_UPLOAD_BYTES + 1)
        return create_document(db, user, patient_id, document_type, clinical_date,
                               file.filename, file.content_type, data, storage)
    finally:
        file.file.close()


@router.get("/patients/{patient_id}/documents", response_model=list[DocumentResponse])
def list_documents(patient_id: UUID, limit: int = Query(50, ge=1, le=100),
                   offset: int = Query(0, ge=0), user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    patient_access(db, user, patient_id)
    rows = list(db.scalars(select(Document).where(Document.patient_id == patient_id)
                .order_by(Document.uploaded_at.desc(), Document.id).limit(limit).offset(offset)))
    audit_read(db, user.id, "document.list", "patient", patient_id)
    return rows


@router.get("/documents/{document_id}", response_model=DocumentResponse)
def get_document(document_id: UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = document_access(db, user, document_id)
    audit_read(db, user.id, "document.read", "document", row.id)
    return row


@router.get("/documents/{document_id}/download")
def download_document(document_id: UUID, user: User = Depends(get_current_user),
                      db: Session = Depends(get_db), storage=Depends(get_storage)):
    row = document_access(db, user, document_id)
    data = read_document(row, storage)
    audit_read(db, user.id, "document.download", "document", row.id)
    return Response(data, media_type=row.mime_type, headers={
        "Content-Disposition": "attachment; filename*=UTF-8''" + quote(row.original_filename, safe=""),
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})
