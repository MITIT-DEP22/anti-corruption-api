import random
import logging
from typing import Dict, List

from fastapi import HTTPException

from app.services.llm_service import LLMService
from app.services.rag_service import RAGService

logger = logging.getLogger(__name__)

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

    async def start_session(self, topic: str) -> tuple[str, List[Dict[str, str]]]:
        """
        Починає нову тренувальну сесію: вибирає тему, знаходить контекст і генерує перше повідомлення.
        Повертає (перше_повідомлення, початкова_історія_повідомлень).
        """
        if not topic or topic == "Випадкова тема":
            topic = random.choice(TOPICS)

        logger.info(f"[TRAINING] Starting new session logic. Topic: '{topic}'")
        context, _ = self.rag.search_context(topic, n_results=5)
        if not context:
            logger.warning("[TRAINING] Context not found for topic. Using fallback.")
            context = "Базуйся на загальних принципах Закону України 'Про запобігання корупції'."

        try:
            return await self.llm.start_training_session(topic, context)
        except Exception as e:
            logger.error(f"[TRAINING] LLM Start Error: {e}")
            raise HTTPException(status_code=500, detail="AI failed to start simulation")

    async def continue_session(self, user_message: str, history: List[Dict[str, str]]) -> tuple[str, List[Dict[str, str]]]:
        """
        Продовжує існуючу сесію на основі відповіді користувача.
        Повертає (відповідь_тренера, оновлена_історія_повідомлень).
        """
        if not user_message:
            raise HTTPException(status_code=400, detail="User message is required to continue a session")

        try:
            return await self.llm.continue_training_session(user_message, history)
        except Exception as e:
            logger.error(f"[TRAINING] LLM Reply Error: {e}")
            raise HTTPException(status_code=500, detail="AI failed to process answer")