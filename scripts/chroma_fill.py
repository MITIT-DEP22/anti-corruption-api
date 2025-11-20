import os
import re
import chromadb
from chromadb.utils import embedding_functions

# --- НАЛАШТУВАННЯ ---
INPUT_DIR = "../cache/semantic/"  # Папка з файлами
DB_PATH = "../chroma_db"  # Де буде база
COLLECTION_NAME = "legal_docs"  # Назва колекції
SEPARATOR = "==="  # Розділювач
EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

# --- НАЛАШТУВАННЯ ПЕРЕКРИТТЯ (OVERLAP) ---
OVERLAP_WORD_COUNT = 10  # Скільки слів брати з попередніх частин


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
    for line in header_text.split('\n'):
        line = line.strip()
        if not line or line == "---":
            continue
        match = re.match(r'^([\w-]+):\s*"?([^"]+)"?$', line)
        if match:
            key = match.group(1)
            value = match.group(2)
            metadata[key] = value
    return metadata


def get_overlap_text(previous_chunks, needed_words):
    """
    Рекурсивно (або ітеративно) збирає останні N слів з попередніх чанків.
    Якщо попередній чанк закороткий, бере з ще ранішого.
    """
    if not previous_chunks:
        return ""

    gathered_words = []
    words_to_collect = needed_words

    # Йдемо по історії у зворотному порядку (від найближчого до найдальшого)
    for chunk in reversed(previous_chunks):
        # Розбиваємо чанк на слова
        words = chunk.split()

        if not words:
            continue

        # Беремо необхідну кількість слів з кінця
        take_count = min(len(words), words_to_collect)
        segment = words[-take_count:]

        # Додаємо їх на початок нашого накопичувача (бо йдемо з кінця)
        gathered_words = segment + gathered_words

        words_to_collect -= take_count

        # Якщо назбирали достатньо - виходимо
        if words_to_collect <= 0:
            break

    return " ".join(gathered_words)


def process_file(filepath):
    """Читає файл, парсить хедер, розбиває на чанки та додає перекриття."""
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    # 1. Розділення на Хедер і Тіло
    header_match = re.match(r'^---\s*\n(.*?)\n---\s*\n(.*)', content, re.DOTALL)

    if header_match:
        header_raw = header_match.group(1)
        body_raw = header_match.group(2)
        metadata = parse_header(header_raw)
    else:
        print(f"⚠️ Попередження: Не знайдено хедер у файлі {filepath}")
        metadata = {"source": filepath, "title": os.path.basename(filepath)}
        body_raw = content

    # 2. Розбиття на "сирі" чанки
    raw_chunks = [c.strip() for c in body_raw.split(SEPARATOR) if c.strip()]

    # 3. Створення фінальних чанків з перекриттям
    final_chunks = []

    for i, current_chunk in enumerate(raw_chunks):
        if i == 0:
            # Перший чанк не має попереднього контексту
            final_chunks.append(current_chunk)
        else:
            # Отримуємо "хвіст" з історії попередніх сирих чанків (raw_chunks[:i])
            overlap_text = get_overlap_text(raw_chunks[:i], OVERLAP_WORD_COUNT)

            # Склеюємо: перекриття + пробіл + поточний чанк
            if overlap_text:
                chunk_with_context = f"{overlap_text} {current_chunk}"
            else:
                chunk_with_context = current_chunk

            final_chunks.append(chunk_with_context)

    return metadata, final_chunks


def main():
    collection = setup_chroma()
    print(f"🚀 Починаю заповнення бази з папки: {os.path.abspath(INPUT_DIR)}")
    print(f"🔗 Розмір перекриття (overlap): {OVERLAP_WORD_COUNT} слів")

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
                        current_metadata = metadata_base.copy()
                        current_metadata['chunk_index'] = i

                        # Можна додати в метадані, що це чанк з оверлапом (для відладки)
                        current_metadata['has_overlap'] = i > 0

                        batch_ids.append(chunk_id)
                        batch_documents.append(chunk_text)
                        batch_metadatas.append(current_metadata)
                        total_chunks += 1

                        if len(batch_ids) >= BATCH_SIZE:
                            collection.add(ids=batch_ids, documents=batch_documents, metadatas=batch_metadatas)
                            batch_ids = []
                            batch_documents = []
                            batch_metadatas = []
                            print(f"💾 Записано пакет чанків...")

                    total_files += 1
                    print(f"✅ Оброблено файл: {file} ({len(chunks)} чанків)")

                except Exception as e:
                    print(f"❌ Помилка при обробці {file}: {e}")

    if batch_ids:
        collection.add(ids=batch_ids, documents=batch_documents, metadatas=batch_metadatas)
        print(f"💾 Записано фінальний пакет.")

    print("\n" + "=" * 30)
    print(f"🏁 РОБОТУ ЗАВЕРШЕНО!")
    print(f"📂 Файлів: {total_files}, 🧩 Чанків: {total_chunks}")


if __name__ == "__main__":
    main()