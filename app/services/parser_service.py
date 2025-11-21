import json
import io
import uuid
from typing import Any
from fastapi import UploadFile
from app.services.llm_service import LLMService

# Імпорт бібліотек для документів з обробкою помилок
try:
    from pypdf import PdfReader
    from docx import Document
except ImportError:
    print("[WARNING] Libraries 'pypdf' or 'python-docx' not installed. PDF/DOCX parsing will fail.")


class ParserService:
    def __init__(self, llm_service: LLMService):
        self.llm_service = llm_service

    def _generate_stable_id(self, *args) -> str:
        """Генерує стабільний UUID на основі вхідних даних (назва, адреса тощо)."""
        text_seed = "".join(str(arg).strip().lower() for arg in args)
        return str(uuid.uuid5(uuid.NAMESPACE_DNS, text_seed))

    async def parse_document(self, file: UploadFile = None, raw_json: dict = None) -> dict:
        if raw_json is not None:
            # Прямо з НАЗК — вже маємо JSON
            print("[PARSER] Parsing raw JSON from NAZK registry")
            return self._parse_declaration_json(raw_json)

        print(f"[PARSER] Processing file: {file.filename}")
        content = await file.read()
        filename = file.filename.lower()

        if filename.endswith(".json"):
            try:
                json_data = json.loads(content)
                return self._parse_declaration_json(json_data)
            except json.JSONDecodeError:
                print("[PARSER] JSON Decode Error")
                return {"nodes": [], "relationships": []}
        elif filename.endswith(".pdf"):
            text = self._extract_text_from_pdf(content)
            return self._structure_text_with_llm(text)
        elif filename.endswith(".docx"):
            text = self._extract_text_from_docx(content)
            return self._structure_text_with_llm(text)
        elif filename.endswith(".txt"):
            text = content.decode("utf-8", errors="ignore")
            return self._structure_text_with_llm(text)
        else:
            raise ValueError(f"Unsupported file format: {filename}")

    # --- UTILS ---
    def _extract_text_from_pdf(self, content: bytes) -> str:
        try:
            reader = PdfReader(io.BytesIO(content))
            text = ""
            for page in reader.pages:
                text += page.extract_text() + "\n"
            return text
        except Exception:
            return ""

    def _extract_text_from_docx(self, content: bytes) -> str:
        try:
            doc = Document(io.BytesIO(content))
            return "\n".join([para.text for para in doc.paragraphs])
        except Exception:
            return ""

    def _get_safe_str(self, data: Any) -> str:
        if data is None: return ""
        s = str(data).strip()
        if s.lower() in ["[не застосовується]", "[конфіденційна інформація]", "null", "none"]:
            return ""
        return s

    def _structure_text_with_llm(self, text: str) -> dict:
        # (Ваш код для LLM залишається без змін - скорочено для зручності)
        return {"nodes": [], "relationships": []}

    # --- MAIN PARSING LOGIC ---

    def _parse_declaration_json(self, raw_data: dict) -> dict:
        """
        Головний метод-оркестратор.
        """
        nodes = []
        relationships = []

        # Контекстні змінні для зв'язування сутностей в межах одного файлу
        person_map = {}
        third_party_cache = {}

        # Отримуємо корінь даних
        data = raw_data.get("data", raw_data)
        # print(f"[PARSER] Steps found: {list(data.keys())}")

        # Викликаємо методи для кожного кроку
        self._parse_step_1_declarant(data, raw_data, nodes, relationships, person_map)
        self._parse_step_2_family(data, nodes, relationships, person_map)
        self._parse_step_3_real_estate(data, nodes, relationships, person_map, third_party_cache)
        self._parse_step_4_unfinished(data, nodes, relationships, person_map, third_party_cache)
        self._parse_step_6_vehicles(data, nodes, relationships, person_map, third_party_cache)
        self._parse_step_8_corp_rights(data, nodes, relationships, person_map)
        self._parse_step_9_beneficiary(data, nodes, relationships, person_map)
        self._parse_step_11_incomes(data, nodes, relationships, person_map, third_party_cache)
        self._parse_step_13_liabilities(data, nodes, relationships, person_map)
        self._parse_step_16_memberships(data, nodes, relationships, person_map)

        return {"nodes": nodes, "relationships": relationships}

    # =========================================================================
    # ДОПОМІЖНІ МЕТОДИ
    # =========================================================================

    def _resolve_owner_key(self, right_data: dict, nodes: list, person_map: dict, third_party_cache: dict) -> str:
        """
        Визначає власника права (Декларант/Сім'я, Третя особа або Компанія).
        Додає нові ноди (Person/Company), якщо це третя особа.
        """
        # 1. Перевірка на Декларанта/Сім'ю
        owner_id = str(right_data.get("rightBelongs", ""))
        if owner_id in person_map:
            return person_map[owner_id]

        # 2. Перевірка на Третю особу
        ua_lastname = right_data.get("ua_lastname")
        if ua_lastname:
            full_name = f"{ua_lastname} {right_data.get('ua_firstname', '')} {right_data.get('ua_middlename', '')}".strip()
            p_key = self._generate_stable_id("person_ext", full_name)

            if full_name not in third_party_cache:
                nodes.append({
                    "type": "Person",
                    "properties": {
                        "full_name": full_name,
                        "role": "Third Party Owner",
                        "taxNumber": p_key
                    }
                })
                third_party_cache[full_name] = p_key
            return p_key

        # 3. Перевірка на Компанію
        ua_company_name = right_data.get("ua_company_name")
        if ua_company_name:
            comp_code = self._get_safe_str(right_data.get("ua_company_code"))
            comp_key = comp_code if comp_code else self._generate_stable_id("comp_ext", ua_company_name)

            if comp_key not in third_party_cache:
                nodes.append({
                    "type": "Company",
                    "properties": {"name": ua_company_name, "edrpou": comp_key}
                })
                third_party_cache[comp_key] = comp_key
            return comp_key

        return None

    # =========================================================================
    # STEP PARSERS
    # =========================================================================

    def _parse_step_1_declarant(self, data: dict, raw_data: dict, nodes: list, relationships: list, person_map: dict):
        """STEP 1: Інформація про декларанта"""
        step_1 = data.get("step_1", {})
        decl_info = step_1.get("data", step_1) if isinstance(step_1, dict) else {}

        declarant_internal_id = str(raw_data.get("user_declarant_id", "")) or str(raw_data.get("id", uuid.uuid4()))
        tax_number = self._get_safe_str(decl_info.get("taxNumber"))
        if not tax_number:
            tax_number = declarant_internal_id

        full_name = f"{decl_info.get('lastname', '')} {decl_info.get('firstname', '')} {decl_info.get('middlename', ' ')}".strip()

        nodes.append({
            "type": "Person",
            "properties": {
                "full_name": full_name,
                "taxNumber": tax_number,
                "role": "Declarant",
                "region": self._get_safe_str(decl_info.get("region")),
                "nazk_id": str(raw_data.get("user_declarant_id", "")),
                "birthday": self._get_safe_str(decl_info.get("birthday")),
                "position": self._get_safe_str(decl_info.get("workPost"))
            }
        })

        # Заповнюємо мапу: ID "1" -> це декларант
        person_map["1"] = tax_number

        # Робота (Works At)
        work_edrpou = self._get_safe_str(decl_info.get("workPlaceEdrpou"))
        work_name = self._get_safe_str(decl_info.get("workPlace"))

        if work_name or work_edrpou:
            work_key = work_edrpou if work_edrpou else f"company_{work_name.replace(' ', '_')}"
            nodes.append({
                "type": "Company",
                "properties": {"name": work_name, "edrpou": work_key}
            })
            relationships.append({
                "type": "WORKS_AT",
                "from_key": tax_number,
                "to_key": work_key,
                "properties": {"position": self._get_safe_str(decl_info.get("workPost"))}
            })

    def _parse_step_2_family(self, data: dict, nodes: list, relationships: list, person_map: dict):
        """STEP 2: Члени сім'ї"""
        step_2 = data.get("step_2", {})
        family_list = step_2.get("data", []) if isinstance(step_2, dict) else []
        if isinstance(family_list, dict): family_list = []

        declarant_key = person_map.get("1")  # Ключ декларанта вже в мапі

        for mem in family_list:
            mem_name = f"{mem.get('lastname', '')} {mem.get('firstname', '')} {mem.get('middlename', '')}".strip()
            mem_tax = self._get_safe_str(mem.get("taxNumber"))
            mem_id_json = str(mem.get("id", uuid.uuid4()))

            if not mem_tax:
                mem_tax = f"family_{mem_id_json}"

            if mem_id_json:
                person_map[mem_id_json] = mem_tax

            nodes.append({
                "type": "Person",
                "properties": {
                    "full_name": mem_name,
                    "role": "Family Member",
                    "taxNumber": mem_tax,
                    "relation": mem.get("subjectRelation", "relative")
                }
            })

            if declarant_key:
                relationships.append({
                    "type": "FAMILY_MEMBER",
                    "from_key": declarant_key,
                    "to_key": mem_tax,
                    "properties": {"relation": mem.get("subjectRelation")}
                })

    def _parse_step_3_real_estate(self, data: dict, nodes: list, relationships: list, person_map: dict,
                                  third_party_cache: dict):
        """STEP 3: Нерухомість"""
        step_3 = data.get("step_3", {})
        assets = step_3.get("data", []) if isinstance(step_3, dict) else []
        if isinstance(assets, dict): assets = []

        for asset in assets:
            addr_str = f"{asset.get('city', '')}{asset.get('ua_street', '')}{asset.get('totalArea', '')}"
            asset_uuid = self._generate_stable_id("asset", addr_str)

            nodes.append({
                "type": "Asset",
                "properties": {
                    "asset_id": asset_uuid,
                    "type": asset.get("objectType", "Real Estate"),
                    "address": f"{asset.get('city', '')}, {asset.get('ua_street', '')}",
                    "area": self._get_safe_str(asset.get("totalArea"))
                }
            })

            for right in asset.get("rights", []):
                owner_key = self._resolve_owner_key(right, nodes, person_map, third_party_cache)
                if owner_key:
                    relationships.append({
                        "type": "OWNS_ASSET",
                        "from_key": owner_key,
                        "to_key": asset_uuid,
                        "properties": {
                            "type": right.get("ownershipType"),
                            "percent": right.get("percent-ownership", "100")
                        }
                    })

    def _parse_step_4_unfinished(self, data: dict, nodes: list, relationships: list, person_map: dict,
                                 third_party_cache: dict):
        """STEP 4: Незавершене будівництво"""
        step_4 = data.get("step_4", {})
        unfin_assets = step_4.get("data", []) if isinstance(step_4, dict) else []
        if isinstance(unfin_assets, dict): unfin_assets = []

        for asset in unfin_assets:
            desc_str = f"{asset.get('city', '')}{asset.get('objectType', '')}"
            asset_id = self._generate_stable_id("unfinished", desc_str)

            nodes.append({
                "type": "Asset",
                "properties": {
                    "asset_id": asset_id,
                    "type": "Unfinished Construction",
                    "objectType": asset.get("objectType"),
                    "address": asset.get("city", "")
                }
            })
            for right in asset.get("rights", []):
                owner_key = self._resolve_owner_key(right, nodes, person_map, third_party_cache)
                if owner_key:
                    relationships.append({
                        "type": "OWNS_ASSET",
                        "from_key": owner_key, "to_key": asset_id,
                        "properties": {"status": "Unfinished"}
                    })

    def _parse_step_6_vehicles(self, data: dict, nodes: list, relationships: list, person_map: dict,
                               third_party_cache: dict):
        """STEP 6: Транспорт"""
        step_6 = data.get("step_6", {})
        vehicles = step_6.get("data", []) if isinstance(step_6, dict) else []
        if isinstance(vehicles, dict): vehicles = []

        for car in vehicles:
            vin = self._get_safe_str(car.get("object_identificationNumber"))
            desc = f"{car.get('brand', '')} {car.get('model', '')} {car.get('graduationYear')}".strip()
            asset_id = vin if vin else self._generate_stable_id("vehicle", desc)

            nodes.append({
                "type": "Asset",
                "properties": {
                    "asset_id": asset_id,
                    "type": "Vehicle",
                    "description": desc,
                    "year": car.get("graduationYear"),
                    "vin": vin
                }
            })

            for right in car.get("rights", []):
                owner_key = self._resolve_owner_key(right, nodes, person_map, third_party_cache)
                if owner_key:
                    relationships.append({
                        "type": "OWNS_ASSET",
                        "from_key": owner_key,
                        "to_key": asset_id,
                        "properties": {"type": right.get("ownershipType")}
                    })

    def _parse_step_8_corp_rights(self, data: dict, nodes: list, relationships: list, person_map: dict):
        """STEP 8: Корпоративні права"""
        step_8 = data.get("step_8", {})
        corp_rights = step_8.get("data", []) if isinstance(step_8, dict) else []
        if isinstance(corp_rights, dict): corp_rights = []

        for cr in corp_rights:
            edrpou = self._get_safe_str(cr.get("corporate_rights_company_code"))
            name = cr.get("name", "Unknown Company")

            if edrpou:
                nodes.append({
                    "type": "Company",
                    "properties": {"name": name, "edrpou": edrpou}
                })
                for right in cr.get("rights", []):
                    owner_key = person_map.get(str(right.get("rightBelongs")))
                    if owner_key:
                        relationships.append({
                            "type": "OWNS_COMPANY_SHARE",
                            "from_key": owner_key,
                            "to_key": edrpou,
                            "properties": {"percent": right.get("percent-ownership", "0")}
                        })

    def _parse_step_9_beneficiary(self, data: dict, nodes: list, relationships: list, person_map: dict):
        """STEP 9: Бенефіціар"""
        step_9 = data.get("step_9", {})
        beneficiaries = step_9.get("data", []) if isinstance(step_9, dict) else []
        if isinstance(beneficiaries, dict): beneficiaries = []

        for ben in beneficiaries:
            edrpou = self._get_safe_str(ben.get("ua_company_code"))
            name = ben.get("ua_company_name")
            if edrpou:
                nodes.append({
                    "type": "Company",
                    "properties": {"name": name, "edrpou": edrpou}
                })
                owner_key = person_map.get(str(ben.get("person", "1")))
                if owner_key:
                    relationships.append({
                        "type": "BENEFICIARY_OWNER",
                        "from_key": owner_key,
                        "to_key": edrpou,
                        "properties": {}
                    })

    def _parse_step_11_incomes(self, data: dict, nodes: list, relationships: list, person_map: dict,
                               third_party_cache: dict):
        """STEP 11: Доходи"""
        step_11 = data.get("step_11", {})
        incomes = step_11.get("data", []) if isinstance(step_11, dict) else []
        if isinstance(incomes, dict): incomes = []

        declarant_key = person_map.get("1")

        for inc in incomes:
            receiver_id = str(inc.get("person_who_care", [{}])[0].get("person", "1"))
            receiver_key = person_map.get(receiver_id, declarant_key)

            inc_type = inc.get("objectType", "")
            amount = inc.get("sizeIncome", "0")

            sources = inc.get("sources", [])
            if isinstance(sources, dict): sources = [sources]

            for src in sources:
                src_name = src.get("source_ua_company_name") or \
                           f"{src.get('source_ua_lastname', '')} {src.get('source_ua_firstname', '')}".strip() or \
                           "Unknown Source"

                src_code = self._get_safe_str(src.get("source_ua_company_code"))
                src_citizen = src.get("source_citizen", "")

                source_key = None

                if src_citizen == "Громадянин України":
                    person_source_key = self._generate_stable_id("src_human", src_name)
                    if person_source_key not in third_party_cache:
                        nodes.append({
                            "type": "Person",
                            "properties": {
                                "full_name": src_name,
                                "role": "Third Party",
                                "taxNumber": person_source_key
                            }
                        })
                        third_party_cache[person_source_key] = person_source_key
                    source_key = person_source_key
                else:
                    comp_key = src_code if src_code else self._generate_stable_id("src_comp", src_name)
                    if comp_key not in third_party_cache:
                        nodes.append({
                            "type": "Company",
                            "properties": {"name": src_name, "edrpou": comp_key}
                        })
                        third_party_cache[comp_key] = comp_key
                    source_key = comp_key

                relationships.append({
                    "type": "RECEIVED_INCOME",
                    "from_key": source_key,  # Джерело (Компанія/Василь)
                    "to_key": receiver_key,  # Отримувач (Декларант/Чоловік)
                    "properties": {"amount": amount, "type": inc_type}
                })

    def _parse_step_13_liabilities(self, data: dict, nodes: list, relationships: list, person_map: dict):
        """STEP 13: Фінансові зобов'язання"""
        step_13 = data.get("step_13", {})
        liabilities = step_13.get("data", []) if isinstance(step_13, dict) else []
        if isinstance(liabilities, dict): liabilities = []

        for liab in liabilities:
            desc = f"{liab.get('objectType')}{liab.get('sizeObligation')}{liab.get('currency')}"
            liab_id = self._generate_stable_id("liability", desc)

            amount = f"{liab.get('sizeObligation')} {liab.get('currency')}"
            nodes.append({
                "type": "Liability",
                "properties": {
                    "liability_id": liab_id,
                    "type": liab.get("objectType"),
                    "amount": amount
                }
            })

            debtor_key = person_map.get(str(liab.get("person_who_care", "1")))
            if debtor_key:
                relationships.append({
                    "type": "HAS_LIABILITY",
                    "from_key": debtor_key,
                    "to_key": liab_id
                })

            creditor_edrpou = self._get_safe_str(liab.get("emitent_ua_company_code"))
            if creditor_edrpou:
                nodes.append({
                    "type": "Company",
                    "properties": {"name": liab.get("emitent_ua_company_name"), "edrpou": creditor_edrpou}
                })
                relationships.append({
                    "type": "OWED_TO",
                    "from_key": liab_id,
                    "to_key": creditor_edrpou
                })

    def _parse_step_16_memberships(self, data: dict, nodes: list, relationships: list, person_map: dict):
        """STEP 16: Членство в організаціях"""
        step_16 = data.get("step_16", {})
        orgs = step_16.get("data", {}).get("part_org", [])
        if isinstance(orgs, dict): orgs = []

        declarant_key = person_map.get("1")

        for org in orgs:
            code = self._get_safe_str(org.get("reestrCode"))
            name = org.get("objectName")
            org_key = code if code else self._generate_stable_id("org", name)

            nodes.append({
                "type": "Company",
                "properties": {"name": name, "edrpou": org_key, "type": "NGO"}
            })

            if declarant_key:
                relationships.append({
                    "type": "MEMBER_OF",
                    "from_key": declarant_key,
                    "to_key": org_key,
                    "properties": {"role": org.get("objectType")}
                })