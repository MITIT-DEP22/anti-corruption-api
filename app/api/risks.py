from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from fastapi.params import Body
from typing import Optional

from app.services.llm_service import LLMService
from app.services.parser_service import ParserService
from app.services.crypto_service import CryptoService
from app.services.graph_db_service import GraphDBService
from app.schemas.risk import RiskAnalysisResponse
from app.core.config import settings
import uuid
import re

router = APIRouter()


# --- Dependency Getters ---
def get_llm_service(): return LLMService()


def get_parser_service(llm: LLMService = Depends(get_llm_service)): return ParserService(llm)


def get_crypto_service(): return CryptoService()


def get_graph_db_service(): return GraphDBService()


# --- Helper Functions ---
def normalize(text: str) -> str:
    if not text: return ""
    return re.sub(r'[^a-zA-Zа-яА-ЯіІїЇєЄґҐ0-9]', '', str(text)).lower()


def is_valid(val: str) -> bool:
    if not val or len(str(val)) < 2: return False
    bad = ["конфіденційн", "незастосов", "невідомо", "none", "null"]
    return not any(b in str(val).lower() for b in bad)


def calculate_score(new_hashes: dict, cand_props: dict, new_family: set, cand_family: list) -> int:
    score = 0
    # 1. ID (100 балів)
    if new_hashes.get("nazk_id") and new_hashes["nazk_id"] == cand_props.get("nazk_id_hash"): return 100
    if new_hashes.get("taxNumber") and new_hashes["taxNumber"] == cand_props.get("tax_hash"): return 100
    # 2. REGION (40 балів)
    if new_hashes.get("region") and new_hashes["region"] == cand_props.get("region_hash"):
        score += settings.WEIGHT_REGION_MATCH
    # 3. FAMILY (50 балів)
    if cand_family:
        cand_fam_set = set(cand_family)
        intersection = new_family.intersection(cand_fam_set)
        if len(intersection) > 0:
            score += settings.WEIGHT_FAMILY_MATCH
    # 4. BIRTHDAY (20 балів)
    if new_hashes.get("birthday") and new_hashes["birthday"] == cand_props.get("birthday_hash"):
        score += settings.WEIGHT_BIRTHDAY_MATCH
    return score


