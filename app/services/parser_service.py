import json
import uuid
from typing import Any

from app.services.identity_resolver import IdentityResolver


class ParserService:
    # === 1. СЛОВНИКИ ДЛЯ ПЕРЕКЛАДУ (MAPPINGS - ENGLISH) ===

    # Переклад типів зв'язків для Neo4j (Human Readable English)
    RELATIONSHIP_MAP = {
        "WORKS_AT": "WORKS AT",
        "FAMILY_MEMBER": "FAMILY MEMBER",
        "OWNS_ASSET": "OWNS ASSET",
        "OWNS_SECURITIES": "OWNS SECURITIES",
        "OWNS_COMPANY_SHARE": "OWNS CORP RIGHTS",
        "BENEFICIARY_OWNER": "BENEFICIARY",
        "RECEIVED_INCOME": "RECEIVED INCOME",
        "HAS_LIABILITY": "HAS LIABILITY",
        "OWED_TO": "OWED TO",
        "MADE_TRANSACTION": "MADE TRANSACTION",
        "MEMBER_OF": "MEMBER OF"
    }

    # Базовий словник перекладу типів власності (English)
    OWNERSHIP_TYPE_MAP = {
        "ownership": "Ownership",
        "joint ownership": "Joint Ownership",
        "common property": "Common Property",
        "shared ownership": "Shared Ownership",
        "rent": "Rent",
        "use": "Right of Use",
        "other right of use": "Other Right of Use",
        "free use": "Free Use",
        "trust": "Trust",
        "beneficial owner": "Beneficial Ownership",
        "superficies": "Superficies",
        "emphyteusis": "Emphyteusis",

        # Конкретні значення з "Інше право користування"
        "місце реєстрації": "Registration Place",
        "проживання та користування": "Residence and Use"
    }

    # Типи активів (English)
    ASSET_TYPE_MAP = {
        "Valuable Movable": "Valuable Movable Property",
        "Vehicle": "Vehicle",
        "Financial": "Financial Asset",
        "Intangible": "Intangible Asset",
        "Unfinished Construction": "Unfinished Construction",
        "Real Estate": "Real Estate"
    }

    # ОНОВЛЕНИЙ КОНСТРУКТОР
    def __init__(self, db_service, crypto_service, llm_service=None):
        self.db_service = db_service
        self.crypto_service = crypto_service
        self.llm_service = llm_service

        # Передаємо crypto_service в резолвер
        self.resolver = IdentityResolver(db_service, crypto_service)

    def _get_rel_type(self, key: str) -> str:
        return self.RELATIONSHIP_MAP.get(key, key)

    # --- HELPER: Розумне визначення типу власності ---
    def _resolve_ownership(self, right: dict) -> str:
        """
        Визначає тип зв'язку (Ownership/Rent/etc).
        """
        raw_type = self._get_safe_str(right.get("ownershipType"))
        other_val = self._get_safe_str(right.get("otherOwnership"))

        # Нормалізація для перевірки
        raw_lower = raw_type.lower()
        other_lower = other_val.lower()

        # 1. Специфічна логіка для Лісхолду (Leasehold)
        if "leashold" in other_lower or "лісхолд" in other_lower:
            return "Leasehold"

        # 2. Якщо є уточнення в otherOwnership
        if other_val and ("інше" in raw_lower or "other" in raw_lower or not raw_type):
            return self.OWNERSHIP_TYPE_MAP.get(other_lower, other_val)

        # 3. Треті особи
        if "статті 46" in raw_lower or "third party" in raw_lower:
            return "Third Party Ownership"

        # 4. Стандартний переклад
        return self.OWNERSHIP_TYPE_MAP.get(raw_lower, raw_type) or raw_type

    def _generate_stable_id(self, *args) -> str:
        text_seed = "".join(str(arg).strip().lower() for arg in args)
        return str(uuid.uuid5(uuid.NAMESPACE_DNS, text_seed))

    def _get_safe_str(self, data: Any) -> str:
        if data is None: return ""
        s = str(data).strip()
        if s.lower() in ["[не застосовується]", "[конфіденційна інформація]", "null", "none", "[не відомо]", "na",
                         "n/a"]:
            return ""
        return s

    # =========================================================================
    # MAIN PARSER METHODS (Logic remains mostly the same, ensuring English mappings are used)
    # =========================================================================

    def parse_declaration_json(self, raw_data: dict) -> dict:
        nodes = []
        relationships = []
        person_map = {}
        third_party_cache = {}

        profile = self._extract_profile(raw_data)
        resolved_uuid = self.resolver.resolve_declarant_uuid(profile)
        search_key = profile["search_key"]
        region_val = profile["region"]

        data = raw_data.get("data", raw_data)

        self._parse_step_1_declarant(data, raw_data, nodes, relationships, person_map, resolved_uuid, search_key,
                                     region_val)
        self._parse_step_2_family(data, nodes, relationships, person_map, resolved_uuid)
        self._parse_step_3_real_estate(data, nodes, relationships, person_map, third_party_cache)
        self._parse_step_4_unfinished(data, nodes, relationships, person_map, third_party_cache)
        self._parse_step_5_movables(data, nodes, relationships, person_map, third_party_cache)
        self._parse_step_6_vehicles(data, nodes, relationships, person_map, third_party_cache)
        self._parse_step_7_securities(data, nodes, relationships, person_map)
        self._parse_step_8_corp_rights(data, nodes, relationships, person_map)
        self._parse_step_9_beneficiary(data, nodes, relationships, person_map)
        self._parse_step_10_intangibles(data, nodes, relationships, person_map)
        self._parse_step_11_incomes(data, nodes, relationships, person_map, third_party_cache)
        self._parse_step_12_assets(data, nodes, relationships, person_map)
        self._parse_step_13_liabilities(data, nodes, relationships, person_map)
        self._parse_step_14_expenditures(data, nodes, relationships, person_map)
        self._parse_step_16_memberships(data, nodes, relationships, person_map)

        return {"nodes": nodes, "relationships": relationships}

    def _resolve_owner_key(self, right_data: dict, nodes: list, person_map: dict, third_party_cache: dict) -> str:
        owner_id = str(right_data.get("rightBelongs", ""))
        if owner_id in person_map:
            return person_map[owner_id]

        # Третя особа (фізична)
        ua_lastname = self._get_safe_str(right_data.get("ua_lastname"))
        if ua_lastname:
            full_name = f"{ua_lastname} {right_data.get('ua_firstname', '')} {right_data.get('ua_middlename', '')}".strip()
            p_key = self._generate_stable_id("person_ext", full_name)
            if full_name not in third_party_cache:
                nodes.append({"type": "Person",
                              "properties": {"full_name": full_name, "role": "Third Party Owner", "taxNumber": p_key}})
                third_party_cache[full_name] = p_key
            return p_key

        # Третя особа (юридична)
        ua_company_name = self._get_safe_str(right_data.get("ua_company_name") or right_data.get("ukr_company_name"))
        eng_company_name = self._get_safe_str(right_data.get("eng_company_name"))
        final_comp_name = ua_company_name if ua_company_name else eng_company_name

        if final_comp_name:
            comp_code = self._get_safe_str(
                right_data.get("ua_company_code") or right_data.get("ukr_company_code") or right_data.get(
                    "eng_company_code"))
            comp_key = comp_code if comp_code else self._generate_stable_id("comp_ext", final_comp_name)

            if comp_key not in third_party_cache:
                nodes.append({"type": "Company", "properties": {
                    "name": final_comp_name,
                    "edrpou": comp_key,
                    "address": self._get_safe_str(right_data.get("ukr_company_address", "")) or self._get_safe_str(
                        right_data.get("eng_company_address", ""))
                }})
                third_party_cache[comp_key] = comp_key
            return comp_key
        return None

    def _parse_step_1_declarant(self, data, raw_data, nodes, relationships, person_map, resolved_uuid, search_key,
                                region_val):
        step_1 = data.get("step_1", {})
        decl_info = step_1.get("data", step_1) if isinstance(step_1, dict) else {}
        full_name = f"{decl_info.get('lastname', '')} {decl_info.get('firstname', '')} {decl_info.get('middlename', '')}".strip()

        nodes.append({
            "type": "Person",
            "properties": {
                "uuid": resolved_uuid,
                "search_key": search_key,
                "full_name": full_name,
                "region": region_val,
                "role": "Declarant"
            }
        })
        declarant_temp_id = "1"
        person_map["1"] = declarant_temp_id

        work_name = self._get_safe_str(decl_info.get("workPlace"))
        if work_name:
            work_key = self._get_safe_str(decl_info.get("workPlaceEdrpou")) or self._generate_stable_id("company",
                                                                                                        work_name)
            nodes.append({"type": "Company", "properties": {"name": work_name, "edrpou": work_key}})
            relationships.append({
                "type": self._get_rel_type("WORKS_AT"),
                "from_key": declarant_temp_id,
                "to_key": work_key,
                "properties": {"position": decl_info.get("workPost")}
            })

    def _parse_step_2_family(self, data, nodes, relationships, person_map, declarant_uuid):
        step_2 = data.get("step_2", {})
        family_list = step_2.get("data", []) if isinstance(step_2, dict) else []
        if isinstance(family_list, dict): family_list = []

        for mem in family_list:
            mem_name = f"{mem.get('lastname', '')} {mem.get('firstname', '')} {mem.get('middlename', '')}".strip()
            relation = mem.get("subjectRelation", "relative")

            # Генерація ID
            raw_last = str(mem.get('lastname', '')).strip().lower()
            raw_first = str(mem.get('firstname', '')).strip().lower()
            raw_mid = str(mem.get('middlename', '')).strip().lower()
            name_for_seed = f"{raw_last}{raw_first}{raw_mid}"
            relation_for_seed = str(relation).strip().lower()
            unique_seed = f"{declarant_uuid}_{name_for_seed}_{relation_for_seed}"
            family_uuid = self._generate_stable_id("family_member", unique_seed)

            mem_id_json = str(mem.get("id"))
            person_map[mem_id_json] = mem_id_json

            nodes.append({
                "type": "Person",
                "properties": {
                    "uuid": family_uuid,
                    "id": mem_id_json,
                    "full_name": mem_name,
                    "taxNumber": self._get_safe_str(mem.get("taxNumber")),
                    "role": "Family Member"
                }
            })
            relationships.append({
                "type": self._get_rel_type("FAMILY_MEMBER"),
                "from_key": "1",
                "to_key": mem_id_json,
                "properties": {"relation": relation}
            })

    def _parse_step_3_real_estate(self, data, nodes, relationships, person_map, third_party_cache):
        step_3 = data.get("step_3", {})
        assets = step_3.get("data", [])
        if isinstance(assets, dict): assets = []

        COUNTRY_MAP = {
            "1": "Ukraine",
            "840": "USA",
            "826": "UK",
            "40": "Austria",  # <--- ДОДАНО
            "196": "Cyprus",  # <--- ДОДАНО
            "276": "Germany",
            "250": "France",
            "380": "Italy",
            "724": "Spain",
            "792": "Turkey",
            "784": "UAE"
        }

        for asset in assets:
            try:
                raw_type = asset.get("objectType", "Real Estate")
                if raw_type == "Інше":
                    obj_type = self._get_safe_str(asset.get("otherObjectType")) or "Other"
                else:
                    obj_type = self.ASSET_TYPE_MAP.get(raw_type, raw_type)

                # Адреса
                loc_parts = []
                city = self._get_safe_str(asset.get("city"))
                region = self._get_safe_str(asset.get("region"))
                country_code = str(asset.get("country", ""))

                if country_code and country_code != "1":
                    loc_parts.append(COUNTRY_MAP.get(country_code, f"Country {country_code}"))
                if region: loc_parts.append(region)
                if city: loc_parts.append(city)

                if not loc_parts:
                    address_display = "Hidden Address"
                else:
                    address_display = ", ".join(loc_parts)

                area = str(asset.get("totalArea", "")).replace(",", ".")
                owning_date = asset.get("owningDate", "")
                cost = self._get_safe_str(asset.get("cost_date_assessment"))

                unique_str = f"{obj_type}_{area}_{owning_date}_{address_display}"
                if asset.get("iteration"): unique_str += f"_{asset.get('iteration')}"
                asset_id = self._generate_stable_id("asset", unique_str)

                nodes.append({
                    "type": "Asset",
                    "properties": {
                        "asset_id": asset_id,
                        "type": obj_type,
                        "area": area,
                        "address": address_display,
                        "cost": cost,
                        "owning_date": owning_date
                    }
                })

                for right in asset.get("rights", []):
                    owner_key = self._resolve_owner_key(right, nodes, person_map, third_party_cache)
                    if owner_key:
                        final_ownership = self._resolve_ownership(right)
                        percent = str(right.get("percentownership", "100")).replace(",", ".")
                        relationships.append({
                            "type": "OWNS_ASSET",  # Hardcoded English type as fallback/standard
                            "from_key": owner_key,
                            "to_key": asset_id,
                            "properties": {
                                "type": final_ownership,
                                "percent": percent
                            }
                        })
            except Exception as e:
                print(f"Error parsing asset: {e}")
                continue

    # ... (Інші методи parse_step_X оновлюють типи активів через ASSET_TYPE_MAP так само)

    def _parse_step_4_unfinished(self, data, nodes, relationships, person_map, third_party_cache):
        step_4 = data.get("step_4", {})
        assets = step_4.get("data", []) if isinstance(step_4, dict) else []
        if isinstance(assets, dict): assets = []
        for asset in assets:
            name = f"{asset.get('objectType')} {asset.get('otherObjectType', '')}"
            asset_id = self._generate_stable_id("unfin", name, asset.get('iteration', ''))
            nodes.append({"type": "Asset",
                          "properties": {"asset_id": asset_id,
                                         "type": self.ASSET_TYPE_MAP.get("Unfinished Construction"),
                                         "description": name}})
            for right in asset.get("rights", []):
                owner_key = self._resolve_owner_key(right, nodes, person_map, third_party_cache)
                if owner_key:
                    final_ownership = self._resolve_ownership(right)
                    relationships.append({
                        "type": self._get_rel_type("OWNS_ASSET"),
                        "from_key": owner_key, "to_key": asset_id,
                        "properties": {"type": final_ownership}
                    })

    def _parse_step_5_movables(self, data, nodes, relationships, person_map, third_party_cache):
        step_5 = data.get("step_5", {})
        items = step_5.get("data", []) if isinstance(step_5, dict) else []
        if isinstance(items, dict): items = []
        for item in items:
            brand = item.get("trademark", "") or item.get("manufacturerName", "")
            desc = item.get("propertyDescr", "")
            asset_id = self._generate_stable_id("movable", brand, desc, item.get("iteration", ""))
            nodes.append({"type": "Asset",
                          "properties": {"asset_id": asset_id,
                                         "type": self.ASSET_TYPE_MAP.get("Valuable Movable"),
                                         "brand": brand,
                                         "description": desc}})
            for right in item.get("rights", []):
                owner_key = self._resolve_owner_key(right, nodes, person_map, third_party_cache)
                if owner_key:
                    final_ownership = self._resolve_ownership(right)
                    relationships.append({
                        "type": self._get_rel_type("OWNS_ASSET"),
                        "from_key": owner_key, "to_key": asset_id,
                        "properties": {"type": final_ownership}
                    })

    def _parse_step_6_vehicles(self, data, nodes, relationships, person_map, third_party_cache):
        step_6 = data.get("step_6", {})
        vehicles = step_6.get("data", []) if isinstance(step_6, dict) else []
        if isinstance(vehicles, dict): vehicles = []
        for car in vehicles:
            vin = self._get_safe_str(car.get("object_identificationNumber"))
            brand = car.get("brand", "")
            model = car.get("model", "")
            year = car.get("graduationYear", "")
            asset_id = vin if vin else self._generate_stable_id("car", brand, model, year, car.get("owningDate", ""))
            nodes.append({"type": "Asset",
                          "properties": {"asset_id": asset_id,
                                         "type": self.ASSET_TYPE_MAP.get("Vehicle"),
                                         "brand": brand,
                                         "model": model,
                                         "year": year}})
            for right in car.get("rights", []):
                owner_key = self._resolve_owner_key(right, nodes, person_map, third_party_cache)
                if owner_key:
                    final_ownership = self._resolve_ownership(right)
                    relationships.append({
                        "type": self._get_rel_type("OWNS_ASSET"),
                        "from_key": owner_key, "to_key": asset_id,
                        "properties": {"type": final_ownership}
                    })

    def _parse_step_7_securities(self, data, nodes, relationships, person_map):
        step_7 = data.get("step_7", {})
        securities = step_7.get("data", []) if isinstance(step_7, dict) else []
        if isinstance(securities, dict): securities = []
        for sec in securities:
            issuer_name = sec.get("emitent_ua_company_name") or sec.get("emitent_eng_company_name")
            issuer_code = self._get_safe_str(sec.get("emitent_ua_company_code")) or self._get_safe_str(
                sec.get("emitent_eng_company_code"))
            comp_key = issuer_code if issuer_code else self._generate_stable_id("issuer", issuer_name)
            nodes.append(
                {"type": "Company", "properties": {"name": issuer_name, "edrpou": comp_key, "is_issuer": True}})
            for right in sec.get("rights", []):
                owner_key = person_map.get(str(right.get("rightBelongs")))
                if owner_key:
                    final_ownership = self._resolve_ownership(right)
                    relationships.append({
                        "type": self._get_rel_type("OWNS_SECURITIES"),
                        "from_key": owner_key, "to_key": comp_key,
                        "properties": {"type": final_ownership, "amount": str(sec.get("amount", ""))}
                    })

    def _parse_step_8_corp_rights(self, data, nodes, relationships, person_map):
        step_8 = data.get("step_8", {})
        rights = step_8.get("data", []) if isinstance(step_8, dict) else []
        if isinstance(rights, dict): rights = []
        for cr in rights:
            name = cr.get("name")
            comp_key = self._get_safe_str(cr.get("corporate_rights_company_code")) or self._generate_stable_id("corp",
                                                                                                               name)
            nodes.append({"type": "Company", "properties": {"name": name, "edrpou": comp_key}})
            for right in cr.get("rights", []):
                owner_key = person_map.get(str(right.get("rightBelongs")))
                if owner_key:
                    final_ownership = self._resolve_ownership(right)
                    relationships.append({
                        "type": self._get_rel_type("OWNS_COMPANY_SHARE"),
                        "from_key": owner_key, "to_key": comp_key,
                        "properties": {"type": final_ownership, "percent": str(cr.get("cost_percent", ""))}
                    })

    def _parse_step_9_beneficiary(self, data, nodes, relationships, person_map):
        step_9 = data.get("step_9", {})
        bens = step_9.get("data", []) if isinstance(step_9, dict) else []
        if isinstance(bens, dict): bens = []
        for ben in bens:
            name = ben.get("ua_company_name_beneficial_owner") or ben.get("en_company_name_beneficial_owner")
            comp_key = self._get_safe_str(ben.get("company_code_beneficial_owner")) or self._generate_stable_id(
                "ben_comp", name)
            nodes.append({"type": "Company", "properties": {"name": name, "edrpou": comp_key}})
            for person_care in ben.get("person_who_care", []):
                owner_key = person_map.get(str(person_care.get("rightBelongs", "1")))
                if owner_key:
                    relationships.append(
                        {"type": self._get_rel_type("BENEFICIARY_OWNER"), "from_key": owner_key, "to_key": comp_key})

    def _parse_step_10_intangibles(self, data, nodes, relationships, person_map):
        step_10 = data.get("step_10", {})
        objs = step_10.get("data", []) if isinstance(step_10, dict) else []
        if isinstance(objs, dict): objs = []
        for obj in objs:
            desc = obj.get("descriptionObject", "")
            asset_id = self._generate_stable_id("ip", desc, obj.get("owningDate", ""))
            nodes.append({"type": "Asset",
                          "properties": {"asset_id": asset_id,
                                         "type": self.ASSET_TYPE_MAP.get("Intangible"),
                                         "description": desc}})
            for right in obj.get("rights", []):
                owner_key = person_map.get(str(right.get("rightBelongs", "1")))
                if owner_key:
                    final_ownership = self._resolve_ownership(right)
                    relationships.append({
                        "type": self._get_rel_type("OWNS_ASSET"),
                        "from_key": owner_key, "to_key": asset_id,
                        "properties": {"type": final_ownership}
                    })

    def _parse_step_11_incomes(self, data, nodes, relationships, person_map, third_party_cache):
        step_11 = data.get("step_11", {})
        incomes = step_11.get("data", []) if isinstance(step_11, dict) else []
        if isinstance(incomes, dict): incomes = []
        declarant_key = person_map.get("1")
        for inc in incomes:
            try:
                receiver_id = str(inc.get("person_who_care", [{}])[0].get("person", "1"))
            except:
                receiver_id = "1"
            receiver_key = person_map.get(receiver_id, declarant_key)
            sources = inc.get("sources", [])
            if isinstance(sources, dict): sources = [sources]
            for src in sources:
                src_name = src.get("source_ua_company_name") or src.get("source_eng_fullname") or \
                           f"{src.get('source_ua_lastname', '')} {src.get('source_ua_firstname', '')}".strip()
                is_human = src.get("source_citizen") == "Громадянин України" and not src_name.isupper()
                if is_human:
                    source_key = self._generate_stable_id("src_human", src_name)
                    if source_key not in third_party_cache:
                        nodes.append({"type": "Person",
                                      "properties": {"full_name": src_name, "role": "Source", "taxNumber": source_key}})
                        third_party_cache[source_key] = source_key
                else:
                    src_code = self._get_safe_str(src.get("source_ua_company_code"))
                    source_key = src_code if src_code else self._generate_stable_id("src_comp", src_name)
                    if source_key not in third_party_cache:
                        nodes.append({"type": "Company", "properties": {"name": src_name, "edrpou": source_key}})
                        third_party_cache[source_key] = source_key
                relationships.append({
                    "type": self._get_rel_type("RECEIVED_INCOME"),
                    "from_key": source_key, "to_key": receiver_key,
                    "properties": {"amount": str(inc.get("sizeIncome", "0")), "type": inc.get("objectType")}
                })

    def _parse_step_12_assets(self, data, nodes, relationships, person_map):
        step_12 = data.get("step_12", {})
        assets = step_12.get("data", []) if isinstance(step_12, dict) else []
        if isinstance(assets, dict): assets = []
        for asset in assets:
            amount = asset.get("sizeAssets", "0")
            currency = asset.get("assetsCurrency", "UAH")
            org_ua = self._get_safe_str(asset.get("organization_ua_company_name"))
            org_eng = self._get_safe_str(asset.get("organization_eng_company_name"))
            bank_name = org_ua or org_eng or "Cash"
            for right in asset.get("rights", []):
                owner_key = person_map.get(str(right.get("rightBelongs", "1")))
                if owner_key:
                    asset_id = self._generate_stable_id("fin_asset", asset.get("objectType"), amount, currency,
                                                        bank_name, asset.get("iteration", ""))
                    nodes.append({"type": "Asset",
                                  "properties": {"asset_id": asset_id,
                                                 "type": self.ASSET_TYPE_MAP.get("Financial"),
                                                 "amount": f"{amount} {currency}",
                                                 "institution": bank_name}})
                    final_ownership = self._resolve_ownership(right)
                    relationships.append({
                        "type": self._get_rel_type("OWNS_ASSET"),
                        "from_key": owner_key, "to_key": asset_id,
                        "properties": {"type": final_ownership}
                    })

    def _parse_step_13_liabilities(self, data, nodes, relationships, person_map):
        step_13 = data.get("step_13", {})
        liabs = step_13.get("data", []) if isinstance(step_13, dict) else []
        if isinstance(liabs, dict): liabs = []
        for liab in liabs:
            liab_id = self._generate_stable_id("liab", liab.get("sizeObligation"), liab.get("dateOrigin", ""))
            nodes.append({"type": "Liability", "properties": {"liability_id": liab_id,
                                                              "amount": f"{liab.get('sizeObligation')} {liab.get('currency')}"}})
            debtor_key = person_map.get(str(liab.get("person_who_care", [{"person": "1"}])[0].get("person", "1")))
            if debtor_key:
                relationships.append(
                    {"type": self._get_rel_type("HAS_LIABILITY"), "from_key": debtor_key, "to_key": liab_id})
            cred_name = liab.get("emitent_ukr_company_name") or liab.get("emitent_eng_company_name")
            if cred_name:
                cred_key = self._get_safe_str(liab.get("emitent_ua_company_code")) or self._generate_stable_id(
                    "creditor", cred_name)
                nodes.append({"type": "Company", "properties": {"name": cred_name, "edrpou": cred_key}})
                relationships.append({"type": self._get_rel_type("OWED_TO"), "from_key": liab_id, "to_key": cred_key})

    def _parse_step_14_expenditures(self, data, nodes, relationships, person_map):
        step_14 = data.get("step_14", {})
        exps = step_14.get("data", []) if isinstance(step_14, dict) else []
        if isinstance(exps, dict): exps = []
        declarant_key = person_map.get("1")
        for exp in exps:
            trans_id = self._generate_stable_id("trans", exp.get("specExpenses"), exp.get("transactionDate", ""))
            nodes.append({"type": "Transaction", "properties": {"id": trans_id, "type": exp.get("specExpenses"),
                                                                "date": exp.get("transactionDate")}})
            if declarant_key:
                relationships.append(
                    {"type": self._get_rel_type("MADE_TRANSACTION"), "from_key": declarant_key, "to_key": trans_id})

    def _parse_step_16_memberships(self, data, nodes, relationships, person_map):
        step_16 = data.get("step_16", {})
        orgs = step_16.get("data", {}).get("part_org", [])
        if isinstance(orgs, dict): orgs = []
        declarant_key = person_map.get("1")
        for org in orgs:
            name = org.get("objectName")
            org_key = self._get_safe_str(org.get("reestrCode")) or self._generate_stable_id("org", name)
            nodes.append({"type": "Company", "properties": {"name": name, "edrpou": org_key, "type": "NGO"}})
            if declarant_key:
                relationships.append({
                    "type": self._get_rel_type("MEMBER_OF"),
                    "from_key": declarant_key, "to_key": org_key,
                    "properties": {"role": "Member"}
                })

    def _create_search_key(self, lastname, firstname, middlename):
        import re
        raw = f"{lastname}{firstname}{middlename}"
        return re.sub(r'[^a-zA-Zа-яА-ЯіІїЇєЄґҐ0-9]', '', str(raw)).lower()

    def _extract_profile(self, raw_data: dict) -> dict:
        data = raw_data.get("data", raw_data)
        step_1 = data.get("step_1", {})
        decl_info = step_1.get("data", step_1) if isinstance(step_1, dict) else {}
        l_name = self._get_safe_str(decl_info.get("lastname"))
        f_name = self._get_safe_str(decl_info.get("firstname"))
        m_name = self._get_safe_str(decl_info.get("middlename"))
        search_key = self._create_search_key(l_name, f_name, m_name)
        region = (self._get_safe_str(decl_info.get("actual_region")) or
                  self._get_safe_str(decl_info.get("registered_region")) or
                  self._get_safe_str(decl_info.get("city")))
        work_edrpou = self._get_safe_str(decl_info.get("workPlaceEdrpou"))
        family_names = []
        step_2 = data.get("step_2", {})
        family_list = step_2.get("data", []) if isinstance(step_2, dict) else []
        for mem in family_list:
            fname = f"{mem.get('lastname', '')} {mem.get('firstname', '')} {mem.get('middlename', '')}".strip()
            if fname: family_names.append(fname)
        return {
            "search_key": search_key,
            "full_name": f"{l_name} {f_name} {m_name}".strip(),
            "region": region,
            "work_edrpous": [work_edrpou] if work_edrpou else [],
            "family_names": family_names
        }