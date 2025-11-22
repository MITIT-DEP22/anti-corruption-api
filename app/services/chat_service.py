from uuid import UUID
from sqlalchemy.orm import Session, aliased
from sqlalchemy import func, desc, and_
from app.db.models import Chat, ChatMessage
from app.schemas.chat import ChatMessage as ChatMessageSchema, ChatSummary


class ChatService:
    def __init__(self, db: Session):
        self.db = db

    def get_or_create_chat(self, chat_id: UUID | None) -> Chat:
        if chat_id:
            chat = self.db.query(Chat).filter(Chat.id == chat_id).first()
            if chat:
                return chat
        
        # Create a new chat if no id provided or chat not found
        new_chat = Chat()
        self.db.add(new_chat)
        self.db.commit()
        self.db.refresh(new_chat)
        return new_chat

    def get_chat_history(self, chat_id: UUID) -> list[ChatMessageSchema]:
        messages = self.db.query(ChatMessage).filter(ChatMessage.chat_id == chat_id).order_by(ChatMessage.created_at).all()
        return [ChatMessageSchema(role=m.role, content=m.content) for m in messages]

    def get_all_chats_summary(self) -> list[ChatSummary]:
        """
        Повертає список всіх чатів з їх останнім повідомленням.
        Використовує ефективний запит з subquery, щоб уникнути проблеми N+1.
        """
        # 1. Створюємо підзапит, щоб знайти час останнього повідомлення для кожного чату
        last_message_subq = self.db.query(
            ChatMessage.chat_id,
            func.max(ChatMessage.created_at).label("last_message_time")
        ).group_by(ChatMessage.chat_id).subquery()

        # 2. Основний запит, який з'єднує чати з останніми повідомленнями
        results = self.db.query(
            Chat,
            ChatMessage
        ).outerjoin(
            last_message_subq, Chat.id == last_message_subq.c.chat_id
        ).outerjoin(
            ChatMessage,
            and_(
                ChatMessage.chat_id == last_message_subq.c.chat_id,
                ChatMessage.created_at == last_message_subq.c.last_message_time
            )
        ).order_by(desc(last_message_subq.c.last_message_time)).all()

        # 3. Форматуємо результат у Pydantic схеми
        chat_summaries = []
        for chat, last_message in results:
            formatted_last_message = None
            if last_message:
                truncated_content = last_message.content[:20] # Обрізаємо до 10 символів
                if truncated_content: # Перевіряємо, чи не стало повідомлення порожнім після обрізки
                    formatted_last_message = ChatMessageSchema(
                        role=last_message.role,
                        content=truncated_content
                    )

            summary = ChatSummary(
                id=chat.id,
                last_message=formatted_last_message
            )
            chat_summaries.append(summary)
            
        return chat_summaries

    def add_message_to_history(self, chat_id: UUID, role: str, content: str):
        message = ChatMessage(chat_id=chat_id, role=role, content=content)
        self.db.add(message)
        self.db.commit()

    def clear_chat_history(self, chat_id: UUID):
        # Видаляємо всі повідомлення, пов'язані з цим чатом
        self.db.query(ChatMessage).filter(ChatMessage.chat_id == chat_id).delete()
        self.db.query(Chat).filter(Chat.id == chat_id).delete()
        self.db.commit()
