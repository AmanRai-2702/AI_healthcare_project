# MedFusion — AI Healthcare Project

MedFusion is a team project for managing patient documents, medical history, AI-assisted document analysis, and questions grounded in patient records.

This README describes the code available in this repository on 1 December 2026 and how Members 2 and 3 should integrate with Member 1's backend.

## 1. Current implementation status

**Member 1's backend is implemented. The real AI pipelines and frontend are not implemented in this checkout.** Backend adapters exist for calling the other members' services; this does not mean those services have been integrated or validated.

| Component | Current status |
| --- | --- |
| FastAPI application and versioned routes | Implemented under `backend/` |
| PostgreSQL models and Alembic migrations | Implemented; live database behavior needs environment-specific verification |
| Authentication and patient/doctor access control | Implemented |
| Google Drive document storage | Implemented; upload/download and folder visibility were confirmed by the user in the earlier project session; not rechecked for this README |
| Medical history management | Implemented |
| Analysis request handling and result storage | Implemented; real analysis requires Member 2's service |
| Patient chat and source ownership validation | Implemented; real answers require Member 3's service |
| Report snapshots and PDF generation code | Implemented; see validation limitations below |
| OCR, medical NLP, X-ray inference | Empty scaffold in `ai-service/`; Member 2 integration pending |
| RAG, vector indexing, fusion, orchestration | Empty scaffold in `ai-service/`; Member 3 integration pending |
| Frontend | Placeholder directory; no working UI in this checkout |
| Root Docker Compose and launcher scripts | Empty placeholders; not a working startup method |

## 2. What Member 1 has implemented

### Accounts and access control

- Patient registration, login, Argon2 password hashing, and JWT authentication.
- Current-account lookup and patient/doctor profile endpoints.
- Public registration creates patient accounts only. Doctor accounts require trusted provisioning outside public registration.
- Doctor requests to access a patient; patients approve or revoke the relationship.
- Patient resources are accessible to the owning patient or a doctor with an active relationship.
- Other patients, pending/revoked doctors, and hospital administrators do not automatically receive patient-record access.
- Unauthorized or unknown patient resource IDs return 404. Chat endpoints are patient-only.

### Document storage

- Upload, list metadata, retrieve metadata, and authenticated download.
- PDF, PNG, and JPEG validation, including extension/MIME/content checks. Encrypted PDFs are rejected.
- Default upload limit: 20 MiB.
- Private Google Drive storage with OAuth and a configured folder ID.
- File integrity checking on download and cleanup if metadata persistence fails after upload.
- API responses do not expose private Drive storage IDs or create public file links.

### Patient history

- Create, list, update, and delete structured medical records.
- Chronological history with pagination.
- Checks that a source document belongs to the same patient.
- Audit entries for relevant operations.

### Analysis integration

- Accepts `ocr`, `nlp`, `xray`, and `multimodal` analysis requests.
- X-ray analysis requires a document whose type is `chest_xray`.
- Creates an analysis record, retrieves document bytes, calls the configured AI service, and persists success or failure.
- Stores model name, summary, structured results, timestamps, and failure status.
- Rejects a second analysis while that document has a pending/processing attempt.
- Upstream invalid/unavailable responses return 502; timeouts return 504; storage failures return 503.
- Failed attempts remain retrievable using the returned analysis ID.
- Analysis currently runs synchronously; no durable background queue is implemented.

### Chat integration

- Stores patient conversations, user messages, assistant replies, and source references.
- Builds patient-specific context for Member 3's RAG service.
- Checks every returned source ID against database ownership before saving messages.
- Saves the user/assistant message pair together after successful validation.
- Does not yet implement retrieval, embeddings, an LLM, or medical reasoning.

### Reports and supporting infrastructure

- Creates immutable generation-time report snapshots and exposes authorized PDF downloads.
- Snapshots include up to the latest 500 medical records and 500 completed analyses.
- Reports identify AI findings and state that clinician verification is not recorded by this prototype.
- SQLAlchemy persistence, Alembic migrations, audit logging, bounded process-local authentication rate limiting, and private-response headers.
- Test suites and integration handoff documents.

## 3. Team responsibilities and code ownership

The Member 2 and Member 3 responsibilities below follow the existing backend integration handoff.

| Owner | Work area | Integration responsibility |
| --- | --- | --- |
| Member 1 — your work | `backend/` | Authentication, authorization, database, Drive storage, history, API adapters, chat persistence, reports |
| Member 2 | `ai-service/app/document_processing/`, `ai-service/app/xray_analysis/` | OCR, text cleaning, medical extraction, X-ray preprocessing and real model inference |
| Member 3 | `ai-service/app/rag/`, `ai-service/app/multimodal_fusion/`, `ai-service/app/orchestration/` | Patient-scoped indexing/retrieval, grounded answers with sources, fusion, workflow orchestration |
| Shared AI entry points | `ai-service/app/main.py`, `config.py`, `api/`, `common/` | Agree on ownership before merging; wire both members' modules into runnable endpoints |
| Frontend owner — to be assigned | `frontend/` | Connect UI to the authenticated backend APIs |