# --- CORE LOGIC ---
async def run_risk_analysis(
        parser: ParserService,
        crypto: CryptoService,
        db: GraphDBService,
        raw_json: Optional[dict] = None,
        file: Optional[UploadFile] = None
) -> RiskAnalysisResponse:
    try:
        if raw_json is not None:
            parsed = parser.parse_declaration_json(raw_json)
        elif file is not None:
            parsed = await parser.parse_document(file)
        else:
            raise ValueError("No input data provided")

        nodes = parsed.get("nodes", [])

        # --- ПІДГОТОВКА СІМ'Ї (Для скорингу) ---
        current_file_family_hashes = set()
        for n in nodes:
            if n["type"] == "Person" and n["properties"].get("role") == "Family Member":
                fam_name = normalize(n["properties"].get("full_name", ""))
                if fam_name:
                    current_file_family_hashes.add(crypto.hash_data(fam_name))

        id_map = {}  # Mapping: Parser_ID -> Database_UUID
        declarant_uuid = None

        # --- ОБРОБКА НОД ---
        for node in nodes:
            props = node["properties"]
            ntype = node["type"]

            # Визначаємо тимчасовий ID з парсера
            parser_id = props.get("taxNumber") or props.get("edrpou") or props.get("asset_id") or props.get(
                "liability_id")
            if ntype == "Person" and props.get("role") == "Declarant":
                parser_id = props.get("taxNumber") if props.get("taxNumber") else "1"

            node_uuid = None

            # 1. ДЕКЛАРАНТ
            if ntype == "Person" and props.get("role") == "Declarant":
                full_name = normalize(props.get("full_name", ""))
                search_key = crypto.hash_data(full_name)

                attr_hashes = {}
                if is_valid(props.get("region")):
                    attr_hashes["region"] = crypto.hash_data(normalize(props["region"]))
                if is_valid(props.get("nazk_id")):
                    attr_hashes["nazk_id"] = crypto.hash_data(str(props["nazk_id"]))
                if is_valid(props.get("taxNumber")) and len(props["taxNumber"]) > 8:
                    attr_hashes["taxNumber"] = crypto.hash_data(props["taxNumber"])
                if is_valid(props.get("birthday")):
                    attr_hashes["birthday"] = crypto.hash_data(normalize(props["birthday"]))

                candidates = db.find_candidates_by_key(search_key)
                best_uuid = None
                max_score = 0

                if candidates:
                    for cand in candidates:
                        db_fam = cand.get("family_hashes", [])
                        score = calculate_score(attr_hashes, cand, current_file_family_hashes, db_fam)
                        if score > max_score:
                            max_score = score

                    if max_score >= settings.ENTITY_MATCH_THRESHOLD:
                        for cand in candidates:
                            db_fam = cand.get("family_hashes", [])
                            if calculate_score(attr_hashes, cand, current_file_family_hashes, db_fam) == max_score:
                                best_uuid = cand.get("uuid")
                                break

                node_uuid = best_uuid if best_uuid else str(uuid.uuid4())
                declarant_uuid = node_uuid

                db_props = {
                    "uuid": node_uuid,
                    "search_key": search_key,
                    "family_hashes": list(current_file_family_hashes)
                }
                if "region" in attr_hashes: db_props["region_hash"] = attr_hashes["region"]
                if "nazk_id" in attr_hashes: db_props["nazk_id_hash"] = attr_hashes["nazk_id"]
                if "taxNumber" in attr_hashes: db_props["tax_hash"] = attr_hashes["taxNumber"]
                if "birthday" in attr_hashes: db_props["birthday_hash"] = attr_hashes["birthday"]

                for k, v in props.items():
                    if k not in db_props and is_valid(str(v)):
                        db_props[k] = crypto.encrypt(str(v))

                db.upsert_person(node_uuid, db_props)

                # Мапінг для декларанта (часто "1" у парсері)
                id_map["1"] = node_uuid
                if parser_id: id_map[parser_id] = node_uuid

            # 2. ВСІ ІНШІ НОДИ
            else:
                # Якщо ID вже є в мапі (дублікат) - беремо його, інакше генеруємо новий
                if parser_id and parser_id in id_map:
                    node_uuid = id_map[parser_id]
                else:
                    # Для компаній з ЄДРПОУ можна використовувати його як стабільний ID, для решти - UUID
                    if ntype == "Company" and is_valid(parser_id):
                        node_uuid = parser_id  # EDRPOU як UUID (або можна генерувати UUID5)
                    else:
                        node_uuid = str(uuid.uuid4())

                enc = {"uuid": node_uuid}
                # Зберігаємо бізнес-ключі
                if ntype == "Company" and is_valid(parser_id):
                    enc["edrpou"] = parser_id
                elif ntype == "Asset" and is_valid(parser_id):
                    enc["asset_id"] = parser_id

                for k, v in props.items():
                    if is_valid(str(v)): enc[k] = crypto.encrypt(str(v))

                if ntype == "Company":
                    # Використовуємо EDRPOU як ключ для upsert, якщо він є
                    key = enc.get("edrpou", node_uuid)
                    db.upsert_company(key, enc)
                elif ntype == "Asset":
                    db.upsert_asset(node_uuid, enc)
                elif ntype == "Liability":
                    db.upsert_liability(node_uuid, enc)
                else:
                    db.upsert_person(node_uuid, enc)

                if parser_id:
                    id_map[parser_id] = node_uuid

            # !!! ОНОВЛЮЄМО ОБ'ЄКТ PARSED !!!
            # Записуємо реальний UUID, щоб фронтенд отримав ті самі ID, що і в базі
            node["properties"]["uuid"] = node_uuid
            node["identity"] = node_uuid

        # --- ОБРОБКА ЗВ'ЯЗКІВ ---
        valid_relationships = []
        for r in parsed.get("relationships", []):
            f_key = r["from_key"]
            t_key = r["to_key"]

            f_uuid = id_map.get(f_key)
            t_uuid = id_map.get(t_key)

            # Спец. обробка для декларанта
            if f_key == "1" and declarant_uuid: f_uuid = declarant_uuid
            if t_key == "1" and declarant_uuid: t_uuid = declarant_uuid

            if f_uuid and t_uuid:
                db.create_relationship_by_uuid(r["type"], f_uuid, t_uuid, r.get("properties", {}))

                # Оновлюємо зв'язок новими UUID
                r["from_key"] = f_uuid
                r["to_key"] = t_uuid
                valid_relationships.append(r)

        parsed["relationships"] = valid_relationships

        # --- АНАЛІЗ РИЗИКІВ ---
        risks_found = []
        if declarant_uuid:
            encrypted_risks = db.analyze_risks(declarant_uuid)
            for r in encrypted_risks:
                dec = {}
                for k, v in r["details"].items():
                    try:
                        dec[k] = crypto.decrypt(v)
                    except:
                        dec[k] = v
                risks_found.append({"type": r["type"], "details": dec})

        msg = "Аналіз завершено. " + ("Знайдено ризики." if risks_found else "Ризиків не виявлено.")

        return RiskAnalysisResponse(
            message=msg,
            risks_found=risks_found,
            graph_data=parsed  # Тепер тут UUID замість тимчасових ID
        )

    except Exception as e:
        print(f"[ERROR Logic] {e}")
        import traceback
        traceback.print_exc()
        raise e
    finally:
        pass


# --- ENDPOINT ---
@router.post("/analysis", response_model=RiskAnalysisResponse)
async def analyze_declaration_endpoint(
        file: UploadFile = File(...),
        raw_json: dict = Body(None),
        parser: ParserService = Depends(get_parser_service),
        crypto: CryptoService = Depends(get_crypto_service),
        db: GraphDBService = Depends(get_graph_db_service)
):
    try:
        return await run_risk_analysis(
            parser=parser,
            crypto=crypto,
            db=db,
            raw_json=raw_json,
            file=file
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        db.close()


@router.get("/graph/full")
async def get_full_graph_endpoint(
        limit: int = 1000,
        db: GraphDBService = Depends(get_graph_db_service)
):
    try:
        graph_data = db.get_whole_graph(limit=limit)
        return {
            "message": f"Завантажено {len(graph_data['nodes'])} об'єктів з бази",
            "graph_data": graph_data,
            "risks_found": []
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        db.close()