import logging
import chromadb
from chromadb.utils import embedding_functions
from typing import List, Tuple, Optional, Dict

from app.core.config import settings

logger = logging.getLogger(__name__)


class RAGService:
    def __init__(self):
        logger.info(f"[RAG] Initializing RAG Service. Path: {settings.CHROMA_DB_PATH}")

        try:
            # Ініціалізація функції ембедінгів (може зайняти час при першому запуску для завантаження моделі)
            self.emb_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
                model_name=settings.EMBEDDING_MODEL
            )

            # Підключення до бази
            self.client = chromadb.PersistentClient(path=settings.CHROMA_DB_PATH)

            # Отримуємо колекцію (або створюємо, щоб не впасти з помилкою, якщо її ще немає)
            self.collection = self.client.get_or_create_collection(
                name=settings.CHROMA_COLLECTION_NAME,
                embedding_function=self.emb_fn
            )
            logger.info(
                f"[RAG] Connected to collection '{settings.CHROMA_COLLECTION_NAME}'. Docs count: {self.collection.count()}")

        except Exception as e:
            logger.error(f"[RAG] CRITICAL ERROR during initialization: {e}")
            # Можна підняти помилку далі, щоб зупинити запуск, або залишити сервіс в напівробочому стані
            self.collection = None

    def search_context(self, query: str, n_results: int = settings.N_RESULTS) -> Tuple[str, List[str]]:
        """
        Пошук релевантних документів.
        Повертає кортеж: (Змонтований текст контексту для LLM, Список джерел для UI)
        """
        if not self.collection or self.collection.count() == 0:
            logger.warning("[RAG] Collection is empty or not initialized.")
            return "", []

        try:
            logger.info(f"[RAG] Searching for: '{query}' (top {n_results})")

            results = self.collection.query(
                query_texts=[query],
                n_results=n_results,
                include=["documents", "metadatas"]
            )

            # Перевірка на пустоту результатів
            if not results['documents'] or not results['documents'][0]:
                logger.info("[RAG] No matches found.")
                return "", []

            found_docs = results['documents'][0]
            found_metas = results['metadatas'][0]

            formatted_chunks = []
            sources_set = set()

            for doc, meta in zip(found_docs, found_metas):
                # Формуємо гарний рядок джерела для користувача
                source_display = self._format_source_for_ui(meta)
                sources_set.add(source_display)

                # Формуємо блок тексту для LLM
                chunk_block = self._format_chunk_for_llm(doc, meta)
                formatted_chunks.append(chunk_block)

            # Об'єднуємо всі шматки в один текст
            final_context = "\n\n---\n\n".join(formatted_chunks)
            final_sources = list(sources_set)

            return final_context, final_sources

        except Exception as e:
            logger.error(f"[RAG] ❌ Search Error: {e}")
            return "", []

    def _get_meta_field(self, meta: Dict, *keys: str, default: str = "") -> str:
        """Допоміжний метод для безпечного отримання поля з метаданих за кількома ключами."""
        for key in keys:
            if val := meta.get(key):
                return str(val)
        return default

    def _format_source_for_ui(self, meta: Dict) -> str:
        """Формує рядок джерела для відображення на фронтенді."""
        title = self._get_meta_field(meta, 'title', default='Документ без назви')
        number = self._get_meta_field(meta, 'number', 'number-in-type')
        url = self._get_meta_field(meta, 'source')

        # "Назва (№ 123)"
        source_display = title
        if number and number.lower() != "б/н":
            source_display += f" (№ {number})"

        # Додаємо лінк, якщо це URL
        if url and url.startswith("http"):
            source_display += f" - {url}"

        return source_display

    def _format_chunk_for_llm(self, doc_text: str, meta: Dict) -> str:
        """Формує блок тексту з заголовком для подачі в LLM."""
        doc_type = self._get_meta_field(meta, 'type', default='Документ')
        title = self._get_meta_field(meta, 'title', default='Без назви')
        number = self._get_meta_field(meta, 'number', 'number-in-type')

        header = f"{doc_type.upper()}: {title}"
        if number:
            header += f" (№ {number})"

        return f"[{header}]\nЗМІСТ:\n{doc_text}"