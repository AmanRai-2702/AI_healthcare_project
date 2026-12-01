"""In-process service/route tests for environments that prohibit loopback sockets."""
import hashlib
import io
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from test_backend_workflows import state_env, png
from app.models import Document, Analysis, DoctorPatient, MedicalRecord, AuditLog, ChatMessage
from app.services.access_service import patient_access, document_access, analysis_access
from app.services.document_service import create_document, read_document
from app.services.history_service import create_record, record_access
from app.services.chat_service import send_message
from app.services.ai_client import RagResult
from app.services.report_service import create_report, report_pdf
from app.schemas.history import MedicalRecordCreate, MedicalRecordUpdate
from app.schemas.chat import ChatMessageCreate
from app.schemas.document import DocumentResponse
from app.schemas.analysis import AnalysisResponse
from app.api.v1.endpoints.analyses import start_analysis, AnalysisRequest
from app.api.v1.endpoints.history import update_history, delete_history, history
from app.utils.file_validation import validate_file
from app.core.config import settings


def make_document(e):
    _, db, users, patients, _, _, storage, _ = e
    return create_document(db, users[0], patients[0].id, "lab_report", None,
                           "report.png", "image/png", png(), storage)


def test_document_roundtrip(state_env):
    row = make_document(state_env)
    assert row.file_checksum == hashlib.sha256(png()).hexdigest()
    assert read_document(row, state_env[6]) == png()
    assert DocumentResponse.model_validate(row).storage_provider == "google_drive"
    assert state_env[1].scalar(select(AuditLog).where(AuditLog.action == "document.upload"))


@pytest.mark.parametrize("filename,mime,data,code", [
    ("file.png", "image/png", b"", 422), ("file.png", "image/png", b"invalid", 422),
    ("file.exe", "image/png", b"invalid", 415), ("file.jpg", "image/jpeg", png(), 422),
    ("file.png", "image/jpeg", png(), 415),
])
def test_reject_uploads(filename, mime, data, code):
    with pytest.raises(HTTPException) as error:
        validate_file(filename, mime, data)
    assert error.value.status_code == code


def test_safe_name_and_size(monkeypatch):
    name, _ = validate_file("../../unsafe.png", "image/png", png())
    assert name == "unsafe.png"
    monkeypatch.setattr(settings, "MAX_UPLOAD_BYTES", 1)
    with pytest.raises(HTTPException) as error:
        validate_file("image.png", "image/png", png())
    assert error.value.status_code == 413


def test_storage_cleanup(state_env, monkeypatch):
    def fail():
        raise SQLAlchemyError("synthetic")
    monkeypatch.setattr(state_env[1], "commit", fail)
    with pytest.raises(HTTPException) as error:
        make_document(state_env)
    assert error.value.status_code == 503
    assert not state_env[6].files and len(state_env[6].deleted) == 1


def test_integrity(state_env):
    row = make_document(state_env)
    state_env[6].files[row.storage_file_id] = b"bad"
    with pytest.raises(HTTPException) as error:
        read_document(row, state_env[6])
    assert error.value.status_code == 502


def test_patient_doctor_permissions(state_env):
    _, db, users, patients, doctor, _, storage, _ = state_env
    row = make_document(state_env)
    assert document_access(db, users[0], row.id) == row
    for user in users[1:]:
        with pytest.raises(HTTPException):
            document_access(db, user, row.id)
    relationship = DoctorPatient(doctor_id=doctor.id, patient_id=patients[0].id, status="active")
    db.add(relationship)
    db.commit()
    assert document_access(db, users[2], row.id) == row
    relationship.status = "revoked"
    db.commit()
    with pytest.raises(HTTPException):
        document_access(db, users[2], row.id)


def test_history_operations(state_env):
    _, db, users, patients, *_ = state_env
    document = make_document(state_env)
    data = MedicalRecordCreate(patient_id=patients[0].id, record_type="lab_result",
        source_document_id=document.id, structured_data={"synthetic": 1}, recorded_at=datetime.now(timezone.utc))
    row = create_record(db, users[0], patients[0].id, data)
    update_history(row.id, MedicalRecordUpdate(structured_data={"synthetic": 2}), users[0], db)
    assert row.structured_data == {"synthetic": 2}
    assert history(patients[0].id, 50, 0, users[0], db)["total_records"] == 1
    with pytest.raises(HTTPException):
        record_access(db, users[1], row.id)
    delete_history(row.id, users[0], db)
    assert history(patients[0].id, 50, 0, users[0], db)["total_records"] == 0


