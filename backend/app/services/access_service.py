"""One authorization policy for all patient-scoped resources."""
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select

from app.models import Patient, Doctor, DoctorPatient, Document, Analysis


def patient_access(db, user, patient_id: UUID):
    patient = db.get(Patient, patient_id)
    allowed = patient is not None and user.role == "patient" and patient.user_id == user.id
    if patient is not None and user.role == "doctor":
        allowed = db.scalar(
            select(DoctorPatient.id).join(Doctor, Doctor.id == DoctorPatient.doctor_id)
            .where(Doctor.user_id == user.id, DoctorPatient.patient_id == patient_id,
                   DoctorPatient.status == "active")
        ) is not None
    if not allowed:
        raise HTTPException(404, "Patient not found or access not authorized.")
    return patient


def document_access(db, user, document_id: UUID):
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(404, "Document not found.")
    patient_access(db, user, document.patient_id)
    return document


def analysis_access(db, user, analysis_id: UUID):
    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        raise HTTPException(404, "Analysis not found.")
    document_access(db, user, analysis.document_id)
    return analysis
