import uuid
import logging
from functools import lru_cache
from typing import Dict, List

from fastapi import APIRouter, Depends, HTTPException

from app.core.config import settings
from app.schemas.chat import QuestionRequest, AnswerResponse, ChatMessage
from app.services.llm_service import LLMService
from app.services.rag_service import RAGService

router = APIRouter()
logger = logging.getLogger(__name__)

# --- In-Memory Storage ---
# У продакшені це варто замінити на Redis або базу даних (Postgres)
chat_histories: Dict[str, List[ChatMessage]] = {}


# --- Dependency Injection ---

@lru_cache()
def get_llm_service():
    """Створюємо та кешуємо екземпляр LLM сервісу (requests session)"""
    return LLMService()


@lru_cache()
def get_rag_service():
    """
    Критично важливо кешувати RAG сервіс, бо він вантажить модель ембедінгів.
    Без кешу модель вантажилася б при кожному запиті (дуже повільно).
    """
    return RAGService()


# --- Endpoints ---

@router.post("/ask", response_model=AnswerResponse)
async def ask_question(
        request: QuestionRequest,
        llm_service: LLMService = Depends(get_llm_service),
        rag_service: RAGService = Depends(get_rag_service)
):
    """
    Головний ендпоінт чату.
    1. Перевіряє релевантність.
    2. Шукає документи (RAG).
    3. Генерує відповідь.
    4. Перевіряє потребу у створенні документа.
    """

    # 1. Ініціалізація сесії
    chat_id = request.chat_id if request.chat_id else str(uuid.uuid4())
    history = chat_histories.get(chat_id, [])

    logger.info(f"--- NEW REQUEST [ChatID: {chat_id}] ---")
    logger.info(f"User Question: '{request.question}'")

    # 2. Перевірка релевантності (Guardrail)
    logger.info("[Step 1] Checking relevance...")
    relevance_result = await llm_service.check_relevance_with_history(request.question, history)

    if not relevance_result.get("is_relevant", False):
        message = relevance_result.get("message", "Вибачте, я не можу відповісти на це питання.")
        logger.info(f"--> Irrelevant query. Responding: {message}")

        # Зберігаємо навіть відмови в історії, щоб контекст не рвався
        history.append(ChatMessage(role="user", content=request.question))
        history.append(ChatMessage(role="assistant", content=message))
        chat_histories[chat_id] = history

        return AnswerResponse(answer=message, chat_id=chat_id)

    # 3. RAG: Пошук контексту
    logger.info("[Step 2] Rewriting query & Searching documents...")

    # Переписуємо питання на "пошукове" (ключові слова)
    search_query = await llm_service.rewrite_query_for_retrieval(request.question, history)
    logger.info(f"--> Search Query: '{search_query}'")

    # Шукаємо в базі
    context, sources = rag_service.search_context(search_query, settings.N_RESULTS)

    if context:
        logger.info(f"--> Found context: {len(context)} chars from {len(sources)} sources.")
    else:
        logger.warning("--> No context found in Vector DB.")
        context = "Інформація у базі знань відсутня. Відповідай, спираючись на загальні знання, але попередь про це."

    # 4. Генерація відповіді
    logger.info("[Step 3] Generating answer...")
    final_answer = await llm_service.get_answer_with_context(request.question, context, history)
    logger.info(f"--> Answer generated (len: {len(final_answer)})")

    # 5. Аналіз наміру створити документ (Post-processing)
    doc_suggestion = None
    doc_title = None

    # Тимчасова історія для аналізу (включаючи поточну відповідь)
    temp_history = history + [
        ChatMessage(role="user", content=request.question),
        ChatMessage(role="assistant", content=final_answer)
    ]

    detected_slug = await llm_service.detect_document_intent(temp_history)
    if detected_slug:
        doc_suggestion = detected_slug
        doc_title = settings.SUPPORTED_DOCUMENTS.get(detected_slug, "Документ")
        logger.info(f"📄 [Document Trigger] Suggested: {doc_suggestion}")

    # 6. Оновлення історії
    history.append(ChatMessage(role="user", content=request.question))
    history.append(ChatMessage(role="assistant", content=final_answer))
    chat_histories[chat_id] = history

    return AnswerResponse(
        answer=final_answer,
        chat_id=chat_id,
        sources=sources,
        # context=context, # Можна розкоментувати для дебагу на фронті
        document_suggestion=doc_suggestion,
        document_title=doc_title
    )


@router.post("/clear_history")
def clear_history(request: dict):
    """Очищення історії чату (наприклад, кнопка 'Новий діалог')"""
    chat_id = request.get("chat_id")
    if not chat_id:
        raise HTTPException(status_code=400, detail="chat_id is required")

    if chat_id in chat_histories:
        del chat_histories[chat_id]
        logger.info(f"Chat history cleared for: {chat_id}")
        return {"status": "success", "message": "History cleared."}

    raise HTTPException(status_code=404, detail="Chat ID not found.")