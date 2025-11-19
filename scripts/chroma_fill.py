import os
import re
import chromadb
from chromadb.utils import embedding_functions

# --- НАЛАШТУВАННЯ ---
INPUT_DIR = "../cache/semantic/"  # Папка з готовими файлами (після семантичного поділу)
DB_PATH = "../chroma_db"  # Де створити базу даних (папка)
COLLECTION_NAME = "legal_docs"  # Назва колекції в базі
SEPARATOR = "==="  # Розділювач чанків (як у вашому прикладі)

# Налаштування моделі для векторизації
# Використовуємо ту ж саму модель, що і для розбиття, щоб логіка зберігалась
EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


def setup_chroma():
    """Ініціалізація клієнта ChromaDB та функції ембедінгу"""
    print(f"⏳ Підключення моделі {EMBEDDING_MODEL}...")

    # Створюємо функцію ембедінгу, яка буде автоматично векторизувати текст при додаванні
    emb_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
        model_name=EMBEDDING_MODEL
    )

    # Створюємо клієнт (PersistentClient зберігає дані на диск)
    client = chromadb.PersistentClient(path=DB_PATH)

    # Створюємо або отримуємо колекцію
    collection = client.get_or_create_collection(
        name=COLLECTION_NAME,
        embedding_function=emb_fn
    )
    print(f"✅ База даних готова в папці: {DB_PATH}")
    return collection


def parse_header(header_text):
    """
    Парсить YAML-подібний хедер у словник metadata.
    Приклад: title: "Назва" -> {'title': 'Назва'}
    """
    metadata = {}
    # Проходимо по кожному рядку
    for line in header_text.split('\n'):
        line = line.strip()
        if not line or line == "---":
            continue

        # Шукаємо пару ключ: значення
        # Regex ловить: (ключ): (пробіли) ("значення" або просто значення)
        match = re.match(r'^([\w-]+):\s*"?([^"]+)"?$', line)
        if match:
            key = match.group(1)
            value = match.group(2)
            metadata[key] = value

    return metadata


def process_file(filepath):
    """Читає файл, витягує хедер і чанки"""
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    # 1. Розділення на Хедер і Тіло
    # Шукаємо блок між першими двома ---
    header_match = re.match(r'^---\s*\n(.*?)\n---\s*\n(.*)', content, re.DOTALL)

    if header_match:
        header_raw = header_match.group(1)
        body_raw = header_match.group(2)
        metadata = parse_header(header_raw)
    else:
        # Якщо хедера немає, повертаємо пусті метадані
        print(f"⚠️ Попередження: Не знайдено хедер у файлі {filepath}")
        metadata = {"source": filepath, "title": os.path.basename(filepath)}
        body_raw = content

    # 2. Розбиття тіла на чанки по розділювачу
    # Використовуємо split, і чистимо кожен чанк від зайвих пробілів
    chunks = [c.strip() for c in body_raw.split(SEPARATOR) if c.strip()]

    return metadata, chunks


def main():
    collection = setup_chroma()

    print(f"🚀 Починаю заповнення бази з папки: {os.path.abspath(INPUT_DIR)}")

    total_files = 0
    total_chunks = 0

    # Списки для batch-додавання (щоб не додавати по одному)
    batch_ids = []
    batch_documents = []
    batch_metadatas = []

    BATCH_SIZE = 100  # Розмір порції для запису в БД

    for root, dirs, files in os.walk(INPUT_DIR):
        for file in files:
            if file.endswith(".txt"):
                filepath = os.path.join(root, file)
                filename = file  # Для формування ID

                try:
                    # Парсинг файлу
                    metadata_base, chunks = process_file(filepath)

                    for i, chunk_text in enumerate(chunks):
                        # Формуємо унікальний ID: назва_файлу + індекс_чанку
                        # Можна додати хеш, якщо назви файлів можуть дублюватись у різних папках
                        chunk_id = f"{filename}_chunk_{i}"

                        # Копіюємо метадані і додаємо туди номер чанку (опціонально)
                        # Важливо: metadata значення мають бути str, int, float або bool
                        current_metadata = metadata_base.copy()
                        current_metadata['chunk_index'] = i

                        # Додаємо в буфер
                        batch_ids.append(chunk_id)
                        batch_documents.append(chunk_text)
                        batch_metadatas.append(current_metadata)

                        total_chunks += 1

                        # Якщо буфер повний - пишемо в базу
                        if len(batch_ids) >= BATCH_SIZE:
                            collection.add(
                                ids=batch_ids,
                                documents=batch_documents,
                                metadatas=batch_metadatas
                            )
                            # Очистка буфера
                            batch_ids = []
                            batch_documents = []
                            batch_metadatas = []
                            print(f"💾 Записано пакет з {BATCH_SIZE} чанків...")

                    total_files += 1
                    print(f"✅ Оброблено файл: {file} ({len(chunks)} чанків)")

                except Exception as e:
                    print(f"❌ Помилка при обробці {file}: {e}")

    # Записуємо залишки, які не влізли в останній пакет
    if batch_ids:
        collection.add(
            ids=batch_ids,
            documents=batch_documents,
            metadatas=batch_metadatas
        )
        print(f"💾 Записано фінальний пакет з {len(batch_ids)} чанків.")

    print("\n" + "=" * 30)
    print(f"🏁 РОБОТУ ЗАВЕРШЕНО!")
    print(f"📂 Файлів оброблено: {total_files}")
    print(f"🧩 Всього чанків додано: {total_chunks}")
    print(f"💾 Шлях до бази: {os.path.abspath(DB_PATH)}")


if __name__ == "__main__":
    main()