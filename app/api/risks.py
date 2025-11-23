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


# --- Dependency Getters ---\

def get_graph_db_service(): return GraphDBService()

def get_llm_service(): return LLMService()

def get_crypto_service(): return CryptoService()

def get_parser_service(
    db: GraphDBService = Depends(get_graph_db_service),
    crypto: CryptoService = Depends(get_crypto_service), # <--- ДОДАЛИ
    llm: LLMService = Depends(get_llm_service)
):
    # Передаємо crypto_service в парсер
    return ParserService(db_service=db, crypto_service=crypto, llm_service=llm)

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


async def run_risk_analysis(
        parser: ParserService,
        crypto: CryptoService,
        db: GraphDBService,
        raw_json: Optional[dict] = None,
        file: Optional[UploadFile] = None
) -> RiskAnalysisResponse:
    try:
        # 1. ПАРСИНГ (Тут працює IdentityResolver і визначає UUID)
        if raw_json is not None:
            parsed = parser.parse_declaration_json(raw_json)
        elif file is not None:
            parsed = await parser.parse_document(file)
        else:
            raise ValueError("No input data provided")

        nodes = parsed.get("nodes", [])

        # Підготовка хешів сім'ї для майбутнього скорингу (якщо прийде нова декларація)
        current_file_family_hashes = set()
        for n in nodes:
            if n["type"] == "Person" and n["properties"].get("role") == "Family Member":
                fam_name = normalize(n["properties"].get("full_name", ""))
                if fam_name:
                    current_file_family_hashes.add(crypto.hash_data(fam_name))

        id_map = {}  # Mapping: Тимчасовий_ID -> Реальний_UUID
        declarant_uuid = None

        # --- ЕТАП 1: ЗБЕРЕЖЕННЯ НОД ---
        for node in nodes:
            props = node["properties"]
            ntype = node["type"]

            # 1. Беремо UUID, який вже надав IdentityResolver
            node_uuid = props.get("uuid")
            if not node_uuid:
                # Для компаній без коду або активів генеруємо новий, якщо парсер не дав
                node_uuid = str(uuid.uuid4())

            # 2. Запам'ятовуємо декларанта
            if ntype == "Person" and props.get("role") == "Declarant":
                declarant_uuid = node_uuid
                # Мапимо стандартний ID "1" на реальний UUID
                id_map["1"] = node_uuid

            # 3. Заповнюємо id_map іншими ідентифікаторами (taxNumber, edrpou, asset_id)
            # Це критично для відновлення зв'язків
            keys_to_map = ["taxNumber", "edrpou", "asset_id", "liability_id", "id"]
            for k in keys_to_map:
                val = props.get(k)
                if val:
                    id_map[str(val)] = node_uuid

            # 4. Підготовка властивостей для БД
            db_props = {"uuid": node_uuid}

            # Специфіка для Декларанта
            if ntype == "Person" and props.get("role") == "Declarant":
                # ВАЖЛИВО: Зберігаємо search_key ЯК Є (текстом), не хешуємо!
                # Щоб IdentityResolver міг знайти цю людину наступного разу.
                db_props["search_key"] = props.get("search_key")

                # Зберігаємо хеші сім'ї для скорингу
                db_props["family_hashes"] = list(current_file_family_hashes)

                # Хешуємо чутливі дані для пошуку (скорингу)
                if is_valid(props.get("region")):
                    db_props["region_hash"] = crypto.hash_data(normalize(props["region"]))
                if is_valid(props.get("birthday")):
                    db_props["birthday_hash"] = crypto.hash_data(normalize(props["birthday"]))
                if is_valid(props.get("taxNumber")) and len(props["taxNumber"]) > 8:
                    db_props["tax_hash"] = crypto.hash_data(props["taxNumber"])

            # Шифруємо всі інші текстові поля (GDPR)
            ignored_fields = ["uuid", "search_key", "family_hashes", "region_hash", "birthday_hash", "tax_hash",
                              "edrpou", "asset_id"]
            for k, v in props.items():
                if k not in db_props and k not in ignored_fields and is_valid(str(v)):
                    db_props[k] = crypto.encrypt(str(v))
                elif k not in db_props:
                    # Нешифровані поля (наприклад edrpou, якщо треба шукати)
                    db_props[k] = v

            # 5. Upsert в Neo4j
            if ntype == "Company":
                # Для компаній використовуємо ЄДРПОУ як ключ злиття, якщо є
                key = props.get("edrpou", node_uuid)
                db.upsert_company(key, db_props)
            elif ntype == "Asset":
                db.upsert_asset(node_uuid, db_props)
            elif ntype == "Liability":
                db.upsert_liability(node_uuid, db_props)
            else:
                db.upsert_person(node_uuid, db_props)

            # Оновлюємо об'єкт для відповіді фронтенду
            node["properties"]["uuid"] = node_uuid
            node["identity"] = node_uuid

        # --- ЕТАП 2: ЗБЕРЕЖЕННЯ ЗВ'ЯЗКІВ ---
        valid_relationships = []
        for r in parsed.get("relationships", []):
            f_key = str(r["from_key"])
            t_key = str(r["to_key"])

            # Спроба знайти UUID у мапі
            f_uuid = id_map.get(f_key)
            t_uuid = id_map.get(t_key)

            # ФОЛБЕК: Якщо це "1", але в мапі чомусь немає (хоча має бути), беремо declarant_uuid
            if f_key == "1" and declarant_uuid: f_uuid = declarant_uuid
            if t_key == "1" and declarant_uuid: t_uuid = declarant_uuid

            if f_uuid and t_uuid:
                # Створюємо зв'язок у БД
                db.create_relationship_by_uuid(r["type"], f_uuid, t_uuid, r.get("properties", {}))

                # Оновлюємо JSON для фронтенду реальними UUID
                r["from_key"] = f_uuid
                r["to_key"] = t_uuid
                valid_relationships.append(r)
            else:
                print(f"[WARNING] Skipped relationship {r['type']}: {f_key}->{t_key} (UUID not found)")

        parsed["relationships"] = valid_relationships

        # --- ЕТАП 3: АНАЛІЗ РИЗИКІВ ---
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
            graph_data=parsed
        )

    except Exception as e:
        print(f"[ERROR Logic] {e}")
        import traceback
        traceback.print_exc()
        raise e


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


