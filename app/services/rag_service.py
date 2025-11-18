import chromadb


class RAGService:
    def __init__(self):
        self.client = chromadb.Client()
        self.collection = self.client.get_or_create_collection("laws_collection")
        # Тут має бути логіка завантаження документів при старті

    def search_context(self, query: str, n_results: int = 3) -> str:
        results = self.collection.query(query_texts=[query], n_results=n_results)
        # Об'єднуємо знайдені документи в єдиний текстовий контекст
        context = "\n".join(results['documents'][0])
        return context