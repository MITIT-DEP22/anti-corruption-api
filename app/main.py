import logging
import sys
import httpx
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import chromadb

from app.api import chat, documents, training, risks, nazk
from app.core.config import settings
from app.core import dependencies


# --- 1. Налаштування Логування ---
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)


# --- 2. Допоміжні функції ---
async def check_ollama_connection():
    """Перевірка доступності LLM сервісу при старті."""
    logger.info("🔌 Checking Ollama Service Connection...")
    try:
        base_url = settings.OLLAMA_API_URL
        async with httpx.AsyncClient() as client:
            # 1. Перевірка статусу сервера
            await client.get(base_url, timeout=3)

            # 2. Перевірка наявності моделі
            models_resp = await client.get(f"{base_url}/api/tags", timeout=3)
            models = [m['name'] for m in models_resp.json().get("models", [])]

        logger.info("✅ Ollama service is ONLINE.")

        if any(settings.OLLAMA_LLM_MODEL in m for m in models):
            logger.info(f"✅ Model '{settings.OLLAMA_LLM_MODEL}' is ready.")
        else:
            logger.warning(f"⚠️ Model '{settings.OLLAMA_LLM_MODEL}' NOT FOUND. Available: {models}")
            logger.warning(f"Run: `ollama pull {settings.OLLAMA_LLM_MODEL}`")

    except httpx.RequestError as e:
        logger.error(f"❌ ERROR: Ollama is unreachable at {settings.OLLAMA_API_URL}. Details: {e}")


# --- 3. Життєвий цикл (Startup/Shutdown) ---
@asynccontextmanager
async def lifespan(app: FastAPI):
    # --- STARTUP ---
    logger.info("🚀 Starting A.R.T.E.M.I.D.A System...")
    logger.info(f"🔧 Configuration: Model={settings.OLLAMA_LLM_MODEL}")

    # --- ChromaDB Initialization ---
    logger.info("📦 Initializing ChromaDB client...")
    dependencies.db_client = chromadb.PersistentClient(path=settings.CHROMA_DB_PATH)
    logger.info("✅ ChromaDB client initialized.")


    await check_ollama_connection()

    yield

    # --- SHUTDOWN ---
    logger.info("🛑 System Shutting Down...")


# --- 4. Ініціалізація додатку ---
app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    lifespan=lifespan
)

# --- 5. Middleware (CORS) ---
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Для продакшену замініть на список доменів
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- 6. Роутери ---
# Підключаємо лише ті, що вже працюють або в процесі розробки
app.include_router(chat.router, prefix="/chat", tags=["Chat"])
app.include_router(documents.router, prefix="/documents", tags=["Documents"])
app.include_router(training.router, prefix="/training", tags=["Training Simulation"])
app.include_router(nazk.router, prefix="/nazk", tags=["NAZK Integration"])


# TODO
# app.include_router(analysis.router, ...) # Розкоментуй, коли буде готово
# app.include_router(risks.router, prefix="/risks", tags=["Risk Analysis"])


@app.get("/", tags=["Root"])
def read_root():
    return {
        "system": settings.APP_NAME,
        "status": "active",
        "docs": "/docs"
    }