import os
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    APP_NAME: str = os.getenv("APP_NAME", "A.R.T.E.M.I.D.A")

    ENABLE_ENCRYPTION: bool = False  # ← просто вмикач

    # --- OLLAMA ---
    OLLAMA_API_URL: str = os.getenv("OLLAMA_API_URL", "http://localhost:11434")
    OLLAMA_LLM_MODEL: str = os.getenv("LLM_MODEL", "gemma3:12b")

    # --- CHROME_DB ---
    CHROMA_DB_PATH: str = os.getenv("CHROMA_DB_PATH", "./chroma_db")  # Додав дефолт
    CHROMA_COLLECTION_NAME: str = os.getenv("CHROMA_COLLECTION_NAME", "documents")
    EMBEDDING_MODEL: str = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
    N_RESULTS: int = int(os.getenv("N_RESULTS", "3"))

    # --- CRYPTO & NEO4J ---
    AES_ENCRYPTION_KEY: str = os.getenv("AES_ENCRYPTION_KEY", "change_this_to_32_bytes_key_in_production")
    HASH_SECRET_KEY: str = os.getenv("HASH_SECRET_KEY", "default-secret")
    NEO4J_URI: str = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    NEO4J_USER: str = os.getenv("NEO4J_USER", "neo4j")
    NEO4J_PASSWORD: str = os.getenv("NEO4J_PASSWORD", "password")

    # --- POSTGRESQL (SQLAlchemy) ---
    DATABASE_URL: str = os.getenv("DATABASE_URL", "postgresql+psycopg2://user:password@localhost:5432/db")


    # --- ENTITY RESOLUTION ---
    ENTITY_MATCH_THRESHOLD: int = 80
    WEIGHT_ID_MATCH: int = 100
    WEIGHT_FAMILY_MATCH: int = 50
    WEIGHT_REGION_MATCH: int = 40
    WEIGHT_BIRTHDAY_MATCH: int = 20

    # --- DOCUMENTS ---
    # Словник: slug -> Human Readable Name
    SUPPORTED_DOCUMENTS: dict = {
        "conflict_report": "Повідомлення про конфлікт інтересів",
        "corruption_report": "Повідомлення про корупційне правопорушення",
    }

    # Словник: slug -> Template Filename
    DOCUMENT_TEMPLATES: dict = {
        "conflict_report": "conflict_report.docx",
        "corruption_report": "corruption_report.docx"
    }

    TEMPLATES_DIR: str = os.getenv("TEMPLATES_DIR", "app/templates")

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()