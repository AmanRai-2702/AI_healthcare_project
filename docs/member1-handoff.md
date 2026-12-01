# Member 1 handoff and setup

This change set contains Member 1 backend work only. It does not implement the
frontend, OCR/NLP/X-ray models, embeddings, vector store, fusion or LangGraph.

## Install and run

Run PowerShell from the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
Set-Location backend
Copy-Item .env.example .env
# Edit .env with your local PostgreSQL URL, strong JWT secret and private Drive folder ID.
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

If `.env` already exists, preserve it and add only missing keys from the example.
Do not overwrite existing credentials. The new migration adds a reports table;
back up the development database before applying migrations. The prior migration
head was `adb62a078ac1`; the new head is `c41b9f7a0123`.

## Finish live Drive verification

1. Keep the existing `backend/secrets/google-oauth-client.json` and
   `google-drive-token.json` private. They were not copied into this change set.
2. Put the actual MedFusion_Storage folder ID into `backend/.env` as
   `GOOGLE_DRIVE_FOLDER_ID`. Do not put the full URL there.
3. From backend, run `python -m scripts.check_drive` using the installed environment.
4. If a token is missing/expired beyond refresh, run
   `python -m app.services.google_drive_service` locally to authorize. API requests
   never launch a browser or interactive OAuth dialog.
5. In Swagger, log in with synthetic patient credentials, upload a synthetic PNG
   or PDF, list metadata, and download the document. Compare returned bytes with
   the original. Confirm a different patient and revoked doctor receive 404.
6. Confirm the folder has no public/domain-wide sharing and only intended
   individual collaborators. The API never creates public Drive links.

## Integration still requiring team services

Set `AI_SERVICE_URL`, `RAG_SERVICE_URL` and optionally `AI_SERVICE_TOKEN`.
Members 2 and 3 must implement the contract in `member1-api-contract.md`.
Then test real OCR, X-ray and RAG requests end to end using synthetic data.
Contract adapters and fake-service tests do not prove live AI integration.

## Tests

From backend, run `python -m pytest tests -q`. Tests use an isolated SQLite
database with foreign keys enabled, fake private storage and fake AI responses.
Real password hashing/JWT authentication is separately tested. SQLite tests do
not verify PostgreSQL locking, deployment configuration or actual Drive access.
For restricted environments that cannot create loopback sockets, run
`python -m pytest tests/test_member1_services.py -q` to exercise the synchronous
service and route logic without the HTTP transport. This is not a substitute
for the complete HTTP test suite before integration.
Two PDF-specific tests require pypdf/reportlab. Install all requirements before
using PDF workflows. PDF rendering currently uses the default ReportLab font;
multilingual font embedding should be added before non-Latin report delivery.

## Security and operational limits

- Rotate the previously exposed JWT secret and synthetic doctor password locally.
  Changing the JWT secret invalidates existing access tokens. No secrets were
  read, copied or changed by this preparation.
- Public registration creates patient accounts only. Existing doctor provisioning
  remains a trusted local/admin operation; a public provisioning endpoint was not added.
- Hospital administrators do not automatically receive access to patient records.
- Audit entries store action/resource IDs, without clinical text or credentials.
  SQL parameter echo is disabled. Successful upload and metadata are committed
  together; failed metadata writes trigger Drive cleanup. Cleanup failures are
  logged with the opaque file ID for operator reconciliation.
- Reports preserve a generation-time snapshot of the latest 500 medical records
  and 500 completed analyses. They label AI findings and explicitly state that
  clinician verification is not recorded by this prototype.
- The authentication rate limiter is process-local, bounded to 10,000 IP buckets.
  Use a shared limiter/API gateway before multiple workers or public deployment.
- Analysis calls are synchronous; crashed processing attempts need reconciliation.
  Add a durable job queue before production-scale asynchronous processing.
- Password recovery is not included. Account recovery, malware scanning, full
  clinician verification and regulatory compliance require separate scope.
- Use synthetic/de-identified data. This prototype has not established compliance
  for storing real patient health records on personal Drive.

## Git review and push

The preparation does not commit, change branches, or push. In your original
repository, confirm you are on your own backend branch and review:

```powershell
git branch --show-current
git status --short
git diff --check
git diff -- backend docs/member1-api-contract.md docs/member1-handoff.md
```

Stage only the listed Member 1 changes, confirm secrets are ignored using
`git check-ignore backend/secrets/google-drive-token.json backend/.env`, then
commit and push your branch. Preserve all unrelated team changes.
