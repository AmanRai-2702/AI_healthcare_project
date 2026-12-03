
from fastapi.testclient import TestClient

from app.main import app
import app.api.documents as documents_api

import numpy as np
import app.api.images as images_api

client = TestClient(app)


def test_health_endpoint():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_document_upload_success(monkeypatch):
    def fake_process(file_path):
        return {
            "status": "success",
            "filename": "temporary.pdf",
            "file_type": ".pdf",
            "size_bytes": 100,
            "text": "Hemoglobin: 13.5 g/dL",
            "findings": [],
        }

    monkeypatch.setattr(
        documents_api,
        "process_medical_document",
        fake_process,
    )

    response = client.post(
        "/documents/process",
        files={
            "file": (
                "LabReport.pdf",
                b"%PDF-1.4 fake test content",
                "application/pdf",
            )
        },
    )

    assert response.status_code == 200
    assert response.json()["filename"] == "LabReport.pdf"
    assert response.json()["status"] == "success"


def test_unsupported_file_rejected():
    response = client.post(
        "/documents/process",
        files={
            "file": ("report.exe", b"test", "application/octet-stream")
        },
    )

    assert response.status_code == 400


def test_empty_file_rejected():
    response = client.post(
        "/documents/process",
        files={
            "file": ("report.pdf", b"", "application/pdf")
        },
    )

    assert response.status_code == 400


ANALYSIS_FORM = {
    "document_id": "d47f4ea2-b2e9-441c-bea4-634396625541",
    "patient_id": "f40fa70a-eb86-4c42-8af7-072cc720355a",
    "analysis_type": "ocr",
    "document_type": "lab_report",
}


def test_analyze_ocr_accepts_backend_upload_and_returns_contract(monkeypatch):
    import pymupdf

    monkeypatch.delenv("AI_SERVICE_TOKEN", raising=False)
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_text((72, 72), "Synthetic lab report\nHemoglobin: 13.5 g/dL")
        content = pdf.tobytes()

    response = client.post(
        "/v1/analyze",
        data=ANALYSIS_FORM,
        files={"file": (ANALYSIS_FORM["document_id"], content, "application/pdf")},
    )

    assert response.status_code == 200
    result = response.json()
    assert result["model_name"]
    assert result["summary"]
    assert "Hemoglobin: 13.5 g/dL" in result["result_data"]["text"]
    assert result["result_data"]["findings"]


def test_analyze_ocr_rejects_invalid_pdf(monkeypatch):
    monkeypatch.delenv("AI_SERVICE_TOKEN", raising=False)
    response = client.post(
        "/v1/analyze",
        data=ANALYSIS_FORM,
        files={"file": (ANALYSIS_FORM["document_id"], b"not a PDF", "application/pdf")},
    )

    assert response.status_code == 422


def test_analyze_ocr_verifies_configured_service_token(monkeypatch):
    monkeypatch.setenv("AI_SERVICE_TOKEN", "test-service-token")
    upload = {"file": (ANALYSIS_FORM["document_id"], b"test", "image/gif")}

    response = client.post("/v1/analyze", data=ANALYSIS_FORM, files=upload)
    assert response.status_code == 401

    response = client.post(
        "/v1/analyze",
        data=ANALYSIS_FORM,
        files=upload,
        headers={"Authorization": "Bearer test-service-token"},
    )
    assert response.status_code == 415


def test_analyze_ocr_rejects_other_analysis_types(monkeypatch):
    monkeypatch.delenv("AI_SERVICE_TOKEN", raising=False)
    response = client.post(
        "/v1/analyze",
        data={**ANALYSIS_FORM, "analysis_type": "xray"},
        files={"file": (ANALYSIS_FORM["document_id"], b"test", "image/png")},
    )

    assert response.status_code == 422


def test_xray_preprocess_api_success(monkeypatch):
    def fake_preprocess(image_path, image_size, channels):
        return np.zeros((3, 224, 224), dtype=np.float32)

    monkeypatch.setattr(
        images_api,
        "preprocess_xray",
        fake_preprocess,
    )

    response = client.post(
        "/images/preprocess",
        files={
            "file": (
                "chest-example.png",
                b"fake image content",
                "image/png",
            )
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["filename"] == "chest-example.png"
    assert data["image_shape"] == [3, 224, 224]
    assert data["diagnosis"] is None


def test_xray_preprocess_api_invalid_image(monkeypatch):
    def fake_preprocess(*args, **kwargs):
        raise ValueError("Invalid image.")

    monkeypatch.setattr(
        images_api,
        "preprocess_xray",
        fake_preprocess,
    )

    response = client.post(
        "/images/preprocess",
        files={
            "file": (
                "broken.png",
                b"fake image content",
                "image/png",
            )
        },
    )

    assert response.status_code == 422