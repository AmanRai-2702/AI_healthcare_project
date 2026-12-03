"""Transport contract only. Medical models and RAG belong to Members 2 and 3."""
import httpx
from urllib.parse import urlparse
from fastapi import HTTPException
from pydantic import BaseModel, Field, ValidationError

from app.core.config import settings
from app.schemas.chat import ChatSourceReference


class AnalysisResult(BaseModel):
    model_name: str = Field(min_length=1, max_length=150)
    summary: str = Field(max_length=20000)
    result_data: dict = Field(default_factory=dict)


class RagResult(BaseModel):
    answer: str = Field(min_length=1, max_length=30000)
    sources: list[ChatSourceReference] = Field(default_factory=list, max_length=100)


class AIClient:
    def request(self, base_url, path, **kwargs):
        headers = {"Authorization": f"Bearer {settings.AI_SERVICE_TOKEN}"} if settings.AI_SERVICE_TOKEN else {}
        try:
            # Local service-to-service traffic must not be sent through a system proxy.
            local = urlparse(base_url).hostname in ('localhost', '127.0.0.1', '::1')
            with httpx.Client(timeout=settings.AI_TIMEOUT_SECONDS, follow_redirects=False, trust_env=not local) as client:
                response = client.post(base_url.rstrip("/") + path, headers=headers, **kwargs)
                response.raise_for_status()
                if len(response.content) > 2 * 1024 * 1024:
                    raise ValueError("Response too large")
                return response.json()
        except httpx.TimeoutException:
            raise HTTPException(504, "AI service timed out.")
        except httpx.HTTPStatusError as exc:
            try:
                detail = exc.response.json().get('detail', '')
            except (ValueError, AttributeError):
                detail = ''
            safe_prefixes = ('Configure OPENROUTER_', 'Configure GEMINI_', 'LLM credentials/', 'LLM quota,',
                             'LLM generation failed.', 'LLM provider timed out.', 'The model did not return valid evidence',
                             'RAG processing unavailable.', 'X-ray inference unavailable.', 'No readable text extracted.')
            if isinstance(detail, str) and detail.startswith(safe_prefixes):
                raise HTTPException(504 if exc.response.status_code == 504 else 502, detail[:500])
            raise HTTPException(502, 'AI service unavailable or returned an invalid response.')
        except (httpx.HTTPError, ValueError):
            raise HTTPException(502, "AI service unavailable or returned an invalid response.")

    def analyze(self, document, analysis_type, content):
        result = self.request(settings.AI_SERVICE_URL, "/v1/analyze", data={
            "document_id": str(document.id), "patient_id": str(document.patient_id),
            "analysis_type": analysis_type, "document_type": document.document_type,
        }, files={"file": (str(document.id), content, document.mime_type)})
        try:
            return AnalysisResult.model_validate(result)
        except ValidationError:
            raise HTTPException(502, "AI service returned an invalid analysis schema.")

    def chat(self, payload):
        result = self.request(settings.RAG_SERVICE_URL, "/v1/chat", json=payload)
        try:
            return RagResult.model_validate(result)
        except ValidationError:
            raise HTTPException(502, "RAG service returned an invalid response schema.")


def get_ai_client():
    return AIClient()
