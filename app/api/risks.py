from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from app.services.llm_service import LLMService
from app.services.parser_service import ParserService
from app.services.crypto_service import CryptoService
from app.services.graph_db_service import GraphDBService
from app.schemas.risk import RiskAnalysisResponse
from app.core.config import settings
import uuid
import re

router = APIRouter()


def get_llm_service(): return LLMService()


def get_parser_service(llm: LLMService = Depends(get_llm_service)): return ParserService(llm)


def get_crypto_service(): return CryptoService()


def get_graph_db_service(): return GraphDBService()


def normalize(text: str) -> str:
    if not text: return ""
    return re.sub(r'[^a-zA-Zа-яА-ЯіІїЇєЄґҐ0-9]', '', str(text)).lower()


def is_valid(val: str) -> bool:
    if not val or len(str(val)) < 2: return False
    bad = ["конфіденційн", "незастосов", "невідомо", "none", "null"]
    return not any(b in str(val).lower() for b in bad)


def calculate_score(new_hashes: dict, cand_props: dict, new_family: set, cand_family: list) -> int:
    """
    new_hashes: {region_hash, nazk_id_hash...}
    new_family: set of hashes (родичі з нового файлу)
    cand_family: list of hashes (родичі з бази)
    """
    score = 0

    # 1. ID (100 балів)
    if new_hashes.get("nazk_id") and new_hashes["nazk_id"] == cand_props.get("nazk_id_hash"): return 100
    if new_hashes.get("taxNumber") and new_hashes["taxNumber"] == cand_props.get("tax_hash"): return 100

    # 2. REGION (40 балів)
    if new_hashes.get("region") and new_hashes["region"] == cand_props.get("region_hash"):
        score += settings.WEIGHT_REGION_MATCH

    # 3. FAMILY (50 балів)
    # Перевіряємо перетин хешів родичів
    if cand_family:
        cand_fam_set = set(cand_family)
        intersection = new_family.intersection(cand_fam_set)
        if len(intersection) > 0:
            # Знайдено хоча б одного спільного родича (напр. дружину)
            score += settings.WEIGHT_FAMILY_MATCH

    # 4. BIRTHDAY (20 балів)
    if new_hashes.get("birthday") and new_hashes["birthday"] == cand_props.get("birthday_hash"):
        score += settings.WEIGHT_BIRTHDAY_MATCH

    return score


