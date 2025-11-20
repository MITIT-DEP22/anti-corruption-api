from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from fastapi.responses import FileResponse
from app.schemas.documents import DocumentGenerateRequest
from app.services.llm_service import LLMService
from app.api.chat import chat_histories
from app.core.config import settings
from docxtpl import DocxTemplate
import os
import uuid

template_path = settings.TEMPLATES_DIR

router = APIRouter()

def get_llm_service():
    return LLMService()

def remove_file(path: str):
    try:
        os.remove(path)
    except Exception:
        pass

@router.post("/generate")
def generate_document(
        request: DocumentGenerateRequest,
        background_tasks: BackgroundTasks,
        llm_service: LLMService = Depends(get_llm_service)
):
    print(f"\n[DOCS] Filling template: {request.doc_type}")

    history = chat_histories.get(request.chat_id)
    if not history:
        raise HTTPException(status_code=404, detail="Chat session not found")

    # 1. Визначаємо файл шаблону
    template_filename = settings.DOCUMENT_TEMPLATES.get(request.doc_type)
    if not template_filename:
        raise HTTPException(status_code=400, detail="Unknown document type")

    # Використовуємо os.path.join для правильних шляхів на будь-якій ОС
    template_path = settings.TEMPLATES_DIR

    if not os.path.exists(template_path):
        raise HTTPException(status_code=500, detail=f"Template file not found: {template_filename}")

    # 2. Екстракція даних
    context_data = llm_service.extract_document_data(history, request.doc_type)
    print(f"[DOCS] Data to fill: {context_data}")

    # 3. Заповнення шаблону
    try:
        # ВИПРАВЛЕНО: Використовуємо змінну template_path, яку створили вище
        doc = DocxTemplate(template_path)
        doc.render(context_data)
    except Exception as e:
        print(f"[ERROR] Template rendering failed: {e}")
        raise HTTPException(status_code=500, detail="Error generating document")

    # 4. Збереження
    # Переконайтесь, що папка temp існує, або зберігайте просто в корінь
    output_filename = f"{request.doc_type}_{uuid.uuid4().hex[:8]}.docx"
    output_path = f"temp_{output_filename}" # Можна просто f"{output_filename}" якщо папки temp немає

    doc.save(output_path)

    background_tasks.add_task(remove_file, output_path)

    return FileResponse(
        path=output_path,
        filename=output_filename,
        media_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    )