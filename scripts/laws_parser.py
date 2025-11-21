# zakon.rada.gov.ua

import requests
from bs4 import BeautifulSoup
import re
import os
import time

# ===================== НАЛАШТУВАННЯ =====================
INPUT_FILE = "laws_list.txt"  # Файл зі списком номерів законів
OUTPUT_FOLDER = "../cache/laws_txt"  # Папка для збереження
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
}
DELAY_SECONDS = 0.1  # Пауза між запитами (щоб не отримати бан)
# Регулярний вираз для видалення службових вставок про зміни та редакцію
CHANGES_PATTERN = re.compile(
    r"\{Із змінами, внесеними згідно з [^\}]+\}|"
    r"\{Типове положення доповнено Додатком [^\}]+\}|"
    r"\{Підпункт [^\}]+\}",
    re.UNICODE | re.DOTALL
)
# Регулярний вираз для ігнорування службових блоків (шапка, підписи, додатки)
IGNORE_PATTERNS = re.compile(
    r"^\s*(НАЦІОНАЛЬНЕ АГЕНТСТВО|НАКАЗ|27\.05\.2021|Зареєстровано в Міністерстві|В\. о\. Голови|І\. Пресняков|Керівник Департаменту|Додаток|ФОРМА ЗВІТУВАННЯ|hr|Код акта|Постійна адреса)\s*$",
    re.I | re.MULTILINE
)


# =========================================================

def get_title(soup: BeautifulSoup) -> str:
    """Отримує назву закону з мета-тегів."""
    meta = soup.find("meta", attrs={"name": "twitter:title"})
    if meta and meta.get("content"):
        return meta["content"].strip().rstrip(".")
    return "Без назви"


def extract_clean_text(soup: BeautifulSoup) -> str:
    """Парсить текст закону, зберігаючи структуру, та видаляє службові вставки {} ТІЛЬКИ на початку."""

    txt_div = soup.select_one(".rvts0")
    if not txt_div:
        raise RuntimeError("Не знайдено контейнер тексту (.rvts0)")

    result_lines = []
    initial_brace_cleanup_done = False  # Позначаємо, чи ми вже пройшли початкову зону очищення

    # Збираємо блоки (без глибокої рекурсії)
    content_blocks = txt_div.find_all(['div', 'p', 'em'], recursive=False)

    for block in content_blocks:
        # === Пропускаємо блоки-шапки/підвали, які не є частиною самого положення ===
        if block.name == 'div' and (block.get('class') == ['rvps14'] or block.get('class') == ['rvps8']):
            block_text_check = block.get_text(separator=" ").strip()
            if not ('Про затвердження Типового положення' in block_text_check or
                    'ТИПОВЕ ПОЛОЖЕННЯ' in block_text_check):
                continue

        block_text_raw = block.get_text(separator=" ").strip()
        if not block_text_raw:
            continue

        # Нормалізація пробілів
        block_text = re.sub(r'[^\S\n\r\t]+', ' ', block_text_raw, flags=re.UNICODE)
        block_text = re.sub(r'[ \t]+', ' ', block_text).strip()
        block_text = re.sub(r'\n+', '\n', block_text).strip()

        # === Видалення службових вставок про зміни (по всьому тексту) ===
        block_text = CHANGES_PATTERN.sub('', block_text).strip()

        if not block_text:
            continue

        # === Фільтр шапки/підписів ===
        if IGNORE_PATTERNS.search(block_text):
            continue

        # =================================================================
        # === НОВА ЛОГІКА: Видалення {} ТІЛЬКИ НА ПОЧАТКУ ДОКУМЕНТА ===
        # =================================================================
        if not initial_brace_cleanup_done:
            # 1. Видаляємо весь вміст у фігурних дужках { ... }
            block_text = re.sub(r'\{.*?\}', '', block_text, flags=re.DOTALL).strip()

            # 2. Якщо після цього рядок став порожнім — пропускаємо його
            if not block_text:
                continue

            # 3. Також видаляємо рядки, які містять тільки круглі дужки з датою чи номером акту
            #    (наприклад: "(Із змінами...)", "(в редакції...)" тощо) — теж тільки на початку
            block_text = re.sub(r'^\s*\(.*?\)\s*$', '', block_text).strip()

            # 4. Якщо після всіх чисток рядок порожній — пропускаємо
            if not block_text:
                continue

            # 5. Якщо цей блок уже має змістовний текст (наприклад, "ТИПОВЕ ПОЛОЖЕННЯ", розділ I тощо)
            #    — вважаємо, що початок закінчився
            if re.search(r'ТИПОВЕ ПОЛОЖЕННЯ|I+\.|І+\.|Загальні положення|Основні завдання',
                         block_text, re.I):
                initial_brace_cleanup_done = True
        # Якщо вже пройшли початок — більше НЕ чіпаємо фігурні дужки

        # =================================================================
        # === Форматування заголовків ===
        # =================================================================
        is_major_header = re.match(
            r"^\s*(ТИПОВЕ ПОЛОЖЕННЯ|I+\.\s+Загальні положення|II+\.|III+\.|IV+\.|V+\.|Керівник)",
            block_text, re.I | re.UNICODE
        )

        if is_major_header:
            result_lines.append("\n" + block_text + "\n")
        else:
            result_lines.append(block_text)

    # === Збірка фінального тексту ===
    final_content = "\n\n".join(filter(None, (line.strip() for line in result_lines)))

    # Додаткове очищення залишків шапки наказу
    final_content = re.sub(r'^НАЦІОНАЛЬНЕ АГЕНТСТВО.*?НАКАЗУЮ:\s*', '', final_content,
                           flags=re.DOTALL | re.IGNORECASE).strip()

    # Нормалізація відступів
    final_content = re.sub(r'\n{3,}', '\n\n', final_content).strip()

    # Виправлення артефактів типу "- 1" → "-1"
    final_content = final_content.replace('- 1', '-1').replace('- 9', '-9')

    return final_content

