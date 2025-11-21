import json
import logging
import requests
from typing import List, Dict, Optional, Any
from fastapi.concurrency import run_in_threadpool

from app.core.config import settings
from app.core.prompts import Prompts
from app.schemas.chat import ChatMessage

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class LLMService:
    def __init__(self):
        self.api_url = f"{settings.OLLAMA_API_URL}/api/chat"
        self.model = settings.OLLAMA_LLM_MODEL

        # Використовуємо requests Session, як у твоєму тестовому скрипті
        self.session = requests.Session()

    def _sync_call(self, payload: dict) -> dict:
        """
        Синхронний метод, який виконує запит через requests.
        Саме цей код працював у тебе за 4 секунди.
        """
        try:
            # Таймаут 120, щоб не рвало з'єднання на довгих генераціях
            response = self.session.post(self.api_url, json=payload, timeout=120)
            response.raise_for_status()
            return response.json()
        except Exception as e:
            logger.error(f"[LLM] Sync Request Error: {e}")
            return {}

    async def _call_llm(self, messages: List[Dict[str, str]]) -> str:
        """
        Асинхронна обгортка. Вона запускає синхронний requests у фоновому потоці.
        """
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False
            # Жодних options, щоб не тригерити перезавантаження моделі
        }

        # run_in_threadpool - магія FastAPI, яка дозволяє requests не блокувати сервер
        data = await run_in_threadpool(self._sync_call, payload)

        if not data:
            return "Помилка з'єднання з AI."

        # Логування часу (Ollama повертає статистику)
        if "total_duration" in data:
            duration = data["total_duration"] / 1e9
            load_dur = data.get("load_duration", 0) / 1e9
            logger.info(f"[LLM] ✅ Finished in {duration:.2f}s (Load: {load_dur:.2f}s)")

        return data.get("message", {}).get("content", "")

    def _parse_json_response(self, response_text: str, default_value: Any) -> Any:
        try:
            clean_text = response_text.replace("```json", "").replace("```", "").strip()
            return json.loads(clean_text)
        except json.JSONDecodeError:
            return default_value

    # --- Public Methods (Logic) ---

    async def rewrite_query_for_retrieval(self, question: str, chat_history: List[ChatMessage]) -> str:
        # Обмежуємо історію, щоб не ганяти зайвий трафік
        short_history = chat_history[-2:] if chat_history else []
        history_dicts = [msg.model_dump() for msg in short_history]

        messages = [{"role": "system", "content": Prompts.QUERY_REWRITE}]
        messages.extend(history_dicts)
        messages.append({"role": "user", "content": question})

        rewritten = await self._call_llm(messages)
        return rewritten.replace('"', '').replace("Key terms:", "").strip()

    async def get_answer_with_context(self, question: str, context: str, chat_history: List[ChatMessage]) -> str:
        system_prompt = Prompts.MAIN_ANSWER_TEMPLATE.format(context=context)

        # Тут беремо трохи більше історії для контексту розмови
        limit_history = chat_history[-6:] if chat_history else []
        history_dicts = [msg.model_dump() for msg in limit_history]

        messages = [{"role": "system", "content": system_prompt}]
        messages.extend(history_dicts)
        messages.append({"role": "user", "content": question})

        return await self._call_llm(messages)

    async def detect_document_intent(self, chat_history: List[ChatMessage]) -> Optional[str]:
        doc_types_str = ", ".join([f'"{k}"' for k in settings.SUPPORTED_DOCUMENTS.keys()])
        system_prompt = Prompts.DOC_TRIGGER.format(doc_types=doc_types_str)

        short_history = chat_history[-2:] if chat_history else []
        history_dicts = [msg.model_dump() for msg in short_history]

        messages = [{"role": "system", "content": system_prompt}]
        messages.extend(history_dicts)

        response = await self._call_llm(messages)
        cleaned = response.strip().replace('"', '').replace("'", "").lower()

        if ":" in cleaned:
            cleaned = cleaned.split(":")[-1].strip()

        logger.info(f"[INTENT] Detected: {cleaned}")

        if cleaned in settings.SUPPORTED_DOCUMENTS:
            return cleaned
        return None

    # --- Training & Documents ---

    async def start_training_session(self, topic: str, context: str) -> tuple[str, List[Dict[str, str]]]:
        system_prompt = Prompts.TRAINING_SIMULATOR.format(topic=topic, context=context)
        messages = [{"role": "system", "content": system_prompt}]

        first_situation = await self._call_llm(messages)
        messages.append({"role": "assistant", "content": first_situation})
        return first_situation, messages

    async def continue_training_session(self, user_answer: str, history: List[Dict[str, str]]) -> tuple[
        str, List[Dict[str, str]]]:
        history.append({"role": "user", "content": user_answer})
        ai_response = await self._call_llm(history)
        history.append({"role": "assistant", "content": ai_response})
        return ai_response, history

    async def extract_document_data(self, chat_history: List[ChatMessage], doc_type: str) -> dict:
        doc_human_name = settings.SUPPORTED_DOCUMENTS.get(doc_type, doc_type)
        full_prompt = Prompts.DOC_EXTRACTION.format(doc_type=doc_human_name)

        history_dicts = [msg.model_dump() for msg in chat_history]
        messages = [{"role": "system", "content": full_prompt}]
        messages.extend(history_dicts)

        response_text = await self._call_llm(messages)
        return self._parse_json_response(response_text, default_value={})