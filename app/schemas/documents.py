from pydantic import BaseModel, Field

class DocumentGenerateRequest(BaseModel):
    chat_id: str = Field(..., description="UUID чату, з якого треба взяти контекст")
    doc_type: str = Field(..., description="Тип документа (наприклад: conflict_report, corruption_report)")

    class Config:
        # Приклад для документації Swagger
        json_schema_extra = {
            "example": {
                "chat_id": "550e8400-e29b-41d4-a716-446655440000",
                "doc_type": "conflict_report"
            }
        }