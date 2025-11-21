# main.py
import requests
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api import chat, analysis, reports, training, risks, documents, nazk
from app.core.config import settings


# --- Функція для перевірки з'єднання з Ollama ---
def check_ollama_connection():
    print("\n--- Checking Ollama Service Connection ---")
    try:
        # Формуємо базовий URL з налаштувань
        base_url = settings.OLLAMA_API_URL.split("/api")[0]

        # Робимо запит до Ollama, щоб перевірити, чи він живий
        response = requests.get(base_url, timeout=3)
        response.raise_for_status()

        # Перевіримо, чи є завантажені моделі
        models_response = requests.get(f"{base_url}/api/tags")
        models = models_response.json().get("models", [])

        print("✅ Ollama service is available.")
        if any(m['name'].startswith(settings.OLLAMA_LLM_MODEL) for m in models):
            print(f"Model '{settings.OLLAMA_LLM_MODEL}' is available.")
        else:
            print(
                f"⚠️ WARNING: Model '{settings.OLLAMA_LLM_MODEL}' not found in Ollama. Available models: {[m['name'] for m in models]}")
            print(f"   Please run 'ollama pull {settings.OLLAMA_LLM_MODEL}'")

    except requests.exceptions.RequestException as e:
        print("❌ ERROR: Could not connect to Ollama service.")
        print(f"   Please ensure Ollama is running at '{settings.OLLAMA_API_URL}'")
        print(f"   Error details: {e}")
    print("----------------------------------------\n")


# --- Основна частина додатку ---

app = FastAPI(title="Асистент 'ARTEMIDA'")

# origins = [
#     "http://localhost",
#     "http://localhost:3000",
# ]

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    # allow_origins=origins, # <-- Для реального продукту краще вказати конкретні
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- Логування при старті ---
@app.on_event("startup")
def startup_event():
    print("=" * 50)
    print("🚀 Starting ARTEMIDA AI Assistant API...")
    print(f"   - LLM Model in use: {settings.OLLAMA_LLM_MODEL}")
    print(f"   - Ollama API URL:   {settings.OLLAMA_API_URL}")
    print("=" * 50)
    check_ollama_connection()


# Підключення роутерів
app.include_router(chat.router, prefix="/chat", tags=["Chat"])
app.include_router(training.router, prefix="/training", tags=["Training Simulation"])

app.include_router(risks.router, prefix="/risks", tags=["Risk Analysis"])
app.include_router(documents.router, prefix="/documents", tags=["Documents"])

app.include_router(nazk.router, prefix="/nazk")
# ... інші роутери

@app.get("/", tags=["Root"])
def read_root():
    return {"message": "API 'ВАРТОВИЙ' працює!"}