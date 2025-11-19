import os

from fastapi import APIRouter, Depends, HTTPException

from app.core.config import settings
from app.schemas.training import TrainingStartRequest, TrainingChatRequest, TrainingResponse
from app.services.llm_service import LLMService
from app.services.rag_service import RAGService
import uuid
import random
from typing import Dict, List

router = APIRouter()

# Окреме сховище для історії тренувань
training_histories: Dict[str, List[Dict[str, str]]] = {}


def get_llm_service():
    return LLMService()

def get_rag_service():
    return RAGService()


# Список тем для рандому
TOPICS = [
    "Конфлікт інтересів",
    "Отримання подарунків",
    "Фінансовий контроль (декларування)",
    "Повідомлення про корупцію (викривачі)",
    "Сумісництво та суміщення",
    "НАПК"
]


@router.post("/start", response_model=TrainingResponse)
def start_training(
        request: TrainingStartRequest,
        llm_service: LLMService = Depends(get_llm_service),
        rag_service: RAGService = Depends(get_rag_service)  # <--- Отримуємо сервіс
):
    print("\n" + "=" * 20 + " TRAINING: START SESSION " + "=" * 20)

    topic = request.topic
    if not topic or topic == "Випадкова тема":
        topic = random.choice(TOPICS)
    print(f"[INFO] Selected Topic: '{topic}'")


    context = ""
    if settings.USE_MOCK_CONTEXT:
        print(f"[INFO] 🛠️ MOCK MODE ENABLED. Reading from: {settings.MOCK_CONTEXT_PATH}")
        try:
            # Отримуємо абсолютний шлях, щоб уникнути помилок
            file_path = os.path.abspath(settings.MOCK_CONTEXT_PATH)

            with open(file_path, "r", encoding="utf-8") as f:
                context = f.read()

            print(f"[INFO] Mock context loaded successfully ({len(context)} chars).")
        except FileNotFoundError:
            print(f"[ERROR] Mock file not found at {file_path}!")
            raise HTTPException(status_code=500, detail="Mock context file missing.")
    else:
        print(f"[INFO] 🔍 RAG MODE. Searching in ChromaDB...")
        context = rag_service.search_context(topic)
        if not context:
            print("[WARNING] No context found in DB. Using fallback.")
            context = "Застосовуй загальні норми Закону України 'Про запобігання корупції'."

    # if not context:
    #     context = "Застосовуй загальні норми Закону України 'Про запобігання корупції'."

    chat_id = str(uuid.uuid4())

    print("[INFO] Sending request to LLM...")
    try:
        ai_message, initial_history = llm_service.start_training_session(topic, context)
        print("[INFO] ✅ AI generated situation.")
    except Exception as e:
        print(f"[ERROR] LLM Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

    training_histories[chat_id] = initial_history

    print(f"[INFO] Session started: {chat_id}")
    print("=" * 60 + "\n")

    return TrainingResponse(message=ai_message, chat_id=chat_id)


@router.post("/reply", response_model=TrainingResponse)
def reply_to_training(
        request: TrainingChatRequest,
        llm_service: LLMService = Depends(get_llm_service)
):
    chat_id = request.chat_id

    history = training_histories.get(chat_id)
    if not history:
        raise HTTPException(status_code=404, detail="Training session not found. Please start a new one.")

    ai_message, updated_history = llm_service.continue_training_session(request.user_answer, history)

    training_histories[chat_id] = updated_history

    return TrainingResponse(message=ai_message, chat_id=chat_id)