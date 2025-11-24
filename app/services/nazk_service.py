# app/services/nazk_service.py
import httpx
from fastapi import HTTPException


class NazkService:
    BASE_URL = "https://public-api.nazk.gov.ua/v2"

    async def search(
            self,
            query: str,
            page: int = 1,
            declaration_type: int = None,  # <--- Додали
            declaration_year: int = None  # <--- Додали
    ):
        params = {"query": query, "page": page}

        # Додаємо їх у параметри запиту до НАЗК, якщо вони існують
        if declaration_type:
            params["declaration_type"] = declaration_type

        if declaration_year:
            params["declaration_year"] = declaration_year

        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                # Тепер параметри полетять на сервер НАЗК
                r = await client.get(f"{self.BASE_URL}/documents/list", params=params)
                r.raise_for_status()

                # Отримуємо список документів
                data = r.json().get("data", [])
                results = []

                for item in data:
                    # --- ГОЛОВНЕ ВИПРАВЛЕННЯ ---
                    # Основні дані лежать глибоко в структурі: data -> step_1 -> data
                    # Використовуємо ланцюжок .get(), щоб уникнути помилок, якщо поля немає
                    document_data = item.get("data", {}).get("step_1", {}).get("data", {})

                    # 1. Дістаємо ПІБ з вкладеного об'єкта
                    # У JSON НАЗК ключі: 'lastname', 'firstname', 'middlename'
                    l_name = document_data.get("lastname", "")
                    f_name = document_data.get("firstname", "")
                    m_name = document_data.get("middlename", "")  # У JSON це 'middlename', не 'patronymic'

                    full_name_parts = [l_name, f_name, m_name]
                    # Збираємо ПІБ, відфільтровуючи порожні значення (напр. якщо немає по батькові)
                    full_name = " ".join(part for part in full_name_parts if part)

                    # 2. Дістаємо Місце роботи та Посаду
                    # У JSON ключі: 'workPlace', 'workPost'
                    place_of_work = document_data.get("workPlace") or "Не вказано"
                    position = document_data.get("workPost") or "Не вказано"

                    # 3. Формуємо об'єкт для React
                    normalized_item = {
                        "id": item.get("id"),
                        "declaration_year": item.get("declaration_year"),
                        "declaration_type": item.get("declaration_type"),
                        "date": item.get("date"),

                        # Нормалізовані поля, які чекає фронтенд
                        "full_name": full_name,
                        "place_of_work": place_of_work,
                        "position": position
                    }
                    results.append(normalized_item)

                return results

            except Exception as e:
                print(f"[NAZK API ERROR] {e}")
                # Можна повернути порожній список або прокинути помилку далі
                return []

    async def get_by_id(self, doc_id: str):
        async with httpx.AsyncClient(timeout=30.0) as client:
            r = await client.get(f"{self.BASE_URL}/documents/{doc_id}")
            if r.status_code == 404:
                raise HTTPException(404, "Декларація не знайдена в НАЗК")
            r.raise_for_status()
            return r.json()