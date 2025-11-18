from pydantic import BaseSettings
import os

class Settings(BaseSettings):
    APP_NAME: str = os.getenv("APP_NAME")
    OLLAMA_API_URL: str = os.getenv("OLLAMA_API_URL")
    OLLAMA_LLM_MODEL: str = os.getenv("LLM_MODEL")

    # --- PROMPTS ---

    # для перебудови питання користувача та для подальшого пошуку в ChromaDB
    PROMPT_FOR_QUERY_REWRITE: str = """
    
    """

    class Config:
        env_file = ".env"

settings = Settings()