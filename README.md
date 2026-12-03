# MedFusion - integrated AI healthcare project

MedFusion integrates the authenticated backend, PostgreSQL/Google Drive storage, medical document extraction, semantic retrieval, source-linked LLM answers, experimental X-ray inference, and patient/doctor portals.

## Start the actual project

From this directory:

```powershell
.\.venv\Scripts\python.exe scripts\run-demo.py
```

Open the exact address printed after **MedFusion is running**. Keep the terminal open. The launcher automatically avoids occupied ports and starts the backend and private AI service with matching authentication.

Normal mode uses your existing PostgreSQL database, Google Drive configuration, and the provider settings in `ai-service/.env`. The existing backend `.env` and database were preserved. Drive folder verification and upload were subsequently confirmed by the user in their own terminal/browser.

Restart the launcher after code or configuration changes. An older running process will continue serving its older application until restarted.

## Implemented features

| Area | Implementation |
| --- | --- |
| Accounts and access | Patient registration, JWT login, Argon2 hashing, patient isolation and doctor approval/revocation |
| Patient portal | Upload/download, saved analyses, structured measurements, chat/history, combined evidence, doctor access and report downloads |
| Doctor portal | Doctor login, access requests, approved-patient selection, shared documents/analyses/history, notes, profile editing and PDF reports |
| Storage | PostgreSQL metadata and private Google Drive files in normal mode; explicitly separate SQLite/files in rehearsal mode |
| Document extraction | Embedded PDF text; RapidOCR image/scanned-PDF extraction; optional Tesseract |
| Medical measurements | Rule-based extraction with source text, values and units; no invented reference ranges |
| Semantic RAG | Overlapping chunks, local sentence-transformer embeddings, persisted patient-scoped vectors, cosine retrieval and source references |
| Vector persistence | SQLite stores patient-scoped chunks and embedding vectors; no separate Chroma server is required for this integrated pipeline |
| LLM | OpenRouter and Gemini adapters, explicit provider selection, bounded timeouts and sanitized errors |
| Grounding | Backend-authorized context only; source ownership revalidation; model citation-number validation; missing-evidence responses |
| Orchestration | Actual LangGraph nodes: index -> retrieve -> fuse -> generate |
| X-ray inference | Supplied trained ResNet-18 checkpoint; normal/pneumonia class mapping and stored preprocessing metadata |
| Fusion | Explicit evidence-level aggregation of extracted measurements and experimental imaging outputs, preserving sources; not a trained fusion network |
| Reports | Saved snapshots with AI/review notices, downloadable PDFs |

### Configured models on this computer

- Generation provider: OpenRouter, using the model identifier supplied in the team's configuration.
- Semantic embeddings: the existing cached `sentence-transformers/all-MiniLM-L12-v2` model was verified and configured locally. No replacement model download was needed.
- X-ray: `ai-service/models/pneumonia_resnet18.pth`, reconstructed from the supplied extracted PyTorch archive and loaded with `weights_only=True`.
- The checkpoint explicitly defines `normal: 0`, `pneumonia: 1`, 224-pixel input and ImageNet normalization. These match the supplied training/inference code.
- Image OCR: RapidOCR with ONNX Runtime. Tesseract remains an alternative when installed.

No API keys are printed by diagnostics or committed to Git.

## Teacher demonstration

1. Register/sign in as a synthetic patient.
2. Download the sample report linked on Documents and upload it as `lab_report`.
3. Choose **Extract & analyze** and inspect text/measurements.
4. Open **Evidence chat** and ask: “What is my glucose value?” or “Summarize my findings.” The configured normal-mode provider generates an answer using retrieved evidence and citations.
5. Open **Combined evidence** to inspect source-preserving measurement/imaging aggregation.
6. Upload a permitted educational chest image as `chest_xray`, then analyze it. Outputs are experimental model scores, not clinical diagnoses.
7. Add a history note and generate/download the PDF report.
8. Demonstrate doctor access: doctor requests the patient's ID, patient approves, doctor reads shared records, patient revokes and new requests are denied.

For doctor setup and presentation details, see [docs/SHOWCASE.md](docs/SHOWCASE.md).

## Separate rehearsal options

Without external generation or cloud storage:

```powershell
.\.venv\Scripts\python.exe scripts\run-demo.py --offline
```

With isolated local storage but the configured live LLM:

```powershell
.\.venv\Scripts\python.exe scripts\run-demo.py --offline --live-ai
```

Offline mode uses `.demo-private/demo.db` and local uploads. Its accounts and files are separate from PostgreSQL/Drive. Index files are also separated between normal and rehearsal modes. These modes do not reset either database.

## Setup

