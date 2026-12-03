"""Checks the real /v1 service, without external APIs or model downloads."""
from io import BytesIO
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from reportlab.pdfgen.canvas import Canvas
from app.main import app


def sample_pdf():
    buffer = BytesIO()
    canvas = Canvas(buffer)
    canvas.drawString(50, 780, 'SYNTHETIC LAB REPORT - demo only')
    canvas.drawString(50, 750, 'Glucose: 95 mg/dL')
    canvas.drawString(50, 720, 'Hemoglobin: 13.5 g/dL')
    canvas.save()
    return buffer.getvalue()


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv('AI_SERVICE_TOKEN', 'synthetic-service-test-token')
    monkeypatch.setenv('LLM_PROVIDER', 'extractive')
    monkeypatch.setenv('RAG_EMBEDDING_MODE', 'tfidf')
    monkeypatch.setenv('RAG_INDEX_PATH',str(tmp_path / 'test-index.sqlite3'))
    with TestClient(app, headers={'Authorization': 'Bearer synthetic-service-test-token'}) as client:
        yield client


def test_requires_service_auth(client):
    assert client.post('/v1/chat', headers={'Authorization': 'Bearer wrong'}, json={'patient_id':str(uuid4()),'question':'summary'}).status_code == 401


def test_real_pdf_analysis_contract(client):
    r=client.post('/v1/analyze',data={'document_id':str(uuid4()),'patient_id':str(uuid4()),'document_type':'lab_report','analysis_type':'nlp'},files={'file':('uuid-filename',sample_pdf(),'application/pdf')})
    assert r.status_code == 200, r.text
    result=r.json()
    assert '95' in result['result_data']['text']
    assert any(f['name']=='glucose' and f['value']==95 for f in result['result_data']['findings'])


def test_chat_returns_only_provided_sources_and_refuses_missing_evidence(client):
    source=str(uuid4())
    data={'patient_id':str(uuid4()),'question':'What is my glucose?', 'context':{'analyses':[{'id':source,'result_data':{'text':'Glucose: 95 mg/dL'}}]}}
    r=client.post('/v1/chat',json=data)
    assert r.status_code == 200
    assert r.json()['sources'][0]['source_id']==source
    assert '95' in r.json()['answer']
    data['context']={}
    assert client.post('/v1/chat',json=data).json()['sources']==[]
    data['context']={'analyses':[{'id':source,'result_data':{'text':'Glucose: 95 mg/dL'}}]}
    data['question']='What is my potassium?'
    assert client.post('/v1/chat',json=data).json()['sources']==[]


def test_unimplemented_multimodal_is_explicit(client):
    r=client.post('/v1/analyze',data={'document_id':str(uuid4()),'patient_id':str(uuid4()),'document_type':'lab_report','analysis_type':'multimodal'},files={'file':('report.pdf',sample_pdf(),'application/pdf')})
    assert r.status_code==422


def test_untrusted_legacy_routes_are_not_exposed(client):
    assert client.get('/conversations/?patient_id=someone-else').status_code == 404
    assert client.post('/chat/',json={}).status_code == 404
