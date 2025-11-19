# antycorportal.nazk.gov.ua

import os
import time
import requests
from bs4 import BeautifulSoup

# --- НАЛАШТУВАННЯ
# Папки для збереження результатів
TXT_OUTPUT_FOLDER = "../cache/risks"
BASE_URL_TEMPLATE = "https://antycorportal.nazk.gov.ua/risks/{}/?print=1"
SOURCE_URL_TEMPLATE = "https://antycorportal.nazk.gov.ua/risks/{}/"

# Хедери для імітації браузера
HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
}


def setup_directories():
    if not os.path.exists(TXT_OUTPUT_FOLDER):
        os.makedirs(TXT_OUTPUT_FOLDER)


def clean_text(text):
    if not text: return ""
    return "\n".join([line.strip() for line in text.split('\n') if line.strip()])


def parse_html_to_text(html_content):
    soup = BeautifulSoup(html_content, 'html.parser')

    # --- ЗАГОЛОВОК ---
    h1_tag = soup.select_one('.row_h1 h1') or soup.find('h1')
    title = h1_tag.get_text(strip=True) if h1_tag else "Без назви"

    if title == "Без назви":
        return None, None

    blocks = []

    # --- 1. РІВЕНЬ РИЗИКУ ---
    level_block = soup.select_one('.info_level')
    if level_block:
        level_text = level_block.get_text(separator=" ", strip=True)
        blocks.append(f"=== РІВЕНЬ РИЗИКУ ===\n{level_text}")

    # --- 2. ЗАГАЛЬНА ІНФОРМАЦІЯ ---
    risk_item = soup.select_one('.risk_item')
    if risk_item:
        meta_text = risk_item.get_text(separator="\n", strip=True)
        blocks.append(f"=== ЗАГАЛЬНА ІНФОРМАЦІЯ ===\n{meta_text}")

    # --- 3. ОПИС ---
    description_div = soup.select_one('.description')
    if description_div:
        desc_text_div = description_div.select_one('.descr')
        body = desc_text_div.get_text(separator="\n", strip=True) if desc_text_div else ""
        blocks.append(f"=== ОПИС РИЗИКУ ===\n{body}")

    # --- 4. НАСЛІДКИ ТА ДЖЕРЕЛА ---
    effects_container = soup.select_one('.effects')
    if effects_container:
        blocks.append("=== НАСЛІДКИ ТА ДЖЕРЕЛА ===")
        for eff in effects_container.select('.effect'):
            t = eff.select_one('.title').get_text(strip=True) if eff.select_one('.title') else "Наслідок"
            d = eff.select_one('.effect_description').get_text(separator="\n", strip=True) if eff.select_one(
                '.effect_description') else ""
            blocks.append(f"[{t}]\n{d}")

    # --- 5. СПОСОБИ МІНІМІЗАЦІЇ ---
    min_risk = soup.select_one('.minrisk')
    if min_risk:
        blocks.append("=== СПОСОБИ МІНІМІЗАЦІЇ ===")
        tabs = min_risk.select('.htabs a')
        contents = min_risk.select('.tab-content')

        # Збираємо пари заголовок-контент
        for i, tab in enumerate(tabs):
            tab_name = tab.get_text(strip=True)
            content_text = ""
            if i < len(contents):
                content_text = contents[i].get_text(separator="\n", strip=True)
            blocks.append(f"--- {tab_name} ---\n{content_text}")

    # --- 6. ПІДТВЕРДЖЕННЯ ІСНУВАННЯ (Fixed Logic) ---
    confirm_block = soup.select_one('.confirmation')
    if confirm_block:
        blocks.append("=== ПІДТВЕРДЖЕННЯ ІСНУВАННЯ РИЗИКУ ===")

        # У структурі HTML .htabs і .tab-content йдуть один за одним як сусіди
        # Ми знаходимо всі заголовки та всі блоки контенту всередині .confirmation
        c_tabs = confirm_block.select('.htabs a')
        c_contents = confirm_block.select('.tab-content')

        for i, tab in enumerate(c_tabs):
            tab_name = tab.get_text(strip=True)
            blocks.append(f"\n--- {tab_name} ---")

            if i < len(c_contents):
                content_div = c_contents[i]
                # Перевіряємо, чи є тут список айтемів (swiper-slide / confirm_item)
                items = content_div.select('.confirm_item')

                if items:
                    for item in items:
                        # Витягуємо заголовок (часто це посилання)
                        i_title = item.select_one('.title')
                        i_title_text = i_title.get_text(strip=True) if i_title else ""

                        # Витягуємо опис
                        i_desc = item.select_one('.desc')
                        i_desc_text = i_desc.get_text(separator="\n", strip=True) if i_desc else ""

                        blocks.append(f"Заголовок: {i_title_text}\nОпис: {i_desc_text}\n")
                else:
                    # Якщо це не список айтемів, а просто текст (наприклад "Немає даних" або лінк на реєстр)
                    text_content = content_div.get_text(separator="\n", strip=True)
                    if text_content:
                        blocks.append(text_content)

    # --- 7. ТЕГУВАННЯ (New Logic) ---
    tags_div = soup.select_one('.tags')
    if tags_div:
        tags_items = tags_div.select('.tags_items a')
        if tags_items:
            tag_list = [tag.get_text(strip=True) for tag in tags_items]
            blocks.append(f"=== ТЕГИ ===\n{', '.join(tag_list)}")

    full_text = "\n\n".join(blocks)
    return title, full_text


def save_to_txt(risk_id, text, title):
    filename = f"risk_{risk_id}.txt"
    filepath = os.path.join(TXT_OUTPUT_FOLDER, filename)
    source_url = SOURCE_URL_TEMPLATE.format(risk_id)

    # Header YAML
    header = (
        "---\n"
        "type: risk\n"
        f'title: "{title.replace('"', "'")}"\n'
        f'number-in-type: "{risk_id}"\n'
        f"source: {source_url}\n"
        "---\n\n"
    )

    with open(filepath, "w", encoding="utf-8") as f:
        f.write(header)
        f.write(text)
    print(f"[+] Збережено: {filename}")


def main():
    setup_directories()
    risk_id = 1
    consecutive_errors = 0
    MAX_CONSECUTIVE_ERRORS = 40

    while True:
        url = BASE_URL_TEMPLATE.format(risk_id)
        print(f"Обробка ID {risk_id}...", end=" ", flush=True)

        try:
            response = requests.get(url, headers=HEADERS, timeout=10)

            if response.status_code == 200:
                title, text = parse_html_to_text(response.text)

                if title:
                    print(f"OK")
                    save_to_txt(risk_id, text, title)
                    consecutive_errors = 0
                else:
                    print("SKIP (Empty)")
                    consecutive_errors += 1
            elif response.status_code == 404:
                print("404")
                consecutive_errors += 1
            else:
                print(f"Status {response.status_code}")
                consecutive_errors += 1

        except Exception as e:
            print(f"Error: {e}")
            consecutive_errors += 1

        if consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
            print(f"\nЗавершено роботу (ліміт помилок: {MAX_CONSECUTIVE_ERRORS}).")
            break

        risk_id += 1
        time.sleep(0.1)


if __name__ == "__main__":
    main()