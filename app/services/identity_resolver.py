import uuid
import re
from typing import List, Dict, Any


class IdentityResolver:
    def __init__(self, db_service, crypto_service):
        self.db = db_service
        self.crypto = crypto_service  # <--- Додали крипто-сервіс

        self.SCORE_THRESHOLD = 40
        self.WEIGHT_FAMILY = 50
        self.WEIGHT_REGION = 30
        self.WEIGHT_WORK = 10

    def _normalize(self, text: str) -> str:
        # Та сама нормалізація, що і в risks.py
        if not text: return ""
        return re.sub(r'[^a-zA-Zа-яА-ЯіІїЇєЄґҐ0-9]', '', str(text)).lower()

    def resolve_declarant_uuid(self, profile: Dict[str, Any]) -> str:
        candidates = self.db.find_candidates_by_names(profile["search_key"])

        if not candidates:
            return str(uuid.uuid4())

        best_candidate = None
        max_score = 0

        for cand in candidates:
            score = self._calculate_score(profile, cand)
            if score > max_score:
                max_score = score
                best_candidate = cand

        if best_candidate and max_score >= self.SCORE_THRESHOLD:
            print(f"MATCH FOUND! Score: {max_score}. UUID: {best_candidate['uuid']}")
            return best_candidate['uuid']
        else:
            print(f"NO MATCH. Max Score: {max_score}. New UUID generated.")
            return str(uuid.uuid4())

    def _calculate_score(self, new_profile: dict, db_candidate: dict) -> int:
        score = 0

        # --- 1. СІМ'Я (+50) ---
        # Хешуємо імена з нової декларації
        new_family_hashes = set()
        for name in new_profile.get("family_names", []):
            norm_name = self._normalize(name)
            if norm_name:
                new_family_hashes.add(self.crypto.hash_data(norm_name))

        # Отримуємо хеші з бази (вони там можуть бути None, якщо база стара)
        db_family_hashes = set(db_candidate.get("family_hashes") or [])

        if not new_family_hashes.isdisjoint(db_family_hashes):
            score += self.WEIGHT_FAMILY

        # --- 2. РЕГІОН (+30) ---
        raw_region = new_profile.get("region")
        if raw_region:
            # Хешуємо регіон з нової декларації
            new_region_hash = self.crypto.hash_data(self._normalize(raw_region))
            db_region_hash = db_candidate.get("region_hash")

            if db_region_hash and new_region_hash == db_region_hash:
                score += self.WEIGHT_REGION

        # --- 3. РОБОТА (+10) --- (ЄДРПОУ не шифруються, порівнюємо як є)
        new_works = set(new_profile.get("work_edrpous", []))
        db_works = set(db_candidate.get("work_edrpous", []))
        new_works.discard("")
        new_works.discard(None)

        if not new_works.isdisjoint(db_works):
            score += self.WEIGHT_WORK

        return score