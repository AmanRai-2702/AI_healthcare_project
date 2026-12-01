import json
from datetime import datetime, timezone

from sqlalchemy import select

from app.models import Report, MedicalRecord, Document, Analysis
from app.services.audit_service import audit
from app.services.unit_of_work import commit
from app.services.pdf_service import build_pdf


def create_report(db, user, patient):
    records = list(db.scalars(select(MedicalRecord).where(MedicalRecord.patient_id == patient.id)
                              .order_by(MedicalRecord.recorded_at.desc()).limit(500)))
    analyses = list(db.scalars(select(Analysis).join(Document).where(
        Document.patient_id == patient.id, Analysis.status == "completed")
        .order_by(Analysis.created_at.desc()).limit(500)))
    snapshot = {
        "patient_id": str(patient.id), "generated_at": datetime.now(timezone.utc).isoformat(),
        "notice": "AI-assisted decision support only. Not a diagnosis. No clinician verification is recorded by this prototype.",
        "scope": "Most recent 500 medical records and 500 completed analyses at generation time.",
        "records": [{"id": str(r.id), "record_type": r.record_type, "recorded_at": r.recorded_at.isoformat(),
                     "source_document_id": str(r.source_document_id) if r.source_document_id else None,
                     "structured_data": r.structured_data} for r in records],
        "ai_analyses": [{"id": str(a.id), "document_id": str(a.document_id), "model_name": a.model_name,
                         "summary": a.summary, "result_data": a.result_data} for a in analyses],
    }
    row = Report(patient_id=patient.id, created_by=user.id, snapshot=snapshot)
    db.add(row)
    db.flush()
    audit(db, user.id, "report.create", "report", row.id)
    commit(db)
    db.refresh(row)
    return row


def report_pdf(report):
    snapshot = report.snapshot
    sections = [("Review notice", snapshot["notice"]), ("Coverage", snapshot["scope"]),
                ("Patient and generation date", snapshot["patient_id"] + " / " + snapshot["generated_at"])]
    for record in snapshot["records"]:
        sections.append(("Medical record (verification not recorded)", json.dumps(record, ensure_ascii=False)))
    for analysis in snapshot["ai_analyses"]:
        sections.append(("AI-generated findings — clinician review required", json.dumps(analysis, ensure_ascii=False)))
    return build_pdf("MedFusion patient report", sections)
