from typing import Optional

from fastapi import APIRouter, Depends, Query, Body, HTTPException
from app.services.nazk_service import NazkService
from app.services.parser_service import ParserService
from app.services.crypto_service import CryptoService
from app.services.graph_db_service import GraphDBService
from app.services.llm_service import LLMService

# Імпортуємо логіку та getter-функції
from app.api.risks import run_risk_analysis, get_crypto_service, get_graph_db_service

router = APIRouter()


def get_nazk() -> NazkService:
    return NazkService()


# --- ВИПРАВЛЕНА ФУНКЦІЯ ---
def get_parser(
    db: GraphDBService = Depends(get_graph_db_service),
    crypto: CryptoService = Depends(get_crypto_service) # <--- ДОДАЛИ
) -> ParserService:
    llm = LLMService()
    return ParserService(db_service=db, crypto_service=crypto, llm_service=llm)


# ---------------------------

def get_readable_type(item: dict) -> str:
    # type 2 = Повідомлення про зміни
    if item.get("type") == 2:
        return "Повідомлення про суттєві зміни"

    # type 1 = Декларація, дивимось на declaration_type
    mapping = {
        1: "Щорічна",
        2: "Перед звільненням",
        3: "Після звільнення",
        4: "Кандидата на посаду"
    }
    return mapping.get(item.get("declaration_type"), "Декларація")


@router.get("/search")
async def search(
    query: str = Query(..., min_length=3),
    # Додаємо параметри сюди:
    declaration_type: Optional[int] = Query(None),
    declaration_year: Optional[int] = Query(None),
    nazk: NazkService = Depends(get_nazk)
):
    # Передаємо їх у сервіс
    results = await nazk.search(
        query=query,
        declaration_type=declaration_type,
        declaration_year=declaration_year
    )

    if "data" in results:
        for item in results["data"]:
            item["declaration_description"] = get_readable_type(item)

    return {"data": results}


@router.post("/load")
async def load_and_analyze(
        payload: dict = Body(...),
        nazk: NazkService = Depends(get_nazk),
        parser: ParserService = Depends(get_parser),
        # !!! ДОДАЄМО ЗАЛЕЖНОСТІ ТУТ !!!
        crypto: CryptoService = Depends(get_crypto_service),
        db: GraphDBService = Depends(get_graph_db_service)
):
    doc_id = payload.get("declaration_id")
    if not doc_id:
        raise HTTPException(400, "declaration_id обов'язковий")

    raw_json = await nazk.get_by_id(doc_id)

    try:
        # Викликаємо функцію логіки, передаючи всі залежності явно
        result = await run_risk_analysis(
            parser=parser,
            crypto=crypto,
            db=db,
            raw_json=raw_json,
            file=None  # Файлу немає, передаємо None
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        # Важливо: run_risk_analysis використовує db для аналізу,
        # але parser має свій екземпляр db (через Depends).
        # FastAPI сам закриє з'єднання, якщо воно створене через Depends з yield.
        # Якщо у вас в get_graph_db_service просто return GraphDBService(),
        # то db.close() тут потрібен.
        db.close()