# --- app/api/risks.py ---

@router.get("/graph/full")
async def get_full_graph_endpoint(
        limit: int = 1000,
        db: GraphDBService = Depends(get_graph_db_service),
        crypto: CryptoService = Depends(get_crypto_service)  # <--- 1. Отримуємо крипто-сервіс
):
    try:
        # Отримуємо "сирі" (зашифровані) дані з бази
        graph_data = db.get_whole_graph(limit=limit)

        # --- РОЗШИФРОВКА НОД ---
        for node in graph_data["nodes"]:
            props = node.get("properties", {})
            decrypted_props = {}

            for k, v in props.items():
                # Пропускаємо системні поля (вони не шифровані)
                if k in ["uuid", "search_key", "edrpou", "asset_id", "liability_id", "taxNumber"] or str(k).endswith(
                        "_hash"):
                    decrypted_props[k] = v
                else:
                    # Спробуємо розшифрувати. Якщо це не шифр (старі дані) — лишаємо як є.
                    try:
                        decrypted_props[k] = crypto.decrypt(str(v))
                    except Exception:
                        decrypted_props[k] = v

            node["properties"] = decrypted_props
            # Для зручності фронтенду дублюємо role та name на верхній рівень, якщо вони є
            if "role" in decrypted_props:
                node["role"] = decrypted_props["role"]
            if "name" in decrypted_props:
                node["label"] = decrypted_props["name"]

        # --- РОЗШИФРОВКА ЗВ'ЯЗКІВ ---
        # Зв'язки зазвичай не шифруються, але краще перевірити (наприклад "position" у "WORKS_AT")
        for rel in graph_data["relationships"]:
            props = rel.get("properties", {})
            decrypted_rel_props = {}
            for k, v in props.items():
                try:
                    decrypted_rel_props[k] = crypto.decrypt(str(v))
                except Exception:
                    decrypted_rel_props[k] = v
            rel["properties"] = decrypted_rel_props

            # Для відображення на фронтенді, якщо є 'relation', прокидуємо її у 'relation' поля
            if "relation" in decrypted_rel_props:
                rel["relation"] = decrypted_rel_props["relation"]

        return {
            "message": f"Завантажено {len(graph_data['nodes'])} об'єктів з бази",
            "graph_data": graph_data,
            "risks_found": []
        }
    except Exception as e:
        print(f"[ERROR Graph Fetch] {e}")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        db.close()