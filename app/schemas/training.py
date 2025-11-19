from pydantic import BaseModel
from typing import Optional

class TrainingStartRequest(BaseModel):
    topic: Optional[str] = "Випадкова тема"

class TrainingChatRequest(BaseModel):
    chat_id: str
    user_answer: str

class TrainingResponse(BaseModel):
    message: str
    chat_id: str