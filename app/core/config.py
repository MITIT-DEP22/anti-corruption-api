from pydantic import BaseSettings
import os


class Settings(BaseSettings):
    APP_NAME: str = os.getenv("APP_NAME", "A.R.T.E.M.I.D.A")

    # --- OLLAMA ---
    OLLAMA_API_URL: str = os.getenv("OLLAMA_API_URL", "http://localhost:11434")
    OLLAMA_LLM_MODEL: str = os.getenv("LLM_MODEL", "gemma3:12b")

    # --- CRYPTO ---
    AES_ENCRYPTION_KEY: str = os.getenv("AES_ENCRYPTION_KEY", "change_this_to_32_bytes_key_in_production")
    HASH_SECRET_KEY: str = os.getenv("HASH_SECRET_KEY", "default-secret")

    # --- NEO4J ---
    NEO4J_URI: str = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    NEO4J_USER: str = os.getenv("NEO4J_USER", "neo4j")
    NEO4J_PASSWORD: str = os.getenv("NEO4J_PASSWORD", "password")

    # --- ENTITY RESOLUTION (Система балів) ---
    ENTITY_MATCH_THRESHOLD: int = 80

    # Пріоритет 1: Унікальні ID (якщо пощастило і вони є)
    WEIGHT_ID_MATCH: int = 100

    # Пріоритет 2: Сім'я (Найсильніший непрямий фактор)
    # Якщо імена родичів збігаються - це майже гарантія
    WEIGHT_FAMILY_MATCH: int = 50

    # Пріоритет 3: Регіон (Стабільний фактор)
    WEIGHT_REGION_MATCH: int = 40

    # Додатково (можна додати дату народження, якщо вона є)
    WEIGHT_BIRTHDAY_MATCH: int = 20

    class Config:
        env_file = ".env"


settings = Settings()