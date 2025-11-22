import uuid
from typing import Dict, List
from pydantic import BaseModel, Field

class TrainingSession(BaseModel):
    """Модель для зберігання стану однієї тренувальної сесії в пам'яті."""
    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    messages: List[Dict[str, str]] = []

# Глобальне сховище для всіх активних тренувальних сесій.
# Ключ - UUID сесії, значення - об'єкт TrainingSession.
sessions: Dict[uuid.UUID, TrainingSession] = {}
