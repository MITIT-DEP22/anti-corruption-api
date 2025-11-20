import chromadb
from chromadb.utils import embedding_functions
from app.core.config import settings
from typing import List, Tuple


class RAGService:
    def __init__(self):
        print(f"[RAG] Connecting to Persistent ChromaDB at: {settings.CHROMA_DB_PATH}")

        self.emb_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name=settings.EMBEDDING_MODEL
        )
        self.client = chromadb.PersistentClient(path=settings.CHROMA_DB_PATH)
        self.collection = self.client.get_or_create_collection(
            name=settings.CHROMA_COLLECTION_NAME,
            embedding_function=self.emb_fn
        )

    def search_context(self, query: str, n_results: int = 3) -> Tuple[str, List[str]]:
        if self.collection.count() == 0:
            return "", []

        try:
            results = self.collection.query(
                query_texts=[query],
                n_results=n_results,
                include=["documents", "metadatas"]
            )

            if not results['documents'] or not results['documents'][0]:
                return "", []

            found_docs = results['documents'][0]
            found_metas = results['metadatas'][0]

            formatted_chunks = []
            sources_set = set()

            for doc, meta in zip(found_docs, found_metas):
                # Отримуємо дані
                title = meta.get('title', 'Документ без назви')
                number = meta.get('number') or meta.get('number-in-type') or ""  # Врахував ваш ключ з прикладу
                doc_type = meta.get('type', 'Документ')

                # --- ВИТЯГУЄМО ПОСИЛАННЯ ---
                url = meta.get('source', '')

                # 1. Формуємо красиве джерело для відповіді (sources list)
                # Формат: "Назва (№ Номер) - [Посилання]"
                source_display = f"{title}"
                if number and number != "б/н":
                    source_display += f" (№ {number})"

                if url and url.startswith("http"):
                    source_display += f" - {url}"

                sources_set.add(source_display)

                # 2. Формуємо контекст для LLM (тут посилання не обов'язкове, головне текст)
                source_header = f"{doc_type.upper()}: {title}"
                if number:
                    source_header += f" (№ {number})"

                chunk_block = f"[{source_header}]\nЗМІСТ:\n{doc}"
                formatted_chunks.append(chunk_block)

            final_context = "\n\n---\n\n".join(formatted_chunks)
            final_sources = list(sources_set)

            return final_context, final_sources

        except Exception as e:
            print(f"[RAG] ❌ Error: {e}")
            return "", []