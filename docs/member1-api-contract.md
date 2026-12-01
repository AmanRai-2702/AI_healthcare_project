# Member 1 backend integration contract

All application routes use `/api/v1`. Send `Authorization: Bearer <access_token>`.
Patient resource routes permit the owning patient or a doctor with an **active**
doctor-patient relationship. Pending/revoked doctors, other patients and hospital
administrators cannot access these resources. Unknown and unauthorized resource
IDs return 404. Chat routes permit patients only.

## Application endpoints

| Method | Path | Body / response |
|---|---|---|
| POST | /auth/register | JSON email/password; patient registration only |
| POST | /auth/login | JSON email/password; JWT and account |
| GET | /auth/me | Authenticated account |
| GET, PUT | /patients/me | Own patient profile |
| GET | /patients/{patient_id} | Authorized patient profile |
| GET, PUT | /doctors/me | Own doctor profile |
| POST | /doctors/me/patient-requests | JSON patient_id; pending relationship |
| GET | /patients/me/doctor-requests | Own doctor requests |
| PUT | /patients/me/doctor-requests/{relationship_id} | JSON status: active or revoked |
| GET | /doctors/me/patients | Active relationships only |
| POST | /patients/{patient_id}/documents | Multipart file, document_type, optional clinical_date (YYYY-MM-DD) |
| GET | /patients/{patient_id}/documents | Metadata list; limit/offset |
| GET | /documents/{document_id} | Metadata without private storage IDs |
| GET | /documents/{document_id}/download | Authenticated attachment |
| GET | /patients/{patient_id}/history | Chronological records, total_records, limit/offset |
| POST | /patients/{patient_id}/history | patient_id, record_type, structured_data, optional source_document_id and recorded_at |
| PUT | /history/{record_id} | structured_data and/or recorded_at |
| DELETE | /history/{record_id} | 204; audit entry retained |
| POST | /documents/{document_id}/analyses | JSON analysis_type: ocr, nlp, xray or multimodal |
| GET | /documents/{document_id}/analyses | Most recent 100 analysis attempts |
| GET | /analyses/{analysis_id} | Status, model_name, summary, result_data, error_message |
| POST | /chat | JSON message, optional conversation_id |
| GET | /chat/conversations | Own conversations; limit/offset |
| GET | /chat/conversations/{conversation_id} | Own conversation and messages; limit/offset |
| POST | /patients/{patient_id}/reports | Creates immutable report snapshot; returns report id |
| GET | /reports/{report_id}/download | Authorized generated PDF attachment |

History `recorded_at` accepts timezone-aware ISO 8601 timestamps. When absent,
the database supplies the timestamp. `patient_id` in a history creation body
must match the URL. Source documents must belong to the same patient. Record
creation does not imply clinician verification; the current schema has no
verification workflow. PDF reports explicitly state this limitation.

Documents accept structurally valid, unencrypted PDFs and verified PNG/JPEG
images, with matching extensions and MIME types. Default maximum size is 20 MiB.
Validation is not a malware scanner. Drive files inherit the configured folder's
permissions; use a dedicated folder with only intended individual collaborators.

## Member 2 / document analysis service

Implement `POST {AI_SERVICE_URL}/v1/analyze`, accepting multipart:

- `document_id`: UUID assigned by backend.
- `patient_id`: patient UUID resolved by backend authorization.
- `document_type`: prescription, lab_report, medical_report, chest_xray or other.
- `analysis_type`: ocr, nlp, xray or multimodal.
- `file`: original bytes and original MIME type; UUID filename avoids disclosure.

Successful JSON response:

```json
{
  "model_name": "your-real-model-and-version",
  "summary": "AI-assisted summary requiring clinician review",
  "result_data": {"text": "extracted text", "findings": []}
}
```

The backend creates a processing analysis, calls the service synchronously,
then stores a completed or failed result. It does not run an invented medical
model. Upstream errors return 502; timeout returns 504. Failure detail includes
`analysis_id` so callers can retrieve the failed attempt. Storage errors return
503 and also leave a failed analysis record. Default AI timeout is 60 seconds.
If the API process dies during analysis, processing rows require operational
reconciliation before retrying; durable jobs/restart recovery remain future work.

## Member 3 / RAG and fusion service

Implement `POST {RAG_SERVICE_URL}/v1/chat`, accepting JSON:

```json
{
  "patient_id": "backend-authorized-patient-uuid",
  "conversation_id": null,
  "question": "What information is in my latest report?",
  "messages": [{"role": "user", "content": "previous question"}],
  "context": {"documents": [], "medical_records": [], "analyses": []}
}
```

Context carries the most recent 100 documents (IDs/types/dates), 100 structured
medical records and 100 completed analyses. The latest 20 conversation messages
are supplied. Raw original files and Drive tokens are never sent in this request.
Document extraction and analysis results should be used for vector ingestion;
Member 3 must enforce the same patient filter in the vector database and during
fusion. Historical records outside the bounded request require a separately
agreed authenticated ingestion/pagination mechanism; full vector indexing is
Member 3's work and is not implemented by these backend adapters.

Return:

```json
{
  "answer": "A response grounded in the available records, or an explanation that evidence is missing.",
  "sources": [
    {"source_type": "document", "source_id": "same-patient-document-uuid", "title": "Report", "excerpt": "Supporting text"}
  ]
}
```

Allowed source types are document, medical_record and analysis. The backend
validates that each source exists and belongs to this patient before saving
either chat message. Another patient's conversation ID or source is rejected.
This validates source ownership, not clinical correctness or faithfulness.

Both upstream services receive `Authorization: Bearer {AI_SERVICE_TOKEN}` when
configured. Services must verify it. Keep services on a trusted private network
or authenticated TLS connections. Never expose these adapters as public AI
endpoints without service authentication.