The AI-service folders currently contain zero-byte Python files. Their names describe intended structure, not completed functionality.

## 4. How the components connect

1. The user logs in through the backend and receives an access token.
2. The user uploads a document through the backend; the file goes to Drive and metadata goes to PostgreSQL.
3. The backend authorizes an analysis request and sends the file bytes to Member 2's AI endpoint.
4. Member 2 returns an analysis result; the backend stores it against the original document.
5. For a chat question, the backend supplies authorized context to Member 3's RAG endpoint.
6. Member 3 retrieves same-patient evidence, optionally uses fused findings, and returns an answer with source IDs.
7. The backend validates source ownership and saves the conversation.
8. Reports use the persisted medical records and completed analyses.

The frontend should call the backend. Drive credentials and database credentials stay on the server.

## 5. Member 2: exact analysis integration contract

Implement:

```text
POST {AI_SERVICE_URL}/v1/analyze
Content-Type: multipart/form-data
```

| Multipart field | Expected value |
| --- | --- |
| `document_id` | UUID assigned by the backend |
| `patient_id` | Patient UUID authorized by the backend |
| `document_type` | `prescription`, `lab_report`, `medical_report`, `chest_xray`, or `other` |
| `analysis_type` | `ocr`, `nlp`, `xray`, or `multimodal` |
| `file` | Original bytes and MIME type; backend uses a UUID filename |

Return successful JSON in this envelope:

```json
{
  "model_name": "actual-model-name-and-version",
  "summary": "AI-assisted summary requiring clinician review",
  "result_data": {
    "text": "extracted document text",
    "findings": []
  }
}
```

`model_name`, `summary`, and `result_data` must match the backend adapter in `backend/app/services/ai_client.py`. Agree with Member 3 on the contents of `result_data` so extraction and findings can be indexed without incompatible field names.

Member 2 should deliver runnable endpoints, dependencies, model-loading instructions, model artifact references, synthetic examples, and tests. Do not silently substitute fabricated predictions when a model fails to load.

For `multimodal`, Members 2 and 3 must agree how the analysis endpoint invokes fusion and obtains additional same-patient inputs. The current backend request sends one document file; it does not automatically gather all patient images and documents for fusion.

## 6. Member 3: exact RAG integration contract

Implement:

```text
POST {RAG_SERVICE_URL}/v1/chat
Content-Type: application/json
```

Example request shape:

```json
{
  "patient_id": "backend-authorized-patient-uuid",
  "conversation_id": null,
  "question": "What information is in my latest report?",
  "messages": [],
  "context": {
    "documents": [],
    "medical_records": [],
    "analyses": []
  }
}
```

The backend supplies up to 100 recent documents, 100 medical records, 100 completed analyses, and the latest 20 conversation messages. Documents contain IDs, types, and clinical dates; medical records contain structured data; analyses contain summaries and structured results. Original files and Drive tokens are not included.

Return:

```json
{
  "answer": "An answer grounded in available records, or an explanation that evidence is missing.",
  "sources": [
    {
      "source_type": "document",
      "source_id": "same-patient-document-uuid",
      "title": "Report",
      "excerpt": "Supporting text"
    }
  ]
}
```

Allowed source types: `document`, `medical_record`, and `analysis`. Use actual backend IDs, not vector chunk IDs or invented references.

Member 3 must implement patient filtering during indexing, retrieval, and fusion. The backend source check is an additional ownership check; it does not establish that the answer is factually supported.

There is no implemented automatic vector-ingestion hook. Agree on an ingestion mechanism for completed analysis outputs, duplicate handling, updates/deletions, and older history outside the bounded request context. If historical pagination or an internal ingestion endpoint is needed, coordinate a backend change rather than assuming it already exists.

## 7. How to merge Members 2 and 3 with your work

### Step 1 — Freeze the API contracts

Review `docs/member1-api-contract.md` together. Keep `/v1/analyze`, `/v1/chat`, field names, UUID references, and response envelopes compatible. The broader `contracts/` directory exists, but its files are currently empty placeholders; it is not a validated schema source.

### Step 2 — Prepare each contribution

Each member should commit their own module changes on their feature branch and provide:

- Dependency versions and environment-variable examples without secrets.
- Model/vector-store setup and startup commands.
- Synthetic request/response examples and passing tests.
- Any required backend/schema changes listed explicitly.

Member 2 and Member 3 should coordinate edits to shared entry points and dependency files. Avoid replacing Member 1's backend, migrations, or local configuration with another member's copy.

### Step 3 — Integrate in a separate branch

Start with a clean working tree, or commit your current work first. Fetch the team branches and create an integration branch from the agreed backend baseline:

```powershell
git status --short
git fetch origin
git switch -c integration/team-merge
```

Then merge Member 2's actual remote branch and resolve/test it before merging Member 3's actual remote branch:

```text
git merge origin/<member-2-branch>
git merge origin/<member-3-branch>
```

Replace the placeholders with actual branch names. These commands describe the future integration procedure; no branches were merged while writing this README.