def process_law(law_number: str):
    """Завантажує та зберігає один закон."""
    url = f"https://zakon.rada.gov.ua/laws/show/{law_number}/print"
    print(f"--> Обробка: {law_number} ({url})")

    try:
        r = requests.get(url, headers=HEADERS, timeout=30)
        r.raise_for_status()
        r.encoding = "utf-8"

        soup = BeautifulSoup(r.text, "html.parser")

        title_raw = get_title(soup)
        # Очищення імені файлу
        safe_title = re.sub(r'[\\/:*?"<>|]', "_", title_raw)
        # Обрізаємо назву, якщо вона дуже довга (Windows має ліміт на шлях)
        safe_title = safe_title[:100]

        filename = f"{law_number.replace('/', '_')} {safe_title}.txt"
        full_path = os.path.join(OUTPUT_FOLDER, filename)

        content = extract_clean_text(soup)

        if not content:
            print(f"   [УВАГА] Текст закону порожній або не розпізнаний: {law_number}")
            return

        with open(full_path, "w", encoding="utf-8") as f:
            f.write(f"---\n")
            f.write(f"type: law\n")
            f.write(f"title: \"{title_raw}\"\n")
            f.write(f"number-in-type: \"{law_number}\"\n")
            f.write(f"source: {url}\n")
            f.write(f"---\n\n")
            f.write(content)

        print(f"   [OK] Збережено: {filename}")

    except Exception as e:
        print(f"   [ПОМИЛКА] Не вдалося обробити {law_number}: {e}")


# ===================== ЗАПУСК =====================
if __name__ == "__main__":
    if not os.path.exists(OUTPUT_FOLDER):
        os.makedirs(OUTPUT_FOLDER)

    if not os.path.exists(INPUT_FILE):
        print(f"Помилка: Файл '{INPUT_FILE}' не знайдено!")
        print("Створіть файл та додайте туди номери законів.")
        exit(1)

    # Читаємо список законів
    with open(INPUT_FILE, "r", encoding="utf-8") as f:
        law_list = [line.strip() for line in f if line.strip()]

    print(f"Знайдено законів для обробки: {len(law_list)}")
    print("=" * 70)

    for i, law_num in enumerate(law_list, 1):
        print(f"Закон {i}/{len(law_list)}:")
        process_law(law_num)

        # Пауза між запитами
        if i < len(law_list):
            time.sleep(DELAY_SECONDS)

    print("=" * 70)
    print("ВСІ ЗАВДАННЯ ЗАВЕРШЕНО.")