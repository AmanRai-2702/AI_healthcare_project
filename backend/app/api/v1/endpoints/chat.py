from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_patient
from app.db.session import get_db
from app.models import Patient, Conversation, ChatMessage
from app.schemas.chat import ChatMessageCreate, ChatResponse, ConversationResponse, ConversationHistoryResponse
from app.services.ai_client import get_ai_client
from app.services.audit_service import audit_read
from app.services.chat_service import send_message, conversation_access

router = APIRouter(tags=["Patient chat"])


@router.post("/chat", response_model=ChatResponse)
def chat(data: ChatMessageCreate, patient: Patient = Depends(get_current_patient),
         db: Session = Depends(get_db), ai=Depends(get_ai_client)):
    return send_message(db, patient, data, ai)


@router.get("/chat/conversations", response_model=list[ConversationResponse])
def conversations(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0),
                  patient: Patient = Depends(get_current_patient), db: Session = Depends(get_db)):
    rows = list(db.scalars(select(Conversation).where(Conversation.patient_id == patient.id)
                .order_by(Conversation.updated_at.desc(), Conversation.id).limit(limit).offset(offset)))
    audit_read(db, patient.user_id, "chat.list", "patient", patient.id)
    return rows


@router.get("/chat/conversations/{conversation_id}", response_model=ConversationHistoryResponse)
def conversation_history(conversation_id: UUID, limit: int = Query(100, ge=1, le=200),
                         offset: int = Query(0, ge=0), patient: Patient = Depends(get_current_patient),
                         db: Session = Depends(get_db)):
    row = conversation_access(db, patient.id, conversation_id)
    messages = list(db.scalars(select(ChatMessage).where(ChatMessage.conversation_id == row.id)
                    .order_by(ChatMessage.created_at, ChatMessage.id).limit(limit).offset(offset)))
    audit_read(db, patient.user_id, "chat.read", "conversation", row.id)
    return {"conversation": row, "messages": messages}
