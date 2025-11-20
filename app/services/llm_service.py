import requests
import json
from app.core.config import settings
from app.schemas.chat import ChatMessage
from typing import List, Dict


class LLMService:
    def __init__(self):
        self.api_url = settings.OLLAMA_API_URL + "/api/chat"
        self.model = settings.OLLAMA_LLM_MODEL

    def _call_llm(self, messages: List[Dict[str, str]]) -> str:
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False
        }

        print(f"    [LLM_CALL] Calling model '{self.model}' with {len(messages)} messages.")

        try:
            response = requests.post(self.api_url, data=json.dumps(payload), timeout=60)
            response.raise_for_status()
            response_data = response.json()
            print(f"    [LLM_CALL] Model response received successfully.")

            return response_data.get("message", {}).get("content", "Помилка: не вдалося отримати контент відповіді.")
        except requests.exceptions.RequestException as e:
            print(f"    [LLM_CALL] ❌ ERROR: {e}")


    def check_relevance_with_history(self, question: str, chat_history: List[ChatMessage]) -> bool:
        system_prompt = """
        Ти - класифікатор запитів. Твоя задача - визначити, чи стосується останнє питання користувача сфери антикорупційного законодавства України, враховуючи попередній діалог.
        Якщо останнє питання є уточненням до релевантної теми з історії, воно теж є релевантним.
        Відповідай лише одним словом: 'так' або 'ні'.
        """

        history_dicts = [msg.model_dump() for msg in chat_history]

        messages = [{"role": "system", "content": system_prompt}]
        messages.extend(history_dicts)
        messages.append({"role": "user", "content": question})

        response = self._call_llm(messages)
        return "так" in response.lower()


    def rewrite_query_for_retrieval(self, question: str, chat_history: List[ChatMessage]) -> str:
        system_prompt = "Ти - експерт з пошукових запитів. Перетвори останнє питання користувача на самодостатній запит для векторної бази юридичних документів, враховуючи історію діалогу. Відповідь має бути лише сам запит, без зайвих слів."

        # Конвертуємо Pydantic-об'єкти в словники
        history_dicts = [msg.model_dump() for msg in chat_history]

        messages = [{"role": "system", "content": system_prompt}]
        messages.extend(history_dicts)
        messages.append({"role": "user", "content": question})

        rewritten_query = self._call_llm(messages)
        return rewritten_query.replace('"', '').strip()

    def get_answer_with_context(self, question: str, context: str, chat_history: List[ChatMessage]) -> str:
        system_prompt = f"""
        Ти — 'A.R.T.E.M.I.D.A', ШІ-асистент антикорупційного уповноваженого. Твоя мета — надавати чіткі,
        точні та неупереджені відповіді, базуючись виключно на наданому контексті з українського законодавства.
        Не вигадуй інформацію. Якщо відповіді немає в контексті, скажи про це.
        Відповідай українською мовою.

        Контекст для твоєї відповіді:
        ---
        {context}
        ---
        """

        history_dicts = [msg.model_dump() for msg in chat_history]

        messages = [{"role": "system", "content": system_prompt}]
        messages.extend(history_dicts)
        messages.append({"role": "user", "content": question})

        return self._call_llm(messages)