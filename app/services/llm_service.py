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

    def detect_document_intent(self, chat_history: List[ChatMessage]) -> str | None:
        """
        Визначає, чи потрібен документ на основі діалогу.
        Повертає slug документа або None.
        """
        # Формуємо список доступних типів для промпта
        doc_types_str = ", ".join([f'"{k}"' for k in settings.SUPPORTED_DOCUMENTS.keys()])

        system_prompt = settings.PROMPT_DOC_TRIGGER.format(doc_types=doc_types_str)

        # Перетворюємо історію в словники (Pydantic v2)
        history_dicts = [msg.model_dump() for msg in chat_history]

        messages = [{"role": "system", "content": system_prompt}]
        messages.extend(history_dicts)  # Передаємо всю історію, щоб контекст був повним

        # Викликаємо LLM
        response = self._call_llm(messages)

        # Чистимо відповідь від можливого сміття (лапки, пробіли)
        cleaned_response = response.strip().replace('"', '').replace("'", "").lower()

        print(f"    [DOC_DETECT] AI suggest: '{cleaned_response}'")

        # Перевіряємо, чи повернув ШІ валідний ключ із нашого конфігу
        if cleaned_response in settings.SUPPORTED_DOCUMENTS:
            return cleaned_response

        return None

    def extract_document_data(self, chat_history: List[ChatMessage], doc_type: str) -> dict:
        """
        Аналізує історію чату і витягує дані для заповнення шаблону документа.
        Повертає словник (dict).
        """
        # Отримуємо "людську" назву документа для кращого розуміння моделлю
        # (напр. "conflict_report" -> "Повідомлення про конфлікт інтересів")
        # Припускаємо, що у вас є словник SUPPORTED_DOCUMENTS у settings
        doc_human_name = settings.SUPPORTED_DOCUMENTS.get(doc_type, doc_type)

        # Формуємо промпт
        system_prompt = settings.PROMPT_DOC_EXTRACTION.format(doc_type=doc_human_name)

        # Готуємо історію (Pydantic v2 використовує model_dump)
        history_dicts = [msg.model_dump() for msg in chat_history]

        messages = [{"role": "system", "content": system_prompt}]
        messages.extend(history_dicts)

        print(f"    [DOC_EXTRACT] Extracting data for: {doc_type}...")

        # Викликаємо LLM
        response_text = self._call_llm(messages)

        # --- Очищення та Парсинг JSON ---
        try:
            # Видаляємо можливі markdown-теги, якщо модель їх додала
            clean_json = response_text.replace("```json", "").replace("```", "").strip()

            data = json.loads(clean_json)
            return data

        except json.JSONDecodeError:
            print(f"[ERROR] Failed to parse JSON from LLM. Raw response: {response_text}")
            # Повертаємо пустий словник або словник з помилкою, щоб docxtpl не впав
            return {
                "description": "Автоматичне заповнення не вдалося. Будь ласка, заповніть вручну.",
                "recipient": "________________",
                "sender_name": "________________"
            }