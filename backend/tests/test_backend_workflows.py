"""Synthetic API workflows. SQLite, fake Drive and fake AI; no credentials required."""
import io
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, select, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.main import app
from app.api.deps import get_current_user
from app.db.base import Base
from app.db.session import get_db
from app.models import User, Patient, Doctor, DoctorPatient, Document, Analysis, MedicalRecord, AuditLog, ChatMessage
from app.services.file_storage import get_storage
from app.services.ai_client import get_ai_client, AnalysisResult, RagResult
from app.core.config import settings


class FakeStorage:
    def __init__(self):
        self.files = {}
        self.deleted = []

    def upload(self, name, content, mime):
        self.files[name] = content
        return name

    def download(self, file_id):
        return self.files[file_id]

    def delete(self, file_id):
        self.deleted.append(file_id)
        del self.files[file_id]


class FakeAI:
    def analyze(self, document, analysis_type, content):
        return AnalysisResult(model_name="synthetic-test-model", summary="Synthetic result", result_data={"text": "sample"})

    def chat(self, payload):
        self.payload = payload
        return RagResult(answer="No evidence is available to answer that question.", sources=[])


@pytest.fixture
def state_env():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    @event.listens_for(engine, "connect")
    def enable_fk(connection, record):
        connection.execute("PRAGMA foreign_keys=ON")
    Base.metadata.create_all(engine)
    db = Session(engine, expire_on_commit=False)
    users = [User(id=uuid4(), email=f"synthetic{i}@example.com", password_hash="unused", role=role)
             for i, role in enumerate(["patient", "patient", "doctor", "hospital_admin"])]
    db.add_all(users)
    db.flush()
    patients = [Patient(user_id=u.id) for u in users[:2]]
    doctor = Doctor(user_id=users[2].id)
    db.add_all([*patients, doctor])
    db.commit()
    state = {"user": users[0]}
    storage, ai = FakeStorage(), FakeAI()
    def database():
        yield db
    app.dependency_overrides[get_db] = database
    app.dependency_overrides[get_current_user] = lambda: state["user"]
    app.dependency_overrides[get_storage] = lambda: storage
    app.dependency_overrides[get_ai_client] = lambda: ai
    yield None, db, users, patients, doctor, state, storage, ai
    app.dependency_overrides.clear()
    db.close()
    engine.dispose()


@pytest.fixture
def env(state_env):
    with TestClient(app) as client:
        yield client, *state_env[1:]


def png():
    output = io.BytesIO()
    Image.new("RGB", (5, 5), "white").save(output, format="PNG")
    return output.getvalue()


def upload(env, patient_index=0, **kwargs):
    client, _, _, patients, *_ = env
    return client.post(f"/api/v1/patients/{patients[patient_index].id}/documents",
        data={"document_type": kwargs.get("document_type", "lab_report"), "clinical_date": "2026-01-10"},
        files={"file": (kwargs.get("filename", "report.png"), kwargs.get("content", png()), kwargs.get("mime", "image/png"))})


def test_upload_download_and_audit(env):
    client, db, users, patients, doctor, state, storage, ai = env
    response = upload(env)
    assert response.status_code == 201, response.text
    item = response.json()
    assert item["clinical_date"] == "2026-01-10"
    assert "storage_file_id" not in item
    document = db.get(Document, __import__('uuid').UUID(item["id"]))
    assert document.file_checksum and document.file_size_bytes == len(png())
    downloaded = client.get(f'/api/v1/documents/{item["id"]}/download')
    assert downloaded.content == png()
    assert downloaded.headers["cache-control"] == "no-store"
    assert db.scalar(select(AuditLog).where(AuditLog.action == "document.upload"))
    assert len(client.get(f"/api/v1/patients/{patients[0].id}/documents").json()) == 1


@pytest.mark.parametrize("kwargs,code", [
    ({"content": b""}, 422), ({"content": b"not an image"}, 422),
    ({"filename": "bad.exe"}, 415), ({"mime": "image/jpeg"}, 415),
    ({"filename": "bad.jpg", "mime": "image/jpeg"}, 422),
])
def test_file_validation(env, kwargs, code):
    assert upload(env, **kwargs).status_code == code
    assert not env[6].files


def test_upload_limit(env, monkeypatch):
    monkeypatch.setattr(settings, "MAX_UPLOAD_BYTES", 10)
    assert upload(env).status_code == 413