Resolve shared AI-service conflicts by preserving both routers and both sets of dependencies. Review migrations together if either contribution changes persistence; do not edit already-applied migration history.

### Step 4 — Wire service configuration

Configure `backend/.env`:

```dotenv
AI_SERVICE_URL=http://localhost:8001
RAG_SERVICE_URL=http://localhost:8001
AI_TIMEOUT_SECONDS=60
AI_SERVICE_TOKEN=SET_A_SHARED_PRIVATE_SERVICE_TOKEN
```

Both URLs can point to one AI service if it exposes both routes. Separate services can use different base URLs/ports. The backend appends `/v1/analyze` and `/v1/chat`; do not append these paths to the configured base URLs.

When configured, the backend sends `Authorization: Bearer <AI_SERVICE_TOKEN>` to both services. Each service must verify that token. Keep these services private or use authenticated TLS connections.

### Step 5 — Verify end to end

Use synthetic documents and at least two separate patient accounts:

1. Register/login, upload a document, and confirm authenticated download matches it.
2. Analyze a report using the real Member 2 pipeline and inspect the stored result.
3. Analyze a `chest_xray` document using the actual X-ray model.
4. Ask a question through the backend and verify Member 3 returns evidence-linked sources.
5. Confirm another patient's documents and vector entries never appear in answers.
6. Approve a doctor, verify access, revoke the relationship, and verify access is denied.
7. Check service failures/timeouts persist a failed analysis and return the documented status.
8. Generate/download a PDF and inspect the saved findings and verification labels.
9. Test ingestion changes/deletions and agreed multimodal workflow before claiming those integrations complete.

## 8. Run the existing backend locally

Requirements: Python with the backend dependencies, PostgreSQL, and private Google OAuth credentials for Drive workflows.

From the repository root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
Set-Location backend
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Edit `backend/.env` with your local `DATABASE_URL`, a strong `JWT_SECRET_KEY`, and `GOOGLE_DRIVE_FOLDER_ID`. Preserve existing credentials. Back up an existing development database before applying migrations.

From `backend/`:

```powershell
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Open [Swagger UI](http://localhost:8000/docs). Application API routes use `/api/v1` and authenticated requests use `Authorization: Bearer <access_token>`.

For initial Drive authorization, keep `google-oauth-client.json` in `backend/secrets/`, then run from `backend/`:

```powershell
..\.venv\Scripts\python.exe -m app.services.google_drive_service
..\.venv\Scripts\python.exe -m scripts.check_drive
```

Keep the OAuth token and client file private. `GOOGLE_DRIVE_FOLDER_ID` is the folder ID, not its full URL. Use a dedicated private folder.

The AI service cannot currently be started successfully from this scaffold: its entry point is empty. Members 2 and 3 must supply the runnable application and dependency instructions.

## 9. Testing and evidence

From `backend/`, using the installed development environment:

```powershell
..\.venv\Scripts\python.exe -m pytest tests -q
```

For restricted environments where HTTP tests cannot create loopback sockets:

```powershell
..\.venv\Scripts\python.exe -m pytest tests/test_member1_services.py -q
```

The recorded validation in `docs/member1-validation.md` reports 21 passing in-process tests, successful backend compilation/import, and one Alembic head (`c41b9f7a0123`) as of 28 November 2026. These are historical results, not a fresh test run for this README.

That record explicitly leaves HTTP transport tests, PDF workflows, live PostgreSQL behavior, live Drive operations, and real AI integration unverified in that execution environment. The user subsequently confirmed document upload/download and folder visibility in the previous project conversation; that does not establish every remaining integration check.

Tests using SQLite and fake AI/storage responses do not prove that PostgreSQL, Google Drive, or actual models work together. Run the real integration checks after merging.

## 10. Remaining work and practical limits

- Complete and merge Member 2's OCR/NLP/X-ray pipelines.
- Complete and merge Member 3's RAG, vector ingestion, fusion, and orchestration.
- Implement and connect the frontend; configure backend CORS if the UI runs on a separate browser origin.
- Verify the complete stack with real services and synthetic data.
- Add durable job processing/recovery for interrupted analysis if required.
- Add appropriate fonts before delivering non-Latin PDF reports; current rendering uses a default ReportLab font.
- Password recovery, malware scanning, clinician verification workflow, shared multi-worker rate limiting, and production deployment remain separate work.
- Use synthetic or de-identified records for project testing. This prototype has not established clinical accuracy or regulatory compliance for real patient use.

## 11. Useful project references

- [Detailed backend API and AI contracts](docs/member1-api-contract.md)
- [Member 1 setup and handoff](docs/member1-handoff.md)
- [Recorded validation and limitations](docs/member1-validation.md)
- Backend entry point: `backend/app/main.py`
- AI transport adapter: `backend/app/services/ai_client.py`
- RAG context and source checks: `backend/app/services/chat_service.py`

**Completion criterion:** the merged project is ready for a team demo when the backend, real AI services, storage/database, and UI work together and the end-to-end checks pass. Folder structure and fake-service tests alone do not establish completion.
