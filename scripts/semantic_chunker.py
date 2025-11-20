import os
import re
from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity

# --- НАЛАШТУВАННЯ ---
INPUT_DIR = "../cache/clean/"  # Вхідна директорія (відносна)
OUTPUT_DIR = "../cache/semantic/"  # Вихідна директорія
SEPARATOR = "\n\n===\n\n"  # Розділювач блоків
SIMILARITY_THRESHOLD = 0.5  # Поріг схожості (0.5 - збалансований)

IGNORE_DIRS = [
    "../cache/static",  # "Сирі" дані (на всяк випадок)
    OUTPUT_DIR,         # Сама папка виводу (щоб не читати те, що пишемо, якщо шляхи перетинаються)
]

print("⏳ Завантаження моделі...")
model = SentenceTransformer('paraphrase-multilingual-MiniLM-L12-v2')
print("✅ Модель готова.")


def extract_header_and_body(text):
    """
    Відділяє YAML-header, щоб не зіпсувати його при чанкінгу.
    """
    match = re.match(r'^(---[\s\S]*?---)\s*(.*)', text, re.DOTALL)
    if match:
        return match.group(1), match.group(2)
    return "", text


def split_into_sentences(text):
    """
    Розбиває текст на речення.
    """
    # Прибираємо зайві пробіли/таби, лишаючи структуру абзаців
    # (Можна замінити \n на пробіл, якщо хочемо ігнорувати фізичні абзаци тексту)
    text = re.sub(r'\s+', ' ', text).strip()

    # Спліт по .!? з наступною великою літерою
    sentences = re.split(r'(?<=[.!?])\s+(?=[A-ZА-ЯІЇЄҐ]|$)', text)
    return [s.strip() for s in sentences if s.strip()]


def semantic_chunk_text(text_body):
    if not text_body:
        return ""

    sentences = split_into_sentences(text_body)

    if len(sentences) < 2:
        return text_body

    # Векторизація
    embeddings = model.encode(sentences)

    final_chunks = []
    current_chunk = [sentences[0]]

    for i in range(1, len(sentences)):
        # Порівнюємо поточне речення з попереднім
        vec_prev = embeddings[i - 1].reshape(1, -1)
        vec_curr = embeddings[i].reshape(1, -1)

        score = cosine_similarity(vec_prev, vec_curr)[0][0]

        # Якщо схожі — клеїмо, якщо ні — ріжемо
        if score >= SIMILARITY_THRESHOLD:
            current_chunk.append(sentences[i])
        else:
            final_chunks.append(" ".join(current_chunk))
            current_chunk = [sentences[i]]

    if current_chunk:
        final_chunks.append(" ".join(current_chunk))

    return SEPARATOR.join(final_chunks)


def process_directory(input_root, output_root, ignore_list):
    # --- [ДОДАНО] Конвертація шляхів у абсолютні для коректної роботи фільтра ---
    abs_input = os.path.abspath(input_root)
    abs_output = os.path.abspath(output_root)
    abs_ignore_set = {os.path.abspath(p) for p in ignore_list}

    print(f"🚀 Старт обробки з папки: {abs_input}")
    print(f"🚫 Ігноруємо папки: {abs_ignore_set}")  # --- [ДОДАНО] Інфо про ігнор

    if not os.path.exists(abs_input):
        print(f"❌ Помилка: Папка '{abs_input}' не знайдена.")
        return

    file_counter = 0

    # --- [ЗМІНА] Використовуємо abs_input у os.walk
    for root, dirs, files in os.walk(abs_input):

        # --- [ДОДАНО] Фільтрація списку папок "на льоту" ---
        # Це запобігає заходу скрипта в заборонені директорії
        dirs[:] = [d for d in dirs if os.path.abspath(os.path.join(root, d)) not in abs_ignore_set]

        for file in files:
            if file.endswith(".txt"):
                full_input_path = os.path.join(root, file)

                # --- [ЗМІНА] Рахуємо відносний шлях від абсолютного кореня
                relative_path = os.path.relpath(root, abs_input)

                # --- [ЗМІНА] Використовуємо abs_output
                target_dir = os.path.join(abs_output, relative_path)
                target_path = os.path.join(target_dir, file)

                os.makedirs(target_dir, exist_ok=True)

                try:
                    with open(full_input_path, 'r', encoding='utf-8') as f_in:
                        content = f_in.read()

                    # 1. Зберегти хедер
                    header, body = extract_header_and_body(content)

                    # 2. Обробити текст
                    chunked_body = semantic_chunk_text(body)

                    # 3. Зібрати назад
                    final_content = f"{header}\n{chunked_body}" if header else chunked_body

                    with open(target_path, 'w', encoding='utf-8') as f_out:
                        f_out.write(final_content)

                    file_counter += 1
                    # print(f"✅ {os.path.join(relative_path, file)}")

                except Exception as e:
                    print(f"❌ Помилка {file}: {e}")

    print(f"\n🏁 Готово. Оброблено файлів: {file_counter}")

if __name__ == "__main__":
    process_directory(INPUT_DIR, OUTPUT_DIR, IGNORE_DIRS)