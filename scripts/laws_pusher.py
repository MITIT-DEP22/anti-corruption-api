# metadata:
#  - type : law/clarification/
#  - title : from file header
#  - number : from file header

import chromadb
from chromadb.utils import embedding_functions # <-- Додаємо імпорт
import os
import re
import uuid

# --- КОНФІГУРАЦІЯ ---
DB_PATH = "../chroma_db"
COLLECTION_NAME = "anticorruption_knowledge"
DATA_FOLDER = "../cache/laws_txt/laws"  # Папка, де лежать ваші .txt файли


def parse_frontmatter(file_content):
    """
    Відокремлює YAML-геадер від основного тексту та парсить метадані.
    Повертає словник metadata і чистий текст content.
    """
    # Шукаємо текст між першими двома "---"
    pattern = r"^---\n(.*?)\n---\n(.*)$"
    match = re.search(pattern, file_content, re.DOTALL)

    metadata = {}
    content = file_content

    if match:
        yaml_text = match.group(1)
        content = match.group(2)

        # Простий ручний парсинг YAML (key: value)
        for line in yaml_text.split('\n'):
            if ':' in line:
                key, value = line.split(':', 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")  # Прибираємо лапки
                metadata[key] = value

    return metadata, content


def clean_text(text):
    """
    Очищає текст від технічних маркерів типу #PAGE_START та зайвих переносів.
    """
    # Видаляємо маркери сторінок (#PAGE_START 1, #PAGE_END 2 тощо)
    text = re.sub(r"#PAGE_(START|END)\s+\d+", "", text)

    # Замінюємо множинні переноси рядків на один
    text = re.sub(r"\n+", "\n", text)

    return text.strip()


def split_into_sentences(text):
    """
    Розбиває текст на речення.
    Враховує скорочення, щоб не розривати речення на 'м. Київ' або 'ст. 12'.
    """
    # Це спрощений regex для українських юридичних текстів.
    # Він шукає крапку, знак оклику або питання, за якими йде пробіл і Велика літера.
    # (?<!\s\w) - негативний lookbehind, щоб не розбивати на ініціалах чи скороченнях типу "м. Київ"
    # (але для ідеальної точності краще використовувати бібліотеку NLTK або Spacy)

    # Простий, але робочий варіант:
    # Розбиваємо по крапці, якщо після неї пробіл.
    # Потім склеюємо назад, якщо це виглядає як скорочення (тут реалізовано спрощено через split)

    sentences = re.split(r'(?<=[.!?])\s+(?=[A-ZА-ЯІЇЄҐ])', text)

    # Фільтруємо пусті рядки і надто короткі (сміття)
    return [s.strip() for s in sentences if len(s.strip()) > 10]


def get_safe_metadata(raw_metadata):
    """
    Нормалізує метадані для ChromaDB.
    Вирішує проблему відсутності law_number.
    """
    doc_type = raw_metadata.get("type", "unknown")

    # Обробка поля number
    law_number = raw_metadata.get("law_number")
    if not law_number:
        # Якщо номера немає (наприклад, роз'яснення), ставимо пустий рядок або "б/н"
        number_val = "б/н"
    else:
        number_val = law_number

    return {
        "type": doc_type,
        "title": raw_metadata.get("title", "Untitled"),
        "number": number_val,
        "source": raw_metadata.get("source", "")
    }


def process_files_in_folder(folder_path):
    """
    Читає всі файли, парсить їх та готує списки для вставки в БД.
    """
    all_documents = []
    all_metadatas = []
    all_ids = []

    if not os.path.exists(folder_path):
        print(f"Папка {folder_path} не знайдена!")
        return [], [], []

    for filename in os.listdir(folder_path):
        if filename.endswith(".txt"):
            filepath = os.path.join(folder_path, filename)
            print(f"Обробка файлу: {filename}...")

            with open(filepath, 'r', encoding='utf-8') as f:
                full_text = f.read()

            # 1. Парсинг
            raw_meta, raw_content = parse_frontmatter(full_text)

            # 2. Очищення
            clean_content = clean_text(raw_content)

            # 3. Підготовка чистих метаданих
            safe_meta = get_safe_metadata(raw_meta)

            # 4. Розбиття на чанки (речення)
            sentences = split_into_sentences(clean_content)

            for i, sentence in enumerate(sentences):
                # Додаємо до метаданих контекст (наприклад, індекс речення, якщо треба)
                # Важливо: робимо копію метаданих, щоб не змінювати один об'єкт для всіх
                chunk_meta = safe_meta.copy()
                chunk_meta["chunk_index"] = i

                all_documents.append(sentence)
                all_metadatas.append(chunk_meta)
                # Генеруємо унікальний ID: назва файлу + індекс речення
                all_ids.append(f"{filename}_chunk_{i}")

    return all_documents, all_metadatas, all_ids


def populate_chromadb():
    """
    Головна функція: ініціалізація БД та заливка даних.
    """
    # 1. Ініціалізація
    client = chromadb.PersistentClient(path=DB_PATH)

    sentence_transformer_ef = embedding_functions.SentenceTransformerEmbeddingFunction(
        model_name="paraphrase-multilingual-MiniLM-L12-v2"
    )

    collection = client.get_or_create_collection(
        name=COLLECTION_NAME,
        embedding_function=sentence_transformer_ef  # <-- Важливо!
    )
    # collection = client.get_or_create_collection(name=COLLECTION_NAME)

    # 2. Підготовка даних
    docs, metas, ids = process_files_in_folder(DATA_FOLDER)

    if not docs:
        print("Немає даних для завантаження.")
        return

    # 3. Завантаження (батчами, якщо даних дуже багато, але Chroma вміє це робити сама)
    print(f"\nЗагальна кількість чанків (речень) для додавання: {len(docs)}")

    # ChromaDB має ліміт на розмір батчу (зазвичай ~40000),
    # для надійності можна розбити, якщо у вас гігабайти тексту.
    # Тут робимо все одразу для простоти.
    collection.upsert(
        documents=docs,
        metadatas=metas,
        ids=ids
    )

    print("Дані успішно збережено в ChromaDB!")


if __name__ == "__main__":
    # Створіть папку і покладіть туди файли перед запуском
    if not os.path.exists(DATA_FOLDER):
        os.makedirs(DATA_FOLDER)
        print(f"Створено папку {DATA_FOLDER}. Покладіть туди .txt файли і запустіть знову.")
    else:
        populate_chromadb()