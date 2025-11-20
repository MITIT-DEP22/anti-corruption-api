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


    def check_relevance_with_history(self, question: str, chat_history: List[ChatMessage]) -> Dict:
        system_prompt = settings.PROMPT_RELEVANCE_CHECK

        history_dicts = [msg.model_dump() for msg in chat_history]

        messages = [{"role": "system", "content": system_prompt}]
        messages.extend(history_dicts)
        messages.append({"role": "user", "content": question})

        response_text = self._call_llm(messages)

        # --- Очищення та парсинг JSON ---
        try:
            # Часто LLM додають ```json ... ```, треба це прибрати
            clean_json = response_text.replace("```json", "").replace("```", "").strip()
            data = json.loads(clean_json)
            return data
        except json.JSONDecodeError:
            print(f"[ERROR] Failed to parse JSON relevance check: {response_text}")
            # Fallback на випадок помилки: вважаємо релевантним, щоб не блокувати користувача,
            # або нерелевантним зі стандартним повідомленням.
            return {
                "is_relevant": False,
                "message": "Вибачте, виникла помилка обробки запиту. Спробуйте переформулювати."
            }


    def rewrite_query_for_retrieval(self, question: str, chat_history: List[ChatMessage]) -> str:
        system_prompt = settings.PROMPT_QUERY_REWRITE

        # Конвертуємо Pydantic-об'єкти в словники
        history_dicts = [msg.model_dump() for msg in chat_history]

        messages = [{"role": "system", "content": system_prompt}]
        messages.extend(history_dicts)
        messages.append({"role": "user", "content": question})

        rewritten_query = self._call_llm(messages)
        return rewritten_query.replace('"', '').strip()

    def get_answer_with_context(self, question: str, context: str, chat_history: List[ChatMessage]) -> str:
        system_prompt = settings.PROMPT_MAIN_ANSWER_TEMPLATE.format(context=context)

        history_dicts = [msg.model_dump() for msg in chat_history]

        messages = [{"role": "system", "content": system_prompt}]
        messages.extend(history_dicts)
        messages.append({"role": "user", "content": question})

        return self._call_llm(messages)

    def start_training_session(self, topic: str, context: str) -> tuple[str, List[Dict[str, str]]]:
        system_prompt = settings.PROMPT_TRAINING_SIMULATOR.format(
            topic=topic,
            context=context
        )

        messages = [{"role": "system", "content": system_prompt}]

        print(f"    [TRAINING] Starting session on '{topic}' with context length: {len(context)}")

        # Генеруємо першу ситуацію
        first_situation = self._call_llm(messages)

        messages.append({"role": "assistant", "content": first_situation})

        return first_situation, messages

    def continue_training_session(self, user_answer: str, history: List[Dict[str, str]]) -> tuple[
        str, List[Dict[str, str]]]:
        # Додаємо відповідь користувача в історію
        history.append({"role": "user", "content": user_answer})

        # Отримуємо реакцію тренера
        ai_response = self._call_llm(history)

        # Додаємо відповідь тренера в історію
        history.append({"role": "assistant", "content": ai_response})

        return ai_response, history