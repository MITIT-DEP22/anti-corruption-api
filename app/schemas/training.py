import uuid
from typing import Optional
from pydantic import BaseModel, Field

class TrainingRequest(BaseModel):
    session_id: Optional[uuid.UUID] = Field(None, description="Якщо пусто - починаємо нову сесію. Якщо є - продовжуємо існуючу.")
    user_message: Optional[str] = Field(None, description="Відповідь користувача (обов'язково, якщо є session_id)")
    topic: Optional[str] = Field("Випадкова тема", description="Тема тренування (тільки для старту)")

class TrainingResponse(BaseModel):
    message: str
    session_id: uuid.UUID