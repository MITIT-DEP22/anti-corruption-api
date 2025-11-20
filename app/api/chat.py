from fastapi import APIRouter, Depends, HTTPException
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
    is_relevant = llm_service.check_relevance_with_history(request.question, history)
    print(f"--> Relevance check result: {is_relevant}")

    if not is_relevant:
        answer = "Вибачте, я можу надавати консультації лише з питань антикорупційного законодавства України. Будь ласка, поставте питання, що стосується цієї теми."
        print(f"[RESULT] Question is not relevant. Sending default response.")

        # Оновлюємо історію, щоб бот пам'ятав, що він відмовив
        history.append(ChatMessage(role="user", content=request.question))
        history.append(ChatMessage(role="assistant", content=answer))
        chat_histories[chat_id] = history
        return AnswerResponse(answer=answer, chat_id=chat_id)

    # --- Перебудова запиту для пошуку ---
    print("\n[STEP 3] Rewriting query for retrieval...")
    rewritten_query = llm_service.rewrite_query_for_retrieval(request.question, history)
    print(f"--> Rewritten query: '{rewritten_query}'")

    # --- Пошук контексту в ChromaDB ---
    print("\n[STEP 4] Searching for context in RAG service...")
    context = rag_service.search_context(rewritten_query)
    if not context:
        context = "Контекст не знайдено."
        print(f"--> Context not found")
    else:
        print(f"--> Context found: {len(context)} characters")

    # --- Генерація фінальної відповіді ---
    print("\n[STEP 5] Generating final answer with context...")
    final_answer = llm_service.get_answer_with_context(request.question, context, history)
    print(f"--> Final answer generated (first 80 chars): '{final_answer[:80]}...'")

    # --- Оновлення історії чату ---
    print("\n[STEP 6] Updating chat history.")
    history.append(ChatMessage(role="user", content=request.question))
    history.append(ChatMessage(role="assistant", content=final_answer))
    chat_histories[chat_id] = history
    print("=" * 55 + "\n")

    return AnswerResponse(answer=final_answer, chat_id=chat_id)


@router.post("/clear_history")
def clear_history(request: dict):
    chat_id = request.get("chat_id")
    if not chat_id:
        raise HTTPException(status_code=400, detail="chat_id is required")
    if chat_id in chat_histories:
        del chat_histories[chat_id]
        return {"status": "success", "message": f"History for chat_id {chat_id} cleared."}
    raise HTTPException(status_code=404, detail="Chat ID not found.")