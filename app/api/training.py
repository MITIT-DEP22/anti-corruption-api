import logging
from functools import lru_cache

from fastapi import APIRouter, Depends

from app.schemas.training import TrainingRequest, TrainingResponse
from app.services.llm_service import LLMService
from app.services.rag_service import RAGService
from app.services.training_service import TrainingService

router = APIRouter()
logger = logging.getLogger(__name__)

# --- Dependency Injection ---
@lru_cache()
def get_llm_service():
    return LLMService()

@lru_cache()
def get_rag_service():
    return RAGService()

# Створюємо TrainingService, передаючи йому залежності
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
    Єдина точка входу для тренування.
    - Якщо немає chat_id -> Створює нову сесію (можна вказати topic).
    - Якщо є chat_id -> Обробляє відповідь користувача (user_message).
    """
    return await service.process_request(request)