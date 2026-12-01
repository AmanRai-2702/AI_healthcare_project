from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models import Report, User
from app.services.access_service import patient_access
from app.services.audit_service import audit_read
from app.services.report_service import create_report, report_pdf

router = APIRouter(tags=["Reports"])


class ReportResponse(BaseModel):
    id: UUID
    patient_id: UUID
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


@router.post("/patients/{patient_id}/reports", response_model=ReportResponse, status_code=201)
def generate_report(patient_id: UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return create_report(db, user, patient_access(db, user, patient_id))


@router.get("/reports/{report_id}/download")
def download_report(report_id: UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.get(Report, report_id)
    if row is None:
        raise HTTPException(404, "Report not found.")
    patient_access(db, user, row.patient_id)
    content = report_pdf(row)
    audit_read(db, user.id, "report.download", "report", row.id)
    return Response(content, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="medfusion-{row.id}.pdf"',
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})
