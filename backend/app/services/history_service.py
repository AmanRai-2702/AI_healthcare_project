from fastapi import HTTPException

from app.models import Document, MedicalRecord
from app.services.access_service import patient_access
from app.services.audit_service import audit
from app.services.unit_of_work import commit


def record_access(db, user, record_id):
    row = db.get(MedicalRecord, record_id)
    if row is None:
        raise HTTPException(404, "Medical record not found.")
    patient_access(db, user, row.patient_id)
    return row


def create_record(db, user, patient_id, data):
    patient_access(db, user, patient_id)
    if data.patient_id != patient_id:
        raise HTTPException(422, "Body patient_id must match the URL.")
    if data.source_document_id:
        document = db.get(Document, data.source_document_id)
        if document is None or document.patient_id != patient_id:
            raise HTTPException(422, "Source document must belong to this patient.")
    row = MedicalRecord(**data.model_dump(exclude_none=True))
    db.add(row)
    db.flush()
    audit(db, user.id, "history.create", "medical_record", row.id)
    commit(db)
    db.refresh(row)
    return row
