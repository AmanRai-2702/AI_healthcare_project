from fastapi import HTTPException
from sqlalchemy import select

from app.models import Conversation, ChatMessage, Document, MedicalRecord, Analysis
from app.services.audit_service import audit
from app.services.unit_of_work import commit


def conversation_access(db, patient_id, conversation_id):
    row = db.get(Conversation, conversation_id)
    if row is None or row.patient_id != patient_id:
        raise HTTPException(404, "Conversation not found.")
    return row


def validate_sources(db, patient_id, sources):
    for source in sources:
        if source.source_type == "analysis":
            valid = db.scalar(select(Analysis.id).join(Document).where(
                Analysis.id == source.source_id, Document.patient_id == patient_id))
        else:
            model = Document if source.source_type == "document" else MedicalRecord
            valid = db.scalar(select(model.id).where(model.id == source.source_id, model.patient_id == patient_id))
        if valid is None:
            raise HTTPException(502, "RAG service returned a source outside the patient's available records.")


def send_message(db, patient, data, ai):
    if not data.message.strip():
        raise HTTPException(422, "Message cannot be blank.")
    conversation = conversation_access(db, patient.id, data.conversation_id) if data.conversation_id else None
    # Supply a bounded context; patient identity always comes from authentication.
    documents = list(db.scalars(select(Document).where(Document.patient_id == patient.id)
                                .order_by(Document.uploaded_at.desc()).limit(100)))
    records = list(db.scalars(select(MedicalRecord).where(MedicalRecord.patient_id == patient.id)
                              .order_by(MedicalRecord.recorded_at.desc()).limit(100)))
    analyses = list(db.scalars(select(Analysis).join(Document).where(
        Document.patient_id == patient.id, Analysis.status == "completed")
        .order_by(Analysis.created_at.desc()).limit(100)))
    previous = []
    if conversation:
        previous = list(reversed(list(db.scalars(select(ChatMessage).where(
            ChatMessage.conversation_id == conversation.id).order_by(ChatMessage.created_at.desc(), ChatMessage.id).limit(20)))))
    result = ai.chat({
        "patient_id": str(patient.id), "question": data.message,
        "conversation_id": str(conversation.id) if conversation else None,
        "messages": [{"role": m.role, "content": m.content} for m in previous],
        "context": {
            "documents": [{"id": str(d.id), "document_type": d.document_type,
                           "original_filename": d.original_filename,
                           "clinical_date": d.clinical_date.isoformat() if d.clinical_date else None} for d in documents],
            "medical_records": [{"id": str(r.id), "record_type": r.record_type,
                                 "recorded_at": r.recorded_at.isoformat(), "structured_data": r.structured_data} for r in records],
            "analyses": [{"id": str(a.id), "document_id": str(a.document_id),
                          "created_at": a.created_at.isoformat(),
                          "summary": a.summary, "result_data": a.result_data} for a in analyses],
        },
    })
    validate_sources(db, patient.id, result.sources)
    if conversation is None:
        conversation = Conversation(patient_id=patient.id, title=data.message[:100])
        db.add(conversation)
        db.flush()
    from datetime import datetime, timezone
    conversation.updated_at = datetime.now(timezone.utc)
    user_message = ChatMessage(conversation_id=conversation.id, role="user", content=data.message)
    response = ChatMessage(conversation_id=conversation.id, role="assistant", content=result.answer,
                           source_references=[s.model_dump(mode="json") for s in result.sources])
    db.add_all([user_message, response])
    audit(db, patient.user_id, "chat.send", "conversation", conversation.id)
    commit(db)
    db.refresh(response)
    return {"conversation_id": conversation.id, "message": response}
