import uuid
import logging
from functools import lru_cache
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status

from app.schemas.training import TrainingRequest, TrainingResponse
from app.schemas.chat import ChatMessage # Re-using this schema for history
from app.services.llm_service import LLMService
from app.services.rag_service import RAGService
from app.services.training_service import TrainingService
from app.services.training_store import sessions, TrainingSession

router = APIRouter()
logger = logging.getLogger(__name__)

# --- Dependency Injection ---
@lru_cache()
def get_llm_service():
    return LLMService()

@lru_cache()
def get_rag_service():
    return RAGService()

def get_training_service(
    llm: LLMService = Depends(get_llm_service),
    rag: RAGService = Depends(get_rag_service)
) -> TrainingService:
    return TrainingService(llm, rag)


@router.post("/interact", response_model=TrainingResponse)
async def training_interaction(
    request: TrainingRequest,
    service: TrainingService = Depends(get_training_service)
):
    """
    Керує тренувальною сесією.
    - Якщо `session_id` не надано, створює нову сесію.
    - Якщо `session_id` надано, продовжує існуючу.
    """
    if not request.session_id:
        # --- Створення нової сесії ---
        ai_message, initial_history = await service.start_session(request.topic)
        
        new_session = TrainingSession()
        new_session.messages = initial_history
        sessions[new_session.id] = new_session
        
        logger.info(f"[TRAINING] New session created with ID: {new_session.id}")
        return TrainingResponse(message=ai_message, session_id=new_session.id)
    else:
        # --- Продовження існуючої сесії ---
        session = sessions.get(request.session_id)
        if not session:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Training session not found")
        
        ai_message, updated_history = await service.continue_session(request.user_message, session.messages)
        
        session.messages = updated_history
        
        logger.info(f"[TRAINING] Continued session with ID: {session.id}")
        return TrainingResponse(message=ai_message, session_id=session.id)


@router.get("/{session_id}", response_model=List[ChatMessage])
def get_session_history(session_id: uuid.UUID):
    """Отримати повну історію повідомлень тренувальної сесії."""
    session = sessions.get(session_id)
    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Training session not found")
    return [ChatMessage(role=msg["role"], content=msg["content"]) for msg in session.messages]


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_session(session_id: uuid.UUID):
    """Завершити та видалити тренувальну сесію."""
    if session_id in sessions:
        del sessions[session_id]
        logger.info(f"[TRAINING] Session deleted: {session_id}")
        return
    else:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Training session not found")