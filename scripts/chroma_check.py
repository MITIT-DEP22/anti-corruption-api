import chromadb
from chromadb.utils import embedding_functions

client = chromadb.PersistentClient(path="../chroma_db")
emb_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
    model_name="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
)
collection = client.get_collection(name="legal_docs", embedding_function=emb_fn)

results = collection.query(
    query_texts=["Яка відповідальність за хабар?"],
    n_results=3
)

print(results['documents'])
print(results['metadatas'])