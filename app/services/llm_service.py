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
        # Використовуємо Session для оптимізації TCP з'єднань
        self.session = requests.Session()

    def _sync_request(self, messages: List[Dict[str, str]]) -> str:
        """
        Базовий синхронний запит через requests.
        ПРИБРАНО параметр 'options', який викликав гальма.
        """
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False
            # options ТУТ НЕМАЄ
        }

        try:
            # Таймаут 120, щоб витримати довгі генерації
            response = self.session.post(self.api_url, json=payload, timeout=120)
            response.raise_for_status()

            data = response.json()

            # Лог швидкості для контролю
            total_dur = data.get("total_duration", 0) / 1e9
            logger.info(f"[LLM] ✅ Finished in {total_dur:.2f}s")

            return data.get("message", {}).get("content", "")

        except Exception as e:
            logger.error(f"[LLM] Request Error: {e}")
            return ""

    async def _call_llm(self, messages: List[Dict[str, str]]) -> str:
        """
        Асинхронна обгортка для сумісності з FastAPI.
        """
        return await run_in_threadpool(self._sync_request, messages)

    def _parse_json_response(self, response_text: str, default_value: Any) -> Any:
        try:
            clean_text = response_text.replace("```json", "").replace("```", "").strip()
            return json.loads(clean_text)
        except json.JSONDecodeError:
            return default_value

    # =========================================================================
    # ПОВНИЙ НАБІР МЕТОДІВ (Як було спочатку)
    # =========================================================================

    async def check_relevance_with_history(self, question: str, chat_history: List[ChatMessage]) -> Dict:
        # Повертаємо метод перевірки релевантності
        history_dicts = [msg.model_dump() for msg in chat_history]

        messages = [{"role": "system", "content": Prompts.RELEVANCE_CHECK}]
        messages.extend(history_dicts)
        messages.append({"role": "user", "content": question})

        response_text = await self._call_llm(messages)

        return self._parse_json_response(
            response_text,
            default_value={"is_relevant": False, "message": "Помилка обробки запиту."}
        )

    async def rewrite_query_for_retrieval(self, question: str, chat_history: List[ChatMessage]) -> str:
        # Повертаємо повну історію, як ти просив
        history_dicts = [msg.model_dump() for msg in chat_history]

        messages = [{"role": "system", "content": Prompts.QUERY_REWRITE}]
        messages.extend(history_dicts)
        messages.append({"role": "user", "content": question})

        rewritten = await self._call_llm(messages)
        return rewritten.replace('"', '').replace("Key terms:", "").strip()

    async def get_answer_with_context(self, question: str, context: str, chat_history: List[ChatMessage]) -> str:
        system_prompt = Prompts.MAIN_ANSWER_TEMPLATE.format(context=context)

        history_dicts = [msg.model_dump() for msg in chat_history]

        messages = [{"role": "system", "content": system_prompt}]
        messages.extend(history_dicts)
        messages.append({"role": "user", "content": question})

        return await self._call_llm(messages)

    async def detect_document_intent(self, chat_history: List[ChatMessage]) -> Optional[str]:
        doc_types_str = ", ".join([f'"{k}"' for k in settings.SUPPORTED_DOCUMENTS.keys()])
        system_prompt = Prompts.DOC_TRIGGER.format(doc_types=doc_types_str)

        history_dicts = [msg.model_dump() for msg in chat_history]
        messages = [{"role": "system", "content": system_prompt}]
        messages.extend(history_dicts)

        response = await self._call_llm(messages)

        cleaned = response.strip().replace('"', '').replace("'", "").lower()
        if ":" in cleaned: cleaned = cleaned.split(":")[-1].strip()

        if cleaned in settings.SUPPORTED_DOCUMENTS:
            return cleaned
        return None

    # --- Training & Docs ---

    async def extract_document_data(self, chat_history: List[ChatMessage], doc_type: str) -> dict:
        history_dicts = [msg.model_dump() for msg in chat_history]
        doc_name = settings.SUPPORTED_DOCUMENTS.get(doc_type, doc_type)
        prompt = Prompts.DOC_EXTRACTION.format(doc_type=doc_name)

        messages = [{"role": "system", "content": prompt}]
        messages.extend(history_dicts)

        resp = await self._call_llm(messages)
        return self._parse_json_response(resp, default_value={})

    async def start_training_session(self, topic: str, context: str) -> tuple[str, List[Dict[str, str]]]:
        prompt = Prompts.TRAINING_SIMULATOR.format(topic=topic, context=context)
        msgs = [{"role": "system", "content": prompt}]

        resp = await self._call_llm(msgs)
        msgs.append({"role": "assistant", "content": resp})
        return resp, msgs

    async def continue_training_session(self, user_answer: str, history: List[Dict[str, str]]) -> tuple[
        str, List[Dict[str, str]]]:
        history.append({"role": "user", "content": user_answer})
        resp = await self._call_llm(history)
        history.append({"role": "assistant", "content": resp})
        return resp, history