import os

from fastapi import APIRouter, Depends, HTTPException

from app.core.config import settings
from app.schemas.chat import QuestionRequest, AnswerResponse, ChatMessage
from app.services.llm_service import LLMService
from app.services.rag_service import RAGService
import uuid
from typing import Dict, List

router = APIRouter()

# In-memory сховище для історії чатів.
chat_histories: Dict[str, List[ChatMessage]] = {}

# Dependency Injection
def get_llm_service():
    return LLMService()

def get_rag_service():
    return RAGService()

@router.post("/ask", response_model=AnswerResponse)
def ask_question(
    request: QuestionRequest,
    llm_service: LLMService = Depends(get_llm_service),
    rag_service: RAGService = Depends(get_rag_service)
):
    print("\n" + "="*20 + " NEW REQUEST " + "="*20)

    # --- Керування сесією чату ---
    chat_id = request.chat_id if request.chat_id else str(uuid.uuid4())
    history = chat_histories.get(chat_id, [])
    print(f"[INFO] Chat ID: {chat_id}")
    print(f"[INFO] Original question: '{request.question}'")
    print(f"[INFO] History length: {len(history)} messages")

    # --- Перевірка на релевантність з урахуванням історії ---
    print("\n[STEP 2] Checking relevance with history...")
    relevance_result = llm_service.check_relevance_with_history(request.question, history)
    is_relevant = relevance_result.get("is_relevant", False)
    relevance_message = relevance_result.get("message", "")
    print(f"--> Relevance check result: {is_relevant}")

    if not is_relevant:
        history.append(ChatMessage(role="user", content=request.question))
        history.append(ChatMessage(role="assistant", content=relevance_message))
        chat_histories[chat_id] = history

        return AnswerResponse(answer=relevance_message, chat_id=chat_id)

    # --- Перебудова запиту для пошуку ---
    print("\n[STEP 3] Rewriting query for retrieval...")
    rewritten_query = llm_service.rewrite_query_for_retrieval(request.question, history)
    # rewritten_query = request.question
    print(f"--> Rewritten query: '{rewritten_query}'")

    # --- Пошук контексту в ChromaDB ---
    print("\n[STEP 4] Searching for context in RAG service...")


    # TODO коли буде готова chromaDB видалити Mock Content
    context, sources = rag_service.search_context(rewritten_query, settings.N_RESULTS)

    # context = ""
    # if settings.USE_MOCK_CONTEXT:
    #     print(f"[INFO] 🛠️ MOCK MODE ENABLED. Reading from: {settings.MOCK_CONTEXT_PATH}")
    #     try:
    #         # Отримуємо абсолютний шлях, щоб уникнути помилок
    #         file_path = os.path.abspath(settings.MOCK_CONTEXT_PATH)
    #
    #         with open(file_path, "r", encoding="utf-8") as f:
    #             context = f.read()
    #
    #         print(f"[INFO] Mock context loaded successfully ({len(context)} chars).")
    #     except FileNotFoundError:
    #         print(f"[ERROR] Mock file not found at {file_path}!")
    #         raise HTTPException(status_code=500, detail="Mock context file missing.")
    # else:
    #     print(f"[INFO] 🔍 RAG MODE. Searching in ChromaDB...")
    #     context = rag_service.search_context(rewritten_query)
    #     if not context:
    #         print("[WARNING] No context found in DB. Using fallback.")
    #         context = "Застосовуй загальні норми Закону України 'Про запобігання корупції'."

    if not context:
        context = "Контекст не знайдено."
        print(f"--> Context not found")
    else:
        print(f"--> Context found: {len(context)} characters")

    # --- Генерація фінальної відповіді ---
    print("\n[STEP 5] Generating final answer with context...")
    final_answer = llm_service.get_answer_with_context(request.question, context, history)
    print(f"--> Final answer generated (first 80 chars): '{final_answer[:80]}...'")

    doc_suggestion = None
    doc_title = None

    if is_relevant:
        temp_history_for_check = history + [
            ChatMessage(role="user", content=request.question),
            ChatMessage(role="assistant", content=final_answer)
        ]

        # Запускаємо детектор
        detected_slug = llm_service.detect_document_intent(temp_history_for_check)

        if detected_slug:
            doc_suggestion = detected_slug
            doc_title = settings.SUPPORTED_DOCUMENTS[detected_slug]
            print(f"[INFO] 📄 Document Triggered: {doc_suggestion} ({doc_title})")

    # --- Оновлення історії чату ---
    print("\n[STEP 6] Updating chat history.")
    history.append(ChatMessage(role="user", content=request.question))
    history.append(ChatMessage(role="assistant", content=final_answer))
    chat_histories[chat_id] = history
    print("=" * 55 + "\n")

    return AnswerResponse(
        answer=final_answer,
        chat_id=chat_id,
        sources=sources,
        context=context,
        document_suggestion=doc_suggestion,
        document_title=doc_title
    )


@router.post("/clear_history")
def clear_history(request: dict):
    chat_id = request.get("chat_id")
    if not chat_id:
        raise HTTPException(status_code=400, detail="chat_id is required")
    if chat_id in chat_histories:
        del chat_histories[chat_id]
        return {"status": "success", "message": f"History for chat_id {chat_id} cleared."}
    raise HTTPException(status_code=404, detail="Chat ID not found.")