def test_cross_patient_and_revocation(env):
    client, db, users, patients, doctor, state, storage, ai = env
    item = upload(env).json()
    state["user"] = users[1]
    for route in [f'/documents/{item["id"]}', f'/documents/{item["id"]}/download',
                  f'/patients/{patients[0].id}/history', f'/patients/{patients[0].id}']:
        assert client.get("/api/v1" + route).status_code == 404
    assert upload(env).status_code == 404
    state["user"] = users[2]
    assert client.get(f'/api/v1/documents/{item["id"]}').status_code == 404
    relation = DoctorPatient(doctor_id=doctor.id, patient_id=patients[0].id, status="active")
    db.add(relation)
    db.commit()
    assert client.get(f'/api/v1/documents/{item["id"]}').status_code == 200
    relation.status = "revoked"
    db.commit()
    assert client.get(f'/api/v1/documents/{item["id"]}').status_code == 404
    state["user"] = users[3]
    assert client.get(f'/api/v1/documents/{item["id"]}').status_code == 404


def test_history_crud_and_link_validation(env):
    client, db, users, patients, doctor, state, storage, ai = env
    document = upload(env).json()
    body = {"patient_id": str(patients[0].id), "record_type": "lab_result", "structured_data": {"synthetic": 1},
            "source_document_id": document["id"], "recorded_at": "2026-01-01T10:00:00+00:00"}
    response = client.post(f"/api/v1/patients/{patients[0].id}/history", json=body)
    assert response.status_code == 201, response.text
    record_id = response.json()["id"]
    assert client.put(f"/api/v1/history/{record_id}", json={"structured_data": {"synthetic": 2}}).status_code == 200
    assert client.put(f"/api/v1/history/{record_id}", json={"recorded_at": None}).status_code == 422
    assert client.get(f"/api/v1/patients/{patients[0].id}/history").json()["total_records"] == 1
    body["source_document_id"] = str(uuid4())
    assert client.post(f"/api/v1/patients/{patients[0].id}/history", json=body).status_code == 422
    assert client.delete(f"/api/v1/history/{record_id}").status_code == 204


def test_analysis_success_failure_and_access(env):
    client, db, users, patients, doctor, state, storage, ai = env
    document = upload(env).json()
    url = f'/api/v1/documents/{document["id"]}/analyses'
    assert client.post(url, json={"analysis_type": "xray"}).status_code == 422
    response = client.post(url, json={"analysis_type": "ocr"})
    assert response.status_code == 201, response.text
    analysis = response.json()
    assert analysis["status"] == "completed"
    state["user"] = users[1]
    assert client.get(f'/api/v1/analyses/{analysis["id"]}').status_code == 404
    state["user"] = users[0]
    def fail(*args):
        raise HTTPException(504, "AI service timed out.")
    ai.analyze = fail
    response = client.post(url, json={"analysis_type": "ocr"})
    assert response.status_code == 504
    failed_id = response.json()["detail"]["analysis_id"]
    assert client.get(f"/api/v1/analyses/{failed_id}").json()["status"] == "failed"


def test_chat_isolation_and_no_partial_messages(env):
    client, db, users, patients, doctor, state, storage, ai = env
    response = client.post("/api/v1/chat", json={"message": "What records do I have?"})
    assert response.status_code == 200, response.text
    conversation = response.json()["conversation_id"]
    assert ai.payload["patient_id"] == str(patients[0].id)
    assert len(client.get(f"/api/v1/chat/conversations/{conversation}").json()["messages"]) == 2
    state["user"] = users[1]
    assert client.get(f"/api/v1/chat/conversations/{conversation}").status_code == 404
    assert client.post("/api/v1/chat", json={"conversation_id": conversation, "message": "hello"}).status_code == 404
    state["user"] = users[2]
    assert client.post("/api/v1/chat", json={"message": "hello"}).status_code == 403
    state["user"] = users[0]
    ai.chat = lambda payload: RagResult(answer="Invalid reference", sources=[{"source_type": "document", "source_id": uuid4()}])
    assert client.post("/api/v1/chat", json={"message": "hello"}).status_code == 502
    assert len(list(db.scalars(select(ChatMessage)))) == 2


def test_reports_access(env):
    client, db, users, patients, doctor, state, storage, ai = env
    response = client.post(f"/api/v1/patients/{patients[0].id}/reports")
    assert response.status_code == 201, response.text
    report_id = response.json()["id"]
    state["user"] = users[1]
    assert client.get(f"/api/v1/reports/{report_id}/download").status_code == 404


def test_database_failure_cleans_up_drive(env, monkeypatch):
    from sqlalchemy.exc import SQLAlchemyError
    client, db, users, patients, doctor, state, storage, ai = env
    def fail():
        raise SQLAlchemyError("synthetic failure")
    monkeypatch.setattr(db, "commit", fail)
    assert upload(env).status_code == 503
    assert not storage.files and len(storage.deleted) == 1


def test_pdf_report_content(env):
    pytest.importorskip("reportlab")
    client, db, users, patients, doctor, state, storage, ai = env
    report = client.post(f"/api/v1/patients/{patients[0].id}/reports").json()
    response = client.get(f'/api/v1/reports/{report["id"]}/download')
    assert response.status_code == 200 and response.content.startswith(b"%PDF-")


