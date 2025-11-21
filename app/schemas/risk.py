from pydantic import BaseModel
from typing import List, Dict, Any, Optional


class NodeProperties(BaseModel):
    # Усі властивості, які можуть бути у вузлів
    person_id: str | None = None
    full_name: str | None = None
    # ... додайте інші властивості з вашої моделі
    data_hash: str # Обов'язкове поле

class Node(BaseModel):
    type: str
    properties: Dict[str, Any] # Використовуємо Dict для гнучкості, але data_hash буде згенеровано

class Relationship(BaseModel):
    type: str
    from_hash: str # Хеш початкового вузла
    to_hash: str   # Хеш кінцевого вузла
    properties: Dict[str, Any]

class GraphModel(BaseModel):
    nodes: List[Node]
    relationships: List[Relationship]

class RiskAnalysisResponse(BaseModel):
    message: str
    risks_found: List[Dict[str, Any]] = []
    # Додаємо це поле, щоб передати граф на фронт
    graph_data: Optional[Dict[str, Any]] = None