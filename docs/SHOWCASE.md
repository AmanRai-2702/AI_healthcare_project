# Teacher showcase guide

## Run the actual application

```powershell
.\.venv\Scripts\python.exe scripts\run-demo.py
```

Use the URL printed by the launcher. Normal mode uses existing PostgreSQL, private Google Drive, semantic retrieval and the configured external LLM. Restart the terminal process after changes. Offline accounts are separate from normal-mode accounts.

## Presentation sequence

1. Register/log in as a synthetic patient.
2. Upload the built-in synthetic report and choose Extract & analyze.
3. Show exact measurement values/units and saved analysis results.
4. Ask the evidence chat “What is my glucose value?” Show the generated explanation and supporting sources. Explain chunking, local embeddings, vector retrieval and the LLM separately.
5. Show Combined evidence. This aggregates measurements and experimental imaging evidence while preserving report dates and source IDs.
6. Upload a permitted educational X-ray example as chest_xray and analyze it. Explain that confidence scores are experimental model outputs, not clinically validated disease probabilities.
7. Add a history note; generate/download the PDF report.
8. Demonstrate doctor access approval and revocation.

Use synthetic reports and permitted educational images; do not use real patient information for the demo.

## Create a test doctor

Use an existing trusted doctor account if you already have one. Otherwise, from the project root:

```powershell
.\.venv\Scripts\python.exe backend\scripts\create_doctor.py
```

The command prompts privately for a password. It never promotes an existing patient account. For the separate rehearsal database add `--offline` (start rehearsal once to create its schema first).

1. Sign in as the doctor in a separate browser profile/window.
2. The patient can copy their patient ID from the Doctor access page.
3. Doctor requests that ID; patient approves the request.
4. Doctor refreshes access and selects the approved patient.
5. Review documents, analyses and history; add a doctor note or download a report.
6. Patient revokes access. New backend reads are denied; previously viewed snapshots are not remotely erased from browser memory.

## Models and workflow

- OpenRouter model: the supplied model setting, configured privately in ai-service/.env.
- Embeddings: existing cached MiniLM-L12; patient vectors are persisted in a SQLite index.
- OCR: RapidOCR/ONNX Runtime for images/scanned pages; embedded text extraction for text PDFs; Tesseract remains optional.
- X-ray: supplied ResNet-18 checkpoint, explicit normal/pneumonia order and normalization.
- LangGraph: index -> retrieve -> fuse -> generate.
- Fusion method: source-preserving evidence aggregation, not trained neural fusion.

## Verification and remaining work

The README contains current checks, diagnostic commands and limitations. In particular, do not claim clinical accuracy, formal doctor verification, production readiness, learned multimodal fusion or full historical indexing.

Your Drive folder check and application upload were confirmed locally after the configuration-path fix. The agent's network restrictions can still prevent its direct Drive check. The full automated AI/storage test uses an isolated rehearsal database/files; cloud storage and browser interactions should also be rehearsed manually before presenting.

If a provider key/model/quota fails, the application reports an error rather than silently substituting an extractive answer. `--offline` deliberately selects extractive answers; `--offline --live-ai` keeps separate storage while enabling the configured LLM.
