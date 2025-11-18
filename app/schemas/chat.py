from typing import List
from pydantic import BaseModel

class ChatMessage(BaseModel):
    role: str  # "user" or "assistant"
    content: str

class QuestionRequest(BaseModel):
    question: str
    chat_id: str | None = None # ID для відстеження історії

class AnswerResponse(BaseModel):
    answer: str
    chat_id: str
    sources: List[str] = []