def test_history_rejects_foreign_document(state_env):
    _, db, users, patients, *_ = state_env
    document = make_document(state_env)
    data = MedicalRecordCreate(patient_id=patients[1].id, record_type="other", source_document_id=document.id)
    with pytest.raises(HTTPException) as error:
        create_record(db, users[1], patients[1].id, data)
    assert error.value.status_code == 422


def test_analysis_route_success_and_failure(state_env):
    _, db, users, patients, doctor, _, storage, ai = state_env
    document = make_document(state_env)
    row = start_analysis(document.id, AnalysisRequest(analysis_type="ocr"), users[0], db, storage, ai)
    assert AnalysisResponse.model_validate(row).status == "completed"
    with pytest.raises(HTTPException):
        analysis_access(db, users[1], row.id)
    def fail(*args):
        raise HTTPException(504, "AI service timed out.")
    ai.analyze = fail
    with pytest.raises(HTTPException) as error:
        start_analysis(document.id, AnalysisRequest(analysis_type="ocr"), users[0], db, storage, ai)
    assert error.value.status_code == 504
    assert db.scalar(select(Analysis).where(Analysis.status == "failed"))
    assert document.processing_status == "failed"


def test_chat_stores_sources_and_rejects_other_patient(state_env):
    _, db, users, patients, doctor, _, storage, ai = state_env
    document = make_document(state_env)
    ai.chat = lambda payload: RagResult(answer="Synthetic grounded answer", sources=[
        {"source_type": "document", "source_id": document.id}])
    result = send_message(db, patients[0], ChatMessageCreate(message="Synthetic question"), ai)
    assert result["message"].source_references[0]["source_id"] == str(document.id)
    with pytest.raises(HTTPException):
        send_message(db, patients[1], ChatMessageCreate(message="foreign source"), ai)
    assert len(list(db.scalars(select(ChatMessage)))) == 2


def test_chat_service_failure_is_atomic(state_env):
    _, db, _, patients, _, _, _, ai = state_env
    def fail(payload):
        raise HTTPException(502, "Unavailable")
    ai.chat = fail
    with pytest.raises(HTTPException):
        send_message(db, patients[0], ChatMessageCreate(message="Synthetic question"), ai)
    assert not list(db.scalars(select(ChatMessage)))


def test_report_snapshot(state_env):
    _, db, users, patients, *_ = state_env
    report = create_report(db, users[0], patients[0])
    assert report.snapshot["patient_id"] == str(patients[0].id)
    assert "Not a diagnosis" in report.snapshot["notice"]
    assert report.snapshot["records"] == []


def test_auth_and_jwt(state_env):
    from app.services.auth_service import register_patient, authenticate_user
    from app.schemas.user import UserCreate
    from app.core.security import decode_access_token, verify_password
    import jwt
    _, db, *_ = state_env
    user = register_patient(db, UserCreate(email="real-auth-synthetic@example.com", password="SyntheticPassword2026!"))
    assert verify_password("SyntheticPassword2026!", user.password_hash)
    assert authenticate_user(db, user.email, "wrong") is None
    _, token = authenticate_user(db, user.email, "SyntheticPassword2026!")
    assert decode_access_token(token) == user.id
    expired = jwt.encode({"sub": str(user.id), "exp": datetime.now(timezone.utc) - timedelta(seconds=1)},
                         settings.JWT_SECRET_KEY, algorithm="HS256")
    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(expired)


def test_doctor_relationships(state_env):
    from app.services.doctor_patient_service import create_access_request, update_relationship_status, get_doctor_relationships
    _, db, users, patients, doctor, *_ = state_env
    relation = create_access_request(db, doctor.id, patients[0].id)
    assert relation.status == "pending" and not get_doctor_relationships(db, doctor.id)
    update_relationship_status(db, relation.id, patients[0].id, "active")
    assert len(get_doctor_relationships(db, doctor.id)) == 1
    update_relationship_status(db, relation.id, patients[0].id, "revoked")
    assert not get_doctor_relationships(db, doctor.id)


def test_rate_limiter_in_process(monkeypatch):
    from app.core.rate_limit import limit_auth, _buckets
    from starlette.requests import Request
    _buckets.clear()
    monkeypatch.setattr(settings, "AUTH_RATE_LIMIT", 1)
    request = Request({"type": "http", "client": ("synthetic", 0), "headers": []})
    limit_auth(request)
    with pytest.raises(HTTPException) as error:
        limit_auth(request)
    assert error.value.status_code == 429
    _buckets.clear()


def test_drive_folder_privacy_unit(monkeypatch):
    from test_backend_workflows import test_drive_folder_privacy
    test_drive_folder_privacy(monkeypatch)


def test_ai_transport_failure_unit(monkeypatch):
    from test_backend_workflows import test_ai_transport_failure_and_schema
    test_ai_transport_failure_and_schema(monkeypatch)
