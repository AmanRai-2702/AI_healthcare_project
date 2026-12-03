import hashlib
import logging
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError

from app.models.document import Document
from app.services.audit_service import audit
from app.services.file_storage import storage_call
from app.utils.file_validation import validate_file

logger = logging.getLogger(__name__)


def create_document(db, user, patient_id, document_type, clinical_date, filename, mime, data, storage):
    name, mime = validate_file(filename, mime, data)
    document_id = uuid4()
    file_id = storage_call(storage.upload, str(document_id), data, mime)
    try:
        document = Document(
            id=document_id, patient_id=patient_id, uploaded_by=user.id,
            document_type=document_type, clinical_date=clinical_date,
            original_filename=name, mime_type=mime, file_size_bytes=len(data),
            file_checksum=hashlib.sha256(data).hexdigest(), storage_provider=getattr(storage, 'provider', 'google_drive'),
            storage_file_id=file_id, processing_status="uploaded",
        )
        db.add(document)
        audit(db, user.id, "document.upload", "document", document.id)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        try:
            storage.delete(file_id)
        except Exception:
            logger.error("Orphaned storage file requires cleanup: %s", file_id)
        raise HTTPException(503, "Document metadata could not be saved.")
    db.refresh(document)
    return document


def read_document(document, storage):
    data = storage_call(storage.download, document.storage_file_id)
    if document.file_checksum and hashlib.sha256(data).hexdigest() != document.file_checksum:
        raise HTTPException(502, "Stored file integrity check failed.")
    return data