def test_pdf_validation(env):
    pytest.importorskip("pypdf")
    from pypdf import PdfWriter
    output = io.BytesIO()
    pdf = PdfWriter()
    pdf.add_blank_page(width=100, height=100)
    pdf.write(output)
    assert upload(env, filename="sample.pdf", mime="application/pdf", content=output.getvalue()).status_code == 201
    assert upload(env, filename="sample.pdf", mime="application/pdf", content=b"%PDF-invalid").status_code == 422


def test_real_auth_registration_login_and_token_validation(env):
    client, db, users, patients, doctor, state, storage, ai = env
    from app.core.rate_limit import _buckets
    _buckets.clear()
    del app.dependency_overrides[get_current_user]
    body = {"email": "new-synthetic@example.com", "password": "SyntheticPassword2026!"}
    response = client.post("/api/v1/auth/register", json=body)
    assert response.status_code == 201, response.text
    assert response.json()["user"]["role"] == "patient"
    assert client.post("/api/v1/auth/register", json=body).status_code == 409
    assert client.post("/api/v1/auth/login", json={**body, "password": "wrong"}).status_code == 401
    response = client.post("/api/v1/auth/login", json=body)
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer " + token}).status_code == 200
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer invalid"}).status_code == 401
    from app.core.security import decode_access_token, hash_password, verify_password
    import jwt
    hashed = hash_password("SyntheticPassword2026!")
    assert hashed != "SyntheticPassword2026!" and verify_password("SyntheticPassword2026!", hashed)
    expired = jwt.encode({"sub": str(users[0].id), "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
                         settings.JWT_SECRET_KEY, algorithm="HS256")
    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(expired)


def test_auth_rate_limit(env, monkeypatch):
    from app.core.rate_limit import _buckets
    _buckets.clear()
    monkeypatch.setattr(settings, "AUTH_RATE_LIMIT", 1)
    client = env[0]
    body = {"email": "absent@example.com", "password": "wrong"}
    assert client.post("/api/v1/auth/login", json=body).status_code == 401
    response = client.post("/api/v1/auth/login", json=body)
    assert response.status_code == 429 and "retry-after" in response.headers
    _buckets.clear()


def test_doctor_profile_and_access_request_workflow(env):
    client, db, users, patients, doctor, state, storage, ai = env
    state["user"] = users[2]
    assert client.get("/api/v1/doctors/me").status_code == 200
    assert client.put("/api/v1/doctors/me", json={"specialization": "Synthetic"}).status_code == 200
    response = client.post("/api/v1/doctors/me/patient-requests", json={"patient_id": str(patients[0].id)})
    assert response.status_code == 201, response.text
    relationship = response.json()["id"]
    assert client.get("/api/v1/doctors/me/patients").json()["total"] == 0
    state["user"] = users[0]
    assert client.put(f"/api/v1/patients/me/doctor-requests/{relationship}", json={"status": "active"}).status_code == 200
    state["user"] = users[2]
    assert client.get("/api/v1/doctors/me/patients").json()["total"] == 1
    state["user"] = users[0]
    assert client.put(f"/api/v1/patients/me/doctor-requests/{relationship}", json={"status": "revoked"}).status_code == 200
    state["user"] = users[2]
    assert client.get("/api/v1/doctors/me/patients").json()["total"] == 0


def test_integrity_failure(env):
    response = upload(env)
    item = response.json()
    storage = env[6]
    storage.files[item["id"]] = b"tampered"
    assert env[0].get(f'/api/v1/documents/{item["id"]}/download').status_code == 502


def test_drive_folder_privacy(monkeypatch):
    from unittest.mock import MagicMock
    from app.services.file_storage import DriveStorage
    monkeypatch.setattr(settings, "GOOGLE_DRIVE_FOLDER_ID", "synthetic-folder")
    client = MagicMock()
    client.files().get().execute.return_value = {
        "id": "synthetic-folder", "mimeType": "application/vnd.google-apps.folder",
        "capabilities": {"canAddChildren": True}, "permissions": [{"type": "anyone"}]}
    with pytest.raises(RuntimeError, match="public"):
        DriveStorage(client).verify_folder()


def test_ai_transport_failure_and_schema(monkeypatch):
    import httpx
    from app.services.ai_client import AIClient
    def timeout(*args, **kwargs):
        raise httpx.ReadTimeout("synthetic timeout")
    monkeypatch.setattr(httpx.Client, "post", timeout)
    with pytest.raises(HTTPException) as error:
        AIClient().chat({"patient_id": str(uuid4()), "question": "synthetic"})
    assert error.value.status_code == 504
    monkeypatch.setattr(AIClient, "request", lambda *args, **kwargs: {"not_answer": "bad schema"})
    with pytest.raises(HTTPException) as error:
        AIClient().chat({})
    assert error.value.status_code == 502
