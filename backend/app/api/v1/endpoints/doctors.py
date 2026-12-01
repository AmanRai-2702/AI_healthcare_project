from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_current_doctor
from app.db.session import get_db
from app.models.doctor import Doctor
from app.schemas.doctor import DoctorResponse, DoctorUpdate
from app.services.audit_service import audit, audit_read


router = APIRouter(
    prefix="/doctors",
    tags=["Doctors"],
)


@router.get("/me", response_model=DoctorResponse)
def get_my_doctor_profile(
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    audit_read(db, current_doctor.user_id, "doctor.read", "doctor", current_doctor.id)
    return current_doctor


@router.put("/me", response_model=DoctorResponse)
def update_my_doctor_profile(
    doctor_data: DoctorUpdate,
    current_doctor: Doctor = Depends(get_current_doctor),
    db: Session = Depends(get_db),
):
    update_data = doctor_data.model_dump(exclude_unset=True)

    for field, value in update_data.items():
        setattr(current_doctor, field, value)

    try:
        audit(db, current_doctor.user_id, "doctor.update", "doctor", current_doctor.id)
        db.commit()
        db.refresh(current_doctor)
        return current_doctor

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to update doctor profile.",
        )