The current computer already has the tested environment. For dependencies in a new checkout:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup-demo.ps1
```

Additional semantic/model dependencies on a fresh machine:

```powershell
.\.venv\Scripts\python.exe -m pip install sentence-transformers
```

Install a torch/torchvision pair compatible with that machine. The tested existing environment uses torch 2.11.0+cpu and torchvision 0.26.0. The X-ray checkpoint is a local model artifact ignored by Git; retain/provide it separately when moving machines.

Use `ai-service/.env.example` for configuration names. The actual provider key/model have been copied privately from the supplied integration configuration into this checkout's `ai-service/.env`. A local cached embedding path is configured there. Do not share that file.

If an existing PostgreSQL database is already at revision `c41b9f7a0123`, no schema rebuild is needed. This integration did not introduce a new PostgreSQL migration.

## Diagnostics

```powershell
.\.venv\Scripts\python.exe scripts\check-ai.py
.\.venv\Scripts\python.exe scripts\check-ai.py --live
.\.venv\Scripts\python.exe scripts\check-xray.py
.\.venv\Scripts\python.exe scripts\check-integration-storage.py
```

`check-ai.py --live` sends only a synthetic report fragment to the configured provider. `check-xray.py` uses a synthetic gray image to verify execution and finite outputs; it does not evaluate medical accuracy.

A full synthetic HTTP integration test starts and stops its own services:

```powershell
.\.venv\Scripts\python.exe scripts\run-demo.py --offline --live-ai --smoke --port 8050 --ai-port 8051
```

It creates isolated synthetic patient/doctor accounts and data, checks OCR and the supplied X-ray checkpoint, live RAG, persistence, PDFs, doctor approval/revocation, and cross-patient isolation. It does not prove live Drive behavior; that must be checked in normal mode with the user's local network permissions.

## Tests

```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest tests -q
cd ..\ai-service
..\.venv\Scripts\python.exe -m pytest tests/test_integration_contract.py tests/test_document_processing.py tests/test_integrated_rag.py tests/test_xray_analysis.py tests/test_xray_evaluation.py -q
cd ..\frontend
npm.cmd run lint
npm.cmd run build
```

Recorded current results: 44 backend tests passed; 32 focused AI/OCR/RAG/X-ray tests passed; frontend lint/build passed. Live OpenRouter generation using a synthetic report and actual checkpoint execution were verified separately. Legacy prototype tests targeting the unmounted direct AI routes/Chroma implementation are not the integrated contract suite.

The expanded two-service HTTP test also passed with **live OpenRouter generation and local semantic embeddings**: PDF extraction, real image OCR, actual checkpoint inference, saved results, evidence overview, chat/citations, report downloads, doctor login/approval/revocation and cross-patient isolation. Its storage was isolated local rehearsal storage; PostgreSQL/Drive were preserved.

### Real-document retrieval correction

Broad questions such as “what is my report” now retrieve the report sections even when those words have low similarity to its clinical content. Multiple chunks from the same source are retained. Generic follow-ups can use the previous user question. The model is instructed to identify and explain non-patient documents without treating coursework feature lists as patient measurements.

Parser v2 only accepts explicit values following a measurement label, preserves comma-separated values and percent units, and rejects bare reference ranges. The previously saved automatic extraction was corrected locally with a backup of the old derived output; the source document was unchanged. Current focused AI tests: **43 passed**.

`scripts/check-saved-report.py` performs a local-only check against the latest saved PostgreSQL report. Its optional `--live` flag sends retrieved report excerpts to the configured external provider and should only be used with explicit approval for that report. It prints result counts/status, not the report contents.

## Honest limitations

- This is an academic prototype, not a clinically validated medical product. A runnable checkpoint and a saved validation accuracy field do not establish diagnostic accuracy.
- LLM citation validation checks allowed references, not complete factual faithfulness. Review generated explanations against the report.
- Fusion is evidence aggregation; no trained neural fusion model was supplied or invented.
- The current context/index snapshot covers up to the latest 100 documents/records/completed analyses. Removed sources disappear on the next snapshot synchronization. Full historical ingestion and deletion lifecycle need additional design before production.
- Processing is synchronous; a durable background queue and automatic recovery after a crash remain future work.
- Password recovery, formal clinician-verification workflow, malware scanning, production deployment/hardening and comprehensive medical evaluation are not complete.
- Non-Latin PDFs need appropriate embedded fonts; default PDF rendering is intended for the English showcase.
- Browser pages are built/linted; automated verification is through HTTP, not a browser click-through.

## Main implementation files

- `backend/app/`: accounts, permissions, persistence, documents/history/chat/reports and evidence overview.
- `ai-service/app/api/integration.py`: private analysis and chat contracts.
- `ai-service/app/rag/integrated_index.py`: patient-scoped snapshots, vectors and retrieval.
- `ai-service/app/llm/integrated_client.py`: configured provider generation and citation/error handling.
- `ai-service/app/orchestration/integrated_workflow.py`: LangGraph workflow.
- `ai-service/app/multimodal_fusion/evidence.py`: evidence-level aggregation.
- `frontend/src/App.jsx`: patient portal.
- `frontend/src/pages/DoctorDashboard.jsx`: doctor portal.
- `scripts/run-demo.py`: combined launcher.

Keep `.env`, OAuth files, local databases, logs and model credentials out of Git. The original sibling integration folder was retained; this working application is in `AI_healthcare_project/`.
