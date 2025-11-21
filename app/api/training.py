import uuid
import random
import logging
from typing import Dict, List
from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException

from app.core.config import settings
from app.schemas.training import TrainingStartRequest, TrainingChatRequest, TrainingResponse
from app.services.llm_service import LLMService
from app.services.rag_service import RAGService

router = APIRouter()
logger = logging.getLogger(__name__)

# In-memory сховище сесій навчання
# Структура: chat_id -> List[Dict[role, content]]
training_histories: Dict[str, List[Dict[str, str]]] = {}

# Список тем для рандомного вибору, якщо користувач не обрав
TOPICS = [
    "Конфлікт інтересів",
    "Отримання подарунків",
    "Фінансовий контроль (декларування)",
    "Повідомлення про корупцію (викривачі)",
    "Сумісництво та суміщення",
    "Етична поведінка державного службовця"
]


# --- Dependency Injection ---
@lru_cache()
def get_llm_service():
    return LLMService()


@lru_cache()
def get_rag_service():
    return RAGService()


@router.post("/start", response_model=TrainingResponse)
async def start_training(
        request: TrainingStartRequest,
        llm_service: LLMService = Depends(get_llm_service),
        rag_service: RAGService = Depends(get_rag_service)
):
    logger.info("--- TRAINING: START SESSION ---")

    # 1. Вибір теми
    topic = request.topic
    if not topic or topic == "Випадкова тема":
        topic = random.choice(TOPICS)

    logger.info(f"[TRAINING] Selected Topic: '{topic}'")

    # 2. Пошук контексту (Knowledge Base)
    # Шукаємо закони саме під цю тему, щоб вчитель не вигадував правила
    logger.info("[TRAINING] Retrieving legal context from RAG...")

    # n_results=5, бо для навчання треба більше контексту, ніж для простої відповіді
    context, _ = rag_service.search_context(topic, n_results=5)

    if not context:
        logger.warning("[TRAINING] No specific context found. Using generic fallback.")
        context = "Базуйся на загальних принципах Закону України 'Про запобігання корупції'."

    # 3. Ініціалізація сесії в LLM
    chat_id = str(uuid.uuid4())

    try:
        # Генеруємо першу ситуацію
        ai_message, initial_history = llm_service.start_training_session(topic, context)

        # Зберігаємо історію
        training_histories[chat_id] = initial_history

        logger.info(f"[TRAINING] Session created: {chat_id}")

        return TrainingResponse(message=ai_message, chat_id=chat_id)

    except Exception as e:
        logger.error(f"[TRAINING] LLM Error: {e}")
        raise HTTPException(status_code=500, detail="Failed to start training session")


@router.post("/reply", response_model=TrainingResponse)
async def reply_to_training(
        request: TrainingChatRequest,
        llm_service: LLMService = Depends(get_llm_service)
):
    """
    Обробка відповіді користувача на ситуацію.
    """
    chat_id = request.chat_id

    # 1. Отримуємо історію
    history = training_histories.get(chat_id)
    if not history:
        logger.warning(f"[TRAINING] Session {chat_id} not found.")
        raise HTTPException(status_code=404, detail="Training session expired or not found.")

    # 2. Відправляємо відповідь вчителю
    # Вчитель оцінить дії і дасть нову ситуацію або коментар
    try:
        ai_message, updated_history = llm_service.continue_training_session(request.user_answer, history)

        # Оновлюємо історію
        training_histories[chat_id] = updated_history

        return TrainingResponse(message=ai_message, chat_id=chat_id)

    except Exception as e:
        logger.error(f"[TRAINING] Reply Error: {e}")
        raise HTTPException(status_code=500, detail="Failed to process answer")