import logging
import uuid
from functools import lru_cache
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List


from app.core.config import settings
from app.schemas.chat import QuestionRequest, AnswerResponse, ChatMessage, ChatSummary
from app.services.llm_service import LLMService
from app.services.rag_service import RAGService
from app.services.chat_service import ChatService
from app.api.deps import get_db

router = APIRouter()
logger = logging.getLogger(__name__)

@lru_cache()
def get_llm_service():
    return LLMService()

@lru_cache()
def get_rag_service():
    return RAGService()

def get_chat_service(db: Session = Depends(get_db)):
    return ChatService(db)


@router.get("/", response_model=List[ChatSummary])
def get_all_chats(
    chat_service: ChatService = Depends(get_chat_service)
):
    """Отримати список всіх чатів з їх останнім повідомленням."""
    return chat_service.get_all_chats_summary()


@router.post("/ask", response_model=AnswerResponse)
async def ask_question(
        request: QuestionRequest,
        llm_service: LLMService = Depends(get_llm_service),
        rag_service: RAGService = Depends(get_rag_service),
        chat_service: ChatService = Depends(get_chat_service)
):
    # Get or create chat session
    chat_session = chat_service.get_or_create_chat(request.chat_id)
    chat_id = chat_session.id
    history = chat_service.get_chat_history(chat_id)

    logger.info(f"--- REQUEST [{chat_id}] ---")

    # The relevance check has been removed. We now proceed directly.

    # 1. Rewrite Query
    logger.info("[Step 1] Rewriting query...")
    search_query = await llm_service.rewrite_query_for_retrieval(request.question, history)
    logger.info(f"Search Query: '{search_query}'")

    # 2. RAG Search (conditional)
    if search_query.strip() == "NO_SEARCH_NEEDED":
        logger.info("[Step 2] Search not needed. Answering from history.")
        found_context, sources_list = "", []
    else:
        logger.info("[Step 2] RAG searching...")
        found_context, sources_list = rag_service.search_context(search_query, settings.N_RESULTS)

    if found_context:
        logger.info(f"Context found: {len(found_context)} chars")
        context_for_llm = found_context
    else:
        logger.warning("Context is EMPTY. Using fallback for AI.")
        found_context = ""
        context_for_llm = "Інформація в базі відсутня. Відповідай, спираючись на загальні принципи антикорупційного законодавства."

    # 3. Generate Answer
    logger.info("[Step 3] Generating answer...")
    final_answer = await llm_service.get_answer_with_context(request.question, context_for_llm, history)

    # 4. Document Intent
    temp_history = history + [
        ChatMessage(role="user", content=request.question),
        ChatMessage(role="assistant", content=final_answer)
    ]
    doc_suggestion = await llm_service.detect_document_intent(temp_history)
    doc_title = settings.SUPPORTED_DOCUMENTS.get(doc_suggestion) if doc_suggestion else None

    # 5. Save History
    chat_service.add_message_to_history(chat_id, "user", request.question)
    chat_service.add_message_to_history(chat_id, "assistant", final_answer)

    return AnswerResponse(
        answer=final_answer,
        chat_id=str(chat_id),
        sources=sources_list,
        context=found_context,
        document_suggestion=doc_suggestion,
        document_title=doc_title
    )        
        
@router.get("/{chat_id}/history", response_model=List[ChatMessage])
def get_chat_history(
    chat_id: uuid.UUID,
    chat_service: ChatService = Depends(get_chat_service)
):
    """Отримати історію повідомлень для конкретного чату."""
    history = chat_service.get_chat_history(chat_id)
    if not history:
        raise HTTPException(status_code=404, detail="Chat session not found or has no messages")
    return history


@router.delete("/{chat_id}/history", status_code=204)
def clear_chat_history(
    chat_id: uuid.UUID,
    chat_service: ChatService = Depends(get_chat_service)
):
    """Видалити всю історію повідомлень для конкретного чату."""
    # Optional: Check if chat exists before deleting to return 404 if not found
    chat = chat_service.get_or_create_chat(chat_id)
    if not chat:
        raise HTTPException(status_code=404, detail="Chat session not found")

    chat_service.clear_chat_history(chat_id)
    return {"message": "Chat history cleared successfully"}