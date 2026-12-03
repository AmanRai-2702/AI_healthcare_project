# Integrated AI service

See the root README and docs/SHOWCASE.md. The active routes are private POST /v1/analyze and POST /v1/chat. Legacy unauthenticated prototype routes are unmounted.

Dependencies: requirements-rag.txt, plus sentence-transformers and compatible torch/torchvision when using local semantic and X-ray models. Settings belong in ai-service/.env; never commit keys.

The active RAG implementation uses integrated_index.py, integrated_client.py and orchestration/integrated_workflow.py. It synchronizes a bounded authorized context, persists patient-scoped chunks/vectors, retrieves evidence and generates answers through the selected provider. It does not require the older Chroma prototype module.

Scanned-image OCR uses RapidOCR with optional Tesseract. The supplied X-ray checkpoint is installed locally under models/pneumonia_resnet18.pth and remains an experimental classifier. Evidence fusion aggregates source-linked measurements/imaging without inferring a diagnosis.
