import os
import re
import shutil

# --- НАЛАШТУВАННЯ ---
INPUT_DIR = "../cache/"  # Папка з "брудними" txt файлами
OUTPUT_DIR = "../cache/clean/"  # Папка, куди збережеться результат
RISKS_DIR = "../cache/risks"     # Цю папку просто копіюємо без очищення

IGNORE_DIRS = [
    "../cache/clean",
    "../cache/semantic",
    OUTPUT_DIR,
]


def extract_header_and_body(text):
    """
    Відокремлює існуючий YAML-header від основного тексту.
    Повертає (header, body).
    """
    # Шукаємо блок між потрійними дефісами на початку файлу
    match = re.match(r'^(---[\s\S]*?---)\s*(.*)', text, re.DOTALL)
    if match:
        return match.group(1), match.group(2)
    else:
        # Якщо хедера немає, повертаємо пустий рядок і весь текст
        return "", text


def clean_legal_text(text):
    lines = text.split('\n')
    cleaned_lines = []

    # --- ЕТАП 1: ФІЛЬТРАЦІЯ (Видалення сміття) ---
    for line in lines:
        line = line.strip()

        if not line:
            continue

        # ВИДАЛЯЄМО маркери сторінок (як ви і просили)
        if "#PAGE_START" in line or "#PAGE_END" in line:
            continue

        # Видалення рядків, що складаються тільки з цифр (номери сторінок внизу)
        if re.match(r'^\d+$', line):
            continue

        # Видалення рядків Змісту (текст..... цифра)
        if re.search(r'\.{3,}\s*\d+$', line):
            continue

        cleaned_lines.append(line)

    # --- ЕТАП 2: СКЛЕЮВАННЯ (Merge) ---
    merged_text = []
    if not cleaned_lines:
        return ""

    current_buffer = cleaned_lines[0]

    # Знаки, які свідчать про кінець речення
    sentence_enders = ('.', '!', '?', ':', ';', '”', '"')

    for i in range(1, len(cleaned_lines)):
        next_line = cleaned_lines[i]

        # Логіка склеювання:
        is_sentence_end = current_buffer.endswith(sentence_enders)

        # Перевірка: наступний рядок починається з малої літери
        starts_lower = next_line[0].islower()

        # Перевірка: наступний рядок це елемент списку (1., 1), - )
        starts_list_item = re.match(r'^(\d+\)|\d+\.|-|\u2022)', next_line) is not None

        # Перевірка на явний перенос (дефіс в кінці)
        ends_hyphen = current_buffer.endswith(('-', '–'))

        # Перевірка на перерахування (кома в кінці)
        ends_comma = current_buffer.endswith(',')

        # Умови для об'єднання рядків
        should_merge = (
                (not is_sentence_end and starts_lower) or \
                ends_hyphen or \
                ends_comma or \
                (not is_sentence_end and not starts_list_item)
        )

        if should_merge:
            if current_buffer.endswith('-'):
                # Де-гіфенізація: "коруп- \n ція" -> "корупція"
                current_buffer = current_buffer[:-1] + next_line
            else:
                # Просто склеюємо через пробіл
                current_buffer += " " + next_line
        else:
            merged_text.append(current_buffer)
            current_buffer = next_line

    merged_text.append(current_buffer)

    return "\n\n".join(merged_text)


def process_directory(input_path_str, output_path_str):
    abs_input = os.path.abspath(input_path_str)
    abs_output = os.path.abspath(output_path_str)
    abs_risks = os.path.abspath(RISKS_DIR)

    # Перетворюємо ігноровані директорії в абсолютні шляхи
    abs_ignore_set = {os.path.abspath(p) for p in IGNORE_DIRS}

    print(f"Вхідна папка: {abs_input}")
    print(f"Вихідна папка: {abs_output}")
    print(f"Папка risks (буде просто скопійована): {abs_risks}")

    if not os.path.exists(abs_input):
        print(f"ПОМИЛКА: Директорія {abs_input} не існує.")
        return

    file_counter_cleaned = 0
    file_counter_copied = 0

    for root, dirs, files in os.walk(abs_input):
        current_root_abs = os.path.abspath(root)

        # --- Пропускаємо повністю ігноровані папки ---
        dirs[:] = [d for d in dirs if os.path.abspath(os.path.join(root, d)) not in abs_ignore_set]

        # --- Визначаємо, чи це папка risks (або її підпапка) ---
        is_risks_subdir = current_root_abs.startswith(abs_risks)

        for file in files:
            if not file.endswith(".txt"):
                continue

            full_input_path = os.path.join(root, file)
            relative_path = os.path.relpath(root, abs_input)
            target_dir = os.path.join(abs_output, relative_path)
            os.makedirs(target_dir, exist_ok=True)
            target_file_path = os.path.join(target_dir, file)

            try:
                if is_risks_subdir:
                    # Просто копіюємо файл як є (без будь-якої обробки)
                    shutil.copy2(full_input_path, target_file_path)
                    file_counter_copied += 1
                    # print(f"Копіюємо без змін: {os.path.join(relative_path, file)}")
                else:
                    # Звичайна очистка
                    with open(full_input_path, 'r', encoding='utf-8') as f_in:
                        raw_content = f_in.read()

                    header, body = extract_header_and_body(raw_content)
                    cleaned_body = clean_legal_text(body)

                    final_content = f"{header}\n{cleaned_body}" if header else cleaned_body

                    with open(target_file_path, 'w', encoding='utf-8') as f_out:
                        f_out.write(final_content.strip() + "\n")

                    file_counter_cleaned += 1
                    # print(f"Очищено: {os.path.join(relative_path, file)}")

            except Exception as e:
                print(f"Помилка при обробці {file}: {e}")

    print(f"\nЗавершено!")
    print(f"   Очищено та збережено: {file_counter_cleaned} файлів")
    print(f"   Просто скопійовано (з risks): {file_counter_copied} файлів")

# --- ЗАПУСК ---
if __name__ == "__main__":
    process_directory(INPUT_DIR, OUTPUT_DIR)