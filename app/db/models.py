import uuid
from sqlalchemy import Column, String, ForeignKey, DateTime, Integer  # <-- Додав Integer
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
from app.db.base import Base


class Employee(Base):
    __tablename__ = "employees"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    surname = Column(String, nullable=False, index=True)
    name = Column(String, nullable=False, index=True)
    patronymic = Column(String, nullable=True)
    position = Column(String, nullable=False)

    # --- Статистика (залишаємо) ---
    declaration_count = Column(Integer, nullable=True, default=None)
    last_check_date = Column(DateTime(timezone=True), nullable=True)

    # --- НОВІ ПОЛЯ: Обрана декларація ---
    selected_declaration_id = Column(String, nullable=True)  # ID документу в реєстрі
    selected_declaration_year = Column(Integer, nullable=True)  # Рік декларації
    selected_declaration_link = Column(String, nullable=True)  # Посилання на PDF/HTML
    # ------------------------------------

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

class Chat(Base):
    """Модель сесії чату."""
    __tablename__ = "chats"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    messages = relationship("ChatMessage", back_populates="chat", cascade="all, delete-orphan")


class ChatMessage(Base):
    """Модель повідомлення в чаті."""
    __tablename__ = "chat_messages"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    chat_id = Column(UUID(as_uuid=True), ForeignKey("chats.id"), nullable=False)
    role = Column(String, nullable=False)  # "user" or "assistant"
    content = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    chat = relationship("Chat", back_populates="messages")
