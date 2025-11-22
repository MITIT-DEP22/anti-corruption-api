import uuid
import logging
from functools import lru_cache
from typing import Dict, List

from fastapi import APIRouter, Depends

from app.core.config import settings
from app.schemas.chat import QuestionRequest, AnswerResponse, ChatMessage
from app.services.llm_service import LLMService
from app.services.rag_service import RAGService

router = APIRouter()
logger = logging.getLogger(__name__)

chat_histories: Dict[str, List[ChatMessage]] = {}


@lru_cache()
def get_llm_service():
    return LLMService()


@lru_cache()
def get_rag_service():
    return RAGService()


@router.post("/ask", response_model=AnswerResponse)
async def ask_question(
        request: QuestionRequest,
        llm_service: LLMService = Depends(get_llm_service),
        rag_service: RAGService = Depends(get_rag_service)
):
    chat_id = request.chat_id if request.chat_id else str(uuid.uuid4())
    history = chat_histories.get(chat_id, [])


    logger.info(f"--- REQUEST [{chat_id}] ---")

    # 1. Relevance Check (Твій оригінальний крок)
    logger.info("[Step 1] Checking relevance...")
    relevance_result = await llm_service.check_relevance_with_history(request.question, history)

    if not relevance_result.get("is_relevant", False):
        message = relevance_result.get("message", "Питання не по темі.")
        history.append(ChatMessage(role="user", content=request.question))
        history.append(ChatMessage(role="assistant", content=message))
        chat_histories[chat_id] = history
        return AnswerResponse(answer=message, chat_id=chat_id)

    # 2. Rewrite Query
    logger.info("[Step 2] Rewriting query...")
    search_query = await llm_service.rewrite_query_for_retrieval(request.question, history)
    logger.info(f"Search Query: '{search_query}'")

    # 3. RAG Search
    # found_context - це те, що ми повернемо на UI
    # sources_list - джерела для UI
    found_context, sources_list = rag_service.search_context(search_query, settings.N_RESULTS)

    # Логіка для LLM (context_for_llm)
    if found_context:
        logger.info(f"Context found: {len(found_context)} chars")
        context_for_llm = found_context
    else:
        logger.warning("Context is EMPTY. Using fallback for AI.")
        found_context = ""  # Гарантуємо, що це рядок, а не None
        context_for_llm = "Інформація в базі відсутня. Відповідай, спираючись на загальні принципи антикорупційного законодавства."

    # 4. Generate Answer
    logger.info("[Step 3] Generating answer...")
    final_answer = await llm_service.get_answer_with_context(request.question, context_for_llm, history)

    # 5. Document Intent
    temp_history = history + [
        ChatMessage(role="user", content=request.question),
        ChatMessage(role="assistant", content=final_answer)
    ]
    doc_suggestion = await llm_service.detect_document_intent(temp_history)
    doc_title = settings.SUPPORTED_DOCUMENTS.get(doc_suggestion) if doc_suggestion else None

    # 6. Save History
    history.append(ChatMessage(role="user", content=request.question))
    history.append(ChatMessage(role="assistant", content=final_answer))
    chat_histories[chat_id] = history

    # DEBUG: Перевірка перед відправкою
    logger.info(f"--> Returning context length: {len(found_context)}")

    return AnswerResponse(
        answer=final_answer,
        chat_id=chat_id,
        sources=sources_list,
        context=found_context,  # <-- ВАЖЛИВО: Передаємо саме found_context, а не context_for_llm
        document_suggestion=doc_suggestion,
        document_title=doc_title
    )