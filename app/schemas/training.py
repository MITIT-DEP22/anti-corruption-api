from typing import Optional
from pydantic import BaseModel, Field

class TrainingRequest(BaseModel):
    chat_id: Optional[str] = Field(None, description="Якщо пусто - починаємо нову сесію. Якщо є - відповідаємо.")
    user_message: Optional[str] = Field(None, description="Відповідь користувача (обов'язково, якщо є chat_id)")
    topic: Optional[str] = Field("Випадкова тема", description="Тема тренування (тільки для старту)")

class TrainingResponse(BaseModel):
    message: str
    chat_id: str