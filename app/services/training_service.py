import uuid
import random
import logging
from typing import Dict, List, Optional

from fastapi import HTTPException

from app.core.config import settings
from app.services.llm_service import LLMService
from app.services.rag_service import RAGService
from app.schemas.training import TrainingRequest, TrainingResponse

logger = logging.getLogger(__name__)

# Зберігаємо стан (історію) тут, на рівні модуля
# У продакшені це має бути Redis або БД
_training_histories: Dict[str, List[Dict[str, str]]] = {}

TOPICS = [
    "Конфлікт інтересів",
    "Отримання подарунків",
    "Фінансовий контроль (декларування)",
    "Повідомлення про корупцію (викривачі)",
    "Сумісництво та суміщення",
    "Етична поведінка державного службовця"
]


class TrainingService:
    def __init__(self, llm_service: LLMService, rag_service: RAGService):
        self.llm = llm_service
        self.rag = rag_service

    async def process_request(self, request: TrainingRequest) -> TrainingResponse:
        """
        Головний метод: визначає, чи це старт нової сесії, чи продовження.
        """
        if not request.chat_id:
            return await self._start_new_session(request.topic)
        else:
            return await self._continue_session(request.chat_id, request.user_message)

    async def _start_new_session(self, topic_request: Optional[str]) -> TrainingResponse:
        """Логіка створення нової сесії"""
        # 1. Вибір теми
        topic = topic_request
        if not topic or topic == "Випадкова тема":
            topic = random.choice(TOPICS)

        logger.info(f"[TRAINING] Starting new session. Topic: '{topic}'")

        # 2. Отримання контексту з RAG
        # Нам не потрібні джерела для UI, тільки текст для промпта
        context, _ = self.rag.search_context(topic, n_results=5)

        if not context:
            logger.warning("[TRAINING] Context not found. Using fallback.")
            context = "Базуйся на загальних принципах Закону України 'Про запобігання корупції'."

        # 3. Генерація першої ситуації через LLM
        try:
            ai_message, initial_history = await self.llm.start_training_session(topic, context)
        except Exception as e:
            logger.error(f"[TRAINING] LLM Start Error: {e}")
            raise HTTPException(status_code=500, detail="AI failed to start simulation")

        # 4. Збереження сесії
        new_chat_id = str(uuid.uuid4())
        _training_histories[new_chat_id] = initial_history

        return TrainingResponse(message=ai_message, chat_id=new_chat_id)

    async def _continue_session(self, chat_id: str, user_message: str) -> TrainingResponse:
        """Логіка обробки відповіді користувача"""
        if not user_message:
            raise HTTPException(status_code=400, detail="User message is required for existing session")

        # 1. Отримання історії
        history = _training_histories.get(chat_id)
        if not history:
            logger.warning(f"[TRAINING] Chat ID {chat_id} not found")
            raise HTTPException(status_code=404, detail="Session not found or expired")

        # 2. Генерація реакції вчителя
        try:
            ai_message, updated_history = await self.llm.continue_training_session(user_message, history)
        except Exception as e:
            logger.error(f"[TRAINING] LLM Reply Error: {e}")
            raise HTTPException(status_code=500, detail="AI failed to process answer")

        # 3. Оновлення історії
        _training_histories[chat_id] = updated_history

        return TrainingResponse(message=ai_message, chat_id=chat_id)