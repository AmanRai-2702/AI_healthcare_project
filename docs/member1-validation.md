# Validation record — 28 November 2026

## Passed

- 21 in-process service/route tests: `tests/test_member1_services.py`.
- Python compilation of backend application and migration modules.
- Import of the complete application and registered API routers.
- Alembic has one head (`c41b9f7a0123`); PostgreSQL migration SQL generated
  successfully from the initial revision through the new reports migration.

The passing tests cover valid image upload/download, bad MIME/extension/content,
size limits and filename cleanup; upload compensation after database failure;
download checksum integrity; patient isolation, doctor approval and revocation;
history create/update/list/delete and foreign-source rejection; analysis success
and failed status persistence; patient-scoped chat sources and atomic messages;
report snapshot persistence; real Argon2 hashing, JWT issuance and expiry;
doctor access workflow; authentication rate limiting; public Drive folder
rejection; AI timeout and malformed response handling.

## Not verified

- HTTP TestClient suite: blocked while Windows asyncio creates its loopback
  socket pair. No HTTP test pass is claimed. The transport tests remain provided.
- PDF validation and PDF download generation: pypdf/reportlab are unavailable in
  the execution environment and package download failed due to DNS/network
  restrictions. Both are listed in requirements; two HTTP PDF tests are provided.
- Live PostgreSQL migration execution, transaction behavior and row locking.
- Live OAuth Drive folder access, upload/list/download and token refresh.
- Real Member 2 OCR/NLP/X-ray service and Member 3 fusion/RAG integration.
- Production security, scalability, clinical accuracy or regulatory compliance.

Tests use synthetic data in isolated SQLite and fake storage/AI. The source
repository, original `.env`, credentials, database and Git branch were not
modified. No commit or push was performed.
