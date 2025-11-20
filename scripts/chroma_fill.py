import os
import re
import chromadb
from chromadb.utils import embedding_functions

# --- НАЛАШТУВАННЯ ---
INPUT_DIR = "../cache/clean/"  # Папка з файлами
DB_PATH = "../chroma_db"  # Де буде база
COLLECTION_NAME = "legal_docs"  # Назва колекції
EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

# --- НАЛАШТУВАННЯ ЧАНКІНГУ (Символи) ---
CHUNK_SIZE = 1000  # Розмір одного шматка в символах
OVERLAP_SIZE = 200  # Розмір перекриття в символах


def setup_chroma():
    """Ініціалізація клієнта ChromaDB"""
    print(f"⏳ Підключення моделі {EMBEDDING_MODEL}...")
    emb_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
        model_name=EMBEDDING_MODEL
    )
    client = chromadb.PersistentClient(path=DB_PATH)
    collection = client.get_or_create_collection(
        name=COLLECTION_NAME,
        embedding_function=emb_fn
    )
    print(f"✅ База даних готова в папці: {DB_PATH}")
    return collection


def parse_header(header_text):
    """Парсить YAML-подібний хедер у словник metadata."""
    metadata = {}
    # Розбиваємо по рядках
    lines = header_text.split('\n')
    for line in lines:
        line = line.strip()
        if not line or line == "---":
            continue
        # Шукаємо патерн "key: value"
        match = re.match(r'^([\w-]+):\s*"?([^"]+)"?$', line)
        if match:
            key = match.group(1)
            value = match.group(2)
            metadata[key] = value
    return metadata


def split_text_with_overlap(text, chunk_size, overlap):
    """
    Розбиває текст на шматки фіксованої довжини з перекриттям.
    """
    chunks = []
    text_len = len(text)
    start = 0

    # Якщо текст коротший за розмір чанка, повертаємо його цілком
    if text_len <= chunk_size:
        return [text]

    while start < text_len:
        end = start + chunk_size
        # Беремо зріз тексту
        chunk = text[start:end]
        chunks.append(chunk)

        # Якщо ми дійшли до кінця тексту - виходимо
        if end >= text_len:
            break

        # Зсуваємо початок наступного чанка назад на розмір overlap
        start += (chunk_size - overlap)

    return chunks


def process_file(filepath):
    """Читає файл, відділяє хедер і ріже тіло на чанки по символах."""
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    # 1. Розділення на Хедер і Тіло
    # Шукаємо блок між першими двома "---"
    header_match = re.match(r'^---\s*\n(.*?)\n---\s*\n(.*)', content, re.DOTALL)

    if header_match:
        header_raw = header_match.group(1)
        body_raw = header_match.group(2)
        metadata = parse_header(header_raw)
    else:
        print(f"⚠️ Попередження: Не знайдено хедер у файлі {filepath}")
        metadata = {"source": filepath, "title": os.path.basename(filepath)}
        body_raw = content

    # Очистимо тіло від зайвих пробілів на початку/кінці, але збережемо форматування всередині
    body_raw = body_raw.strip()

    # 2. Розбиття на чанки з перекриттям (по символах)
    final_chunks = split_text_with_overlap(body_raw, CHUNK_SIZE, OVERLAP_SIZE)

    return metadata, final_chunks


def main():
    collection = setup_chroma()
    print(f"🚀 Починаю заповнення бази з папки: {os.path.abspath(INPUT_DIR)}")
    print(f"🔗 Чанк: {CHUNK_SIZE} симв., Перекриття: {OVERLAP_SIZE} симв.")

    total_files = 0
    total_chunks = 0

    batch_ids = []
    batch_documents = []
    batch_metadatas = []
    BATCH_SIZE = 100

    for root, dirs, files in os.walk(INPUT_DIR):
        for file in files:
            if file.endswith(".txt"):
                filepath = os.path.join(root, file)
                filename = file

                try:
                    metadata_base, chunks = process_file(filepath)

                    for i, chunk_text in enumerate(chunks):
                        chunk_id = f"{filename}_chunk_{i}"

                        # Копіюємо базові метадані (title, source, type) і додаємо специфічні для чанка
                        current_metadata = metadata_base.copy()
                        current_metadata['chunk_index'] = i
                        current_metadata['chunk_size'] = len(chunk_text)

                        batch_ids.append(chunk_id)
                        batch_documents.append(chunk_text)
                        batch_metadatas.append(current_metadata)
                        total_chunks += 1

                        # Запис пакетами, щоб не перевантажувати пам'ять
                        if len(batch_ids) >= BATCH_SIZE:
                            collection.add(ids=batch_ids, documents=batch_documents, metadatas=batch_metadatas)
                            batch_ids = []
                            batch_documents = []
                            batch_metadatas = []
                            print(f"💾 Записано проміжний пакет...")

                    total_files += 1
                    print(f"✅ Оброблено файл: {file} ({len(chunks)} чанків)")

                except Exception as e:
                    print(f"❌ Помилка при обробці {file}: {e}")

    # Записуємо залишки
    if batch_ids:
        collection.add(ids=batch_ids, documents=batch_documents, metadatas=batch_metadatas)
        print(f"💾 Записано фінальний пакет.")

    print("\n" + "=" * 30)
    print(f"🏁 РОБОТУ ЗАВЕРШЕНО!")
    print(f"📂 Файлів: {total_files}, 🧩 Чанків: {total_chunks}")


if __name__ == "__main__":
    main()