import chromadb
from chromadb.utils import embedding_functions
from app.core.config import settings
from typing import List, Dict, Any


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

    def search_context(self, query: str, n_results: int = 3) -> str:
        """
        Шукає релевантні чанки та формує контекст, використовуючи метадані
        """
        if self.collection.count() == 0:
            print("[RAG] ⚠️ Collection is empty! Skipping search.")
            return ""

        try:
            print(f"[RAG] Searching for: '{query}'")

            results = self.collection.query(
                query_texts=[query],
                n_results=n_results,
                include=["documents", "metadatas", "distances"]
            )

            if not results['documents'] or not results['documents'][0]:
                print("[RAG] No results found.")
                return ""

            found_docs = results['documents'][0]
            found_metas = results['metadatas'][0]

            formatted_chunks = []

            for doc, meta in zip(found_docs, found_metas):
                title = meta.get('title', 'Документ без назви')
                number = meta.get('number') or meta.get('law_number') or ""
                doc_type = meta.get('type', 'Документ')

                # Номер чанку (для дебагу корисно, для юзера - не дуже)
                # chunk_idx = meta.get('chunk_index', '?')

                # Формуємо заголовок джерела для ШІ
                # Наприклад: "ДЖЕРЕЛО: Закон України "Про запобігання корупції" (№ 1700-VII)"
                source_header = f"{doc_type.upper()}: {title}"
                if number:
                    source_header += f" (№ {number})"

                # Формуємо блок тексту
                chunk_block = f"[{source_header}]\nЗМІСТ:\n{doc}"
                formatted_chunks.append(chunk_block)

            # Об'єднуємо всі блоки
            final_context = "\n\n---\n\n".join(formatted_chunks)

            return final_context

        except Exception as e:
            print(f"[RAG] ❌ Error during search: {e}")
            return ""