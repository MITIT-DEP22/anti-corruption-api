import uuid
from typing import List, Optional
from pydantic import BaseModel

class ChatMessage(BaseModel):
    role: str  # "user" or "assistant"
    content: str

    class Config:
        orm_mode = True

class QuestionRequest(BaseModel):
    question: str
    chat_id: uuid.UUID | None = None # ID для відстеження історії

class AnswerResponse(BaseModel):
    answer: str
    chat_id: str
    sources: List[str] = []
    context: str = ""

    document_suggestion: Optional[str] = None
    document_title: Optional[str] = None

class ChatSummary(BaseModel):
    id: uuid.UUID
    last_message: Optional[ChatMessage] = None

    class Config:
        orm_mode = True