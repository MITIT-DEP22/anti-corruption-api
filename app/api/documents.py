import os
import uuid
import logging
from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from fastapi.responses import FileResponse
from docxtpl import DocxTemplate

from app.core.config import settings
from app.schemas.documents import DocumentGenerateRequest
from app.services.llm_service import LLMService
# Імпорт змінної з пам'яті (Тимчасове рішення для MVP, в продакшені - БД)
from app.api.chat import chat_histories

router = APIRouter()
logger = logging.getLogger(__name__)

# Створюємо папку для тимчасових файлів, якщо її немає
TEMP_DIR = "temp_downloads"
os.makedirs(TEMP_DIR, exist_ok=True)


@lru_cache()
def get_llm_service():
    return LLMService()


def cleanup_file(path: str):
    """Видаляє файл після відправки користувачу."""
    try:
        if os.path.exists(path):
            os.remove(path)
            logger.info(f"[FILE] Cleaned up temp file: {path}")
    except Exception as e:
        logger.error(f"[FILE] Error deleting file {path}: {e}")


@router.post("/generate")
async def generate_document(
        request: DocumentGenerateRequest,
        background_tasks: BackgroundTasks,
        llm_service: LLMService = Depends(get_llm_service)
):
    logger.info(f"[DOCS] Request to generate '{request.doc_type}' for chat {request.chat_id}")

    # 1. Валідація сесії
    history = chat_histories.get(request.chat_id)
    if not history:
        logger.warning(f"[DOCS] Chat ID {request.chat_id} not found.")
        raise HTTPException(status_code=404, detail="Chat session not found")

    # 2. Валідація типу документа та шляху
    template_filename = settings.DOCUMENT_TEMPLATES.get(request.doc_type)
    if not template_filename:
        raise HTTPException(status_code=400, detail=f"Unknown document type: {request.doc_type}")

    # Формуємо повний шлях до шаблону: templates_dir/filename.docx
    full_template_path = os.path.join(settings.TEMPLATES_DIR, template_filename)

    if not os.path.exists(full_template_path):
        logger.error(f"[DOCS] Template not found at: {full_template_path}")
        raise HTTPException(status_code=500, detail="Template file missing on server")

    # 3. Екстракція даних через LLM
    # Передаємо історію діалогу, щоб AI витягнув ПІБ, дати, факти
    context_data = llm_service.extract_document_data(history, request.doc_type)
    logger.info(f"[DOCS] Extracted data: {context_data}")

    # 4. Генерація DOCX
    try:
        doc = DocxTemplate(full_template_path)
        doc.render(context_data)

        # Формуємо шлях для збереження результату
        output_filename = f"{request.doc_type}_{uuid.uuid4().hex[:8]}.docx"
        output_path = os.path.join(TEMP_DIR, output_filename)

        doc.save(output_path)
        logger.info(f"[DOCS] Document saved to: {output_path}")

    except Exception as e:
        logger.error(f"[DOCS] Render error: {e}")
        raise HTTPException(status_code=500, detail="Failed to generate document content")

    # 5. Відправка файлу та очистка
    # background_tasks видалить файл після того, як відповідь піде користувачу
    background_tasks.add_task(cleanup_file, output_path)

    return FileResponse(
        path=output_path,
        filename=output_filename,
        media_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    )