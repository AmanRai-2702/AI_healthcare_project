from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_current_patient
from app.db.session import get_db
from app.models.patient import Patient
from app.schemas.patient import PatientResponse, PatientUpdate
from app.api.deps import get_current_user
from app.models.user import User
from app.services.access_service import patient_access
from app.services.audit_service import audit_read
from uuid import UUID


router = APIRouter(
    prefix="/patients",
    tags=["Patients"],
)


@router.get("/me", response_model=PatientResponse)
def get_my_patient_profile(
    current_patient: Patient = Depends(get_current_patient),
    db: Session = Depends(get_db),
):
    audit_read(db, current_patient.user_id, "patient.read", "patient", current_patient.id)
    return current_patient


@router.put("/me", response_model=PatientResponse)
def update_my_patient_profile(
    patient_data: PatientUpdate,
    current_patient: Patient = Depends(get_current_patient),
    db: Session = Depends(get_db),
):
    update_data = patient_data.model_dump(exclude_unset=True)

    for field, value in update_data.items():
        setattr(current_patient, field, value)

    try:
        from app.services.audit_service import audit
        audit(db, current_patient.user_id, "patient.update", "patient", current_patient.id)
        db.commit()
        db.refresh(current_patient)
        return current_patient

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to update patient profile.",
        )


@router.get("/{patient_id}", response_model=PatientResponse)
def get_patient(patient_id: UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    patient = patient_access(db, user, patient_id)
    audit_read(db, user.id, "patient.read", "patient", patient.id)
    return patient