@router.post("/analysis", response_model=RiskAnalysisResponse)
async def analyze_declaration(
        file: UploadFile = File(...),
        parser: ParserService = Depends(get_parser_service),
        crypto: CryptoService = Depends(get_crypto_service),
        db: GraphDBService = Depends(get_graph_db_service)
):
    try:
        parsed = await parser.parse_document(file)
        nodes = parsed.get("nodes", [])

        # --- ПІДГОТОВКА СІМ'Ї (Для скорингу) ---
        current_file_family_hashes = set()
        for n in nodes:
            if n["type"] == "Person" and n["properties"].get("role") == "Family Member":
                fam_name = normalize(n["properties"].get("full_name", ""))
                if fam_name:
                    current_file_family_hashes.add(crypto.hash_data(fam_name))

        id_map = {}  # Мапа: ID з JSON -> UUID в Базі
        declarant_uuid = None

        for node in nodes:
            props = node["properties"]
            ntype = node["type"]
            node_uuid = None

            # -----------------------------------------------------------------
            # 1. ДЕКЛАРАНТ (Складна логіка з пошуком та балами)
            # -----------------------------------------------------------------
            if ntype == "Person" and props.get("role") == "Declarant":
                # 1. Search Key
                full_name = normalize(props.get("full_name", ""))
                search_key = crypto.hash_data(full_name)

                # 2. Attr Hashes
                attr_hashes = {}
                if is_valid(props.get("region")):
                    attr_hashes["region"] = crypto.hash_data(normalize(props["region"]))
                if is_valid(props.get("nazk_id")):
                    attr_hashes["nazk_id"] = crypto.hash_data(str(props["nazk_id"]))
                if is_valid(props.get("taxNumber")) and len(props["taxNumber"]) > 8:
                    attr_hashes["taxNumber"] = crypto.hash_data(props["taxNumber"])
                if is_valid(props.get("birthday")):
                    attr_hashes["birthday"] = crypto.hash_data(normalize(props["birthday"]))

                # 3. Пошук та Скоринг
                candidates = db.find_candidates_by_key(search_key)
                best_uuid = None
                max_score = 0

                if candidates:
                    print(f"[MATCH] Analyzing {len(candidates)} candidates for {props.get('full_name')}")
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

                if best_uuid:
                    print(f"[DECISION] MERGE (Score: {max_score})")
                    node_uuid = best_uuid
                else:
                    node_uuid = str(uuid.uuid4())
                    print(f"[DECISION] CREATE NEW {node_uuid}")

                declarant_uuid = node_uuid

                # 4. Підготовка даних для збереження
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

                # Мапінг для Декларанта
                id_map["1"] = node_uuid
                if props.get("taxNumber"): id_map[props.get("taxNumber")] = node_uuid

            # -----------------------------------------------------------------
            # 2. КОМПАНІЇ (Ключ - ЄДРПОУ)
            # -----------------------------------------------------------------
            elif ntype == "Company":
                edrpou = props.get("edrpou")
                if is_valid(edrpou):
                    enc = {"edrpou": edrpou}
                    if props.get("name"): enc["name"] = crypto.encrypt(props["name"])

                    db.upsert_company(edrpou, enc)
                    id_map[edrpou] = edrpou

            # -----------------------------------------------------------------
            # 3. ВСЕ ІНШЕ: Активи, Борги, Треті особи, Сім'я
            #    Використовуємо стабільні ID від Парсера для уникнення дублікатів
            # -----------------------------------------------------------------
            else:
                # Шукаємо ID, який передав Парсер
                # asset_id -> для майна
                # liability_id -> для боргів
                # taxNumber -> для третіх осіб (там лежить хеш імені)
                parser_id = props.get("asset_id") or props.get("liability_id") or props.get("taxNumber")

                # Якщо парсер дав ID - використовуємо його. Якщо ні - генеруємо новий.
                if parser_id:
                    node_uuid = parser_id
                else:
                    node_uuid = str(uuid.uuid4())

                # Шифруємо властивості
                enc = {"uuid": node_uuid}
                for k, v in props.items():
                    if is_valid(str(v)): enc[k] = crypto.encrypt(str(v))

                # Зберігаємо у відповідну таблицю (Label)
                if ntype == "Asset":
                    db.upsert_asset(node_uuid, enc)
                elif ntype == "Liability":
                    # Метод, який ми додали в GraphDBService
                    db.upsert_liability(node_uuid, enc)
                else:
                    # Це Person (Третя особа або Сім'я)
                    db.upsert_person(node_uuid, enc)

                # Зберігаємо мапінг для зв'язків
                if parser_id:
                    id_map[parser_id] = node_uuid

        # --- ОБРОБКА ЗВ'ЯЗКІВ ---
        for r in parsed.get("relationships", []):
            f_key = r["from_key"]
            t_key = r["to_key"]

            # Отримуємо UUID з мапи або використовуємо ключ як є (якщо це вже UUID)
            f_uuid = id_map.get(f_key) or f_key
            t_uuid = id_map.get(t_key) or t_key

            # Декларант ("1") завжди мапиться на declarant_uuid
            if f_key == "1" and declarant_uuid: f_uuid = declarant_uuid
            if t_key == "1" and declarant_uuid: t_uuid = declarant_uuid

            if f_uuid and t_uuid:
                db.create_relationship_by_uuid(r["type"], f_uuid, t_uuid, r.get("properties", {}))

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
        return RiskAnalysisResponse(message=msg, risks_found=risks_found)

    except Exception as e:
        print(f"[ERROR] {e}")
        import traceback
        traceback.print_exc()  # Допоможе бачити повний стек помилки в консолі
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        db.close()