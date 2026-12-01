from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models import MedicalRecord, User
from app.schemas.history import MedicalRecordCreate, MedicalRecordUpdate, MedicalRecordResponse, MedicalHistoryResponse
from app.services.access_service import patient_access
from app.services.audit_service import audit, audit_read
from app.services.history_service import create_record, record_access
from app.services.unit_of_work import commit

router = APIRouter(tags=["Medical history"])


@router.get("/patients/{patient_id}/history", response_model=MedicalHistoryResponse)
def history(patient_id: UUID, limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0),
            user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    patient_access(db, user, patient_id)
    condition = MedicalRecord.patient_id == patient_id
    count = db.scalar(select(func.count()).select_from(MedicalRecord).where(condition))
    rows = list(db.scalars(select(MedicalRecord).where(condition)
                .order_by(MedicalRecord.recorded_at.desc(), MedicalRecord.id).limit(limit).offset(offset)))
    audit_read(db, user.id, "history.list", "patient", patient_id)
    return {"patient_id": patient_id, "total_records": count, "records": rows}


@router.post("/patients/{patient_id}/history", response_model=MedicalRecordResponse, status_code=201)
def add_history(patient_id: UUID, data: MedicalRecordCreate,
                user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return create_record(db, user, patient_id, data)


@router.put("/history/{record_id}", response_model=MedicalRecordResponse)
def update_history(record_id: UUID, data: MedicalRecordUpdate,
                   user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = record_access(db, user, record_id)
    changes = data.model_dump(exclude_unset=True)
    if any(value is None for value in changes.values()):
        raise HTTPException(422, "Record fields cannot be null.")
    for field, value in changes.items():
        setattr(row, field, value)
    audit(db, user.id, "history.update", "medical_record", row.id)
    commit(db)
    db.refresh(row)
    return row


@router.delete("/history/{record_id}", status_code=204)
def delete_history(record_id: UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = record_access(db, user, record_id)
    audit(db, user.id, "history.delete", "medical_record", row.id)
    db.delete(row)
    commit(db)
