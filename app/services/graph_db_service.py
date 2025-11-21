from neo4j import GraphDatabase
from app.core.config import settings
from app.schemas.risk import GraphModel, Node, Relationship
from typing import List, Dict, Any

class GraphDBService:
    def __init__(self):
        self.driver = GraphDatabase.driver(
            settings.NEO4J_URI,
            auth=(settings.NEO4J_USER, settings.NEO4J_PASSWORD)
        )

    def close(self):
        self.driver.close()

    def find_candidates_by_key(self, search_key: str) -> List[Dict[str, Any]]:
        with self.driver.session() as session:
            query = "MATCH (p:Person {search_key: $search_key}) RETURN p"
            results = session.run(query, search_key=search_key)
            return [dict(record["p"]) for record in results]

    def upsert_person(self, uuid: str, all_props: dict):
        """Зберігає ноду з міткою :Person"""
        with self.driver.session() as session:
            query = """
            MERGE (p:Person {uuid: $uuid})
            ON CREATE SET p = $props
            ON MATCH SET p += $props
            """
            session.run(query, uuid=uuid, props=all_props)

    def upsert_company(self, edrpou: str, props: dict):
        """Зберігає ноду з міткою :Company"""
        with self.driver.session() as session:
            query = """
            MERGE (c:Company {edrpou: $edrpou})
            ON CREATE SET c = $props
            ON MATCH SET c += $props
            """
            session.run(query, edrpou=edrpou, props=props)

    def upsert_asset(self, uuid: str, props: dict):
        """НОВИЙ МЕТОД: Зберігає ноду з міткою :Asset"""
        with self.driver.session() as session:
            query = """
            MERGE (a:Asset {uuid: $uuid})
            ON CREATE SET a = $props
            ON MATCH SET a += $props
            """
            session.run(query, uuid=uuid, props=props)

    def create_relationship_by_uuid(self, rel_type: str, from_uuid: str, to_uuid: str, props: dict):
        with self.driver.session() as session:
            # Шукаємо по UUID або EDRPOU (для компаній)
            query = (
                "MATCH (a), (b) "
                "WHERE (a.uuid = $from_id OR a.edrpou = $from_id) "
                "AND (b.uuid = $to_id OR b.edrpou = $to_id OR b.taxNumber = $to_id) "
                f"MERGE (a)-[r:{rel_type}]->(b) "
                "ON CREATE SET r += $props "
            )
            session.run(query, from_id=from_uuid, to_id=to_uuid, props=props)

    def analyze_risks(self, declarant_uuid: str) -> List[Dict[str, Any]]:
        with self.driver.session() as session:
            risks = []

            # 1. Прямий конфлікт: Працює/Отримує дохід там, де є власником
            conflicts = session.execute_read(self._check_self_interest, declarant_uuid)
            risks.extend(conflicts)

            # 2. Незаконне сумісництво: Чиновник володіє бізнесом (будь-яким)
            business = session.execute_read(self._check_business_ownership, declarant_uuid)
            risks.extend(business)

            ngo_risks = session.execute_read(self._check_ngo_risk, declarant_uuid)
            risks.extend(ngo_risks)

            # 3. Сімейний конфлікт: Сім'я отримує дохід від компанії, де декларант працює або володіє
            family_risks = session.execute_read(self._check_family_conflict, declarant_uuid)
            risks.extend(family_risks)

            # 4. Підозрілі подарунки (від третіх осіб)
            gifts = session.execute_read(self._check_suspicious_gifts, declarant_uuid)
            risks.extend(gifts)

            # НОВА ПЕРЕВІРКА: Великі доходи членів сім'ї
            large_income = session.execute_read(self._check_large_family_income, declarant_uuid)
            risks.extend(large_income)

            return risks

    @staticmethod
    def _check_self_interest(tx, uuid: str):
        """Працює в компанії АБО отримує дохід від компанії, якою володіє."""
        query = """
        MATCH (p:Person {uuid: $uuid})
        MATCH (p)-[:WORKS_AT|RECEIVED_INCOME]->(c:Company)
        MATCH (p)-[:OWNS_COMPANY_SHARE|BENEFICIARY_OWNER]->(c)
        RETURN c.name as company_name, c.edrpou as company_code, "Self-Interest: Working in/Income from own company" as risk_type
        """
        return [{"type": r["risk_type"], "details": dict(r)} for r in tx.run(query, uuid=uuid)]

    @staticmethod
    def _check_business_ownership(tx, uuid: str):
        """
        Перевіряє володіння корпоративними правами.
        ВИКЛЮЧЕННЯ: Благодійні організації (БО) та Громадські організації (ГО).
        Володіння ними дозволено, якщо декларант не здійснює управління (директор).
        """
        query = """
            MATCH (p:Person {uuid: $uuid})
            MATCH (p)-[r:OWNS_COMPANY_SHARE]->(c:Company)
            // Фільтруємо неприбуткові організації за назвою або правовою формою
            WHERE NOT (
                toLower(c.name) CONTAINS 'благодійн' OR 
                toLower(c.name) CONTAINS 'фонд' OR 
                toLower(c.name) CONTAINS 'громадськ' OR 
                toLower(c.legal_form) CONTAINS 'благодійн' OR
                toLower(c.legal_form) CONTAINS 'громадськ'
            )
            RETURN c.name as company_name, 
                   r.percent as percent, 
                   "Business Ownership: Public official owns profit-seeking company" as risk_type
            """
        return [{"type": r["risk_type"], "details": dict(r)} for r in tx.run(query, uuid=uuid)]

    @staticmethod
    def _check_ngo_risk(tx, uuid: str):
        """
        ОКРЕМА ПЕРЕВІРКА: Благодійні/Громадські організації.
        Це НЕ порушення ст. 25, але може бути конфліктом інтересів,
        якщо мер виділяє кошти своєму ж фонду.
        """
        query = """
            MATCH (p:Person {uuid: $uuid})
            MATCH (p)-[r:OWNS_COMPANY_SHARE|IS_MEMBER_OF]->(c:Company)
            WHERE (
                toLower(c.name) CONTAINS 'благодійн' OR 
                toLower(c.name) CONTAINS 'фонд' OR 
                toLower(c.name) CONTAINS 'громадськ' OR
                toLower(c.legal_form) CONTAINS 'благодійн'
            )
            // Перевіряємо, чи є декларант КЕРІВНИКОМ (Директор, Голова) - це заборонено
            OPTIONAL MATCH (p)-[role:WORKS_AT]->(c)
            WITH p, c, r, role
            RETURN c.name as company_name,
                   c.edrpou as edrpou,
                   CASE 
                     WHEN role IS NOT NULL THEN "Prohibited Management: Official manages NGO/Charity"
                     ELSE "NGO Affiliation: Founder/Member (Potential Conflict of Interest)"
                   END as risk_type,
                   CASE 
                     WHEN role IS NOT NULL THEN "Critical"
                     ELSE "Info/Warning"
                   END as risk_level
            """
        return [{"type": r["risk_type"], "details": dict(r), "level": r["risk_level"]} for r in
                tx.run(query, uuid=uuid)]

    @staticmethod
    def _check_family_conflict(tx, uuid: str):
        """Сім'я отримує гроші від компанії, пов'язаної з декларантом."""
        query = """
        MATCH (p:Person {uuid: $uuid})-[:FAMILY_MEMBER]->(fam:Person)
        MATCH (fam)-[inc:RECEIVED_INCOME]->(c:Company)
        WHERE (p)-[:WORKS_AT|OWNS_COMPANY_SHARE|BENEFICIARY_OWNER]->(c)
        RETURN fam.full_name as family_member, c.name as company, "Family Conflict: Relative gets income from Declarant's company" as risk_type
        """
        return [{"type": r["risk_type"], "details": dict(r)} for r in tx.run(query, uuid=uuid)]

    @staticmethod
    def _check_suspicious_gifts(tx, uuid: str):
        """
        Шукаємо вхідні транзакції (RECEIVED_INCOME) від людей, які не є родичами.
        Тип доходу має містити 'Подарунок'.
        """
        query = """
            MATCH (p:Person {uuid: $uuid})
            // Стрілка входить в P (Декларанта) від Sender
            MATCH (sender:Person)-[inc:RECEIVED_INCOME]->(p)
            WHERE NOT (p)-[:FAMILY_MEMBER]-(sender) 
            AND toLower(inc.type) CONTAINS 'подарунок'
            RETURN sender.full_name as sender_name, inc.amount as amount, "Suspicious Gift" as risk_type
            """
        return [{"type": r["risk_type"], "details": dict(r)} for r in tx.run(query, uuid=uuid)]

    @staticmethod
    def _check_direct_conflict(tx, uuid: str):
        query = """
        MATCH (p:Person {uuid: $uuid})
        MATCH (p)-[:RECEIVED_INCOME|WORKS_AT]->(c:Company)
        MATCH (p)-[:OWNS_COMPANY_SHARE]->(c)
        RETURN c.name as name, c.edrpou as code
        """
        return [{"type": "Conflict", "details": r} for r in tx.run(query, uuid=uuid)]

    @staticmethod
    def _check_shared_assets(tx, uuid: str):
        query = """
        MATCH (p:Person {uuid: $uuid})-[:OWNS_ASSET]->(a:Asset)<-[:OWNS_ASSET]-(other:Person)
        WHERE NOT (p)-[:FAMILY_MEMBER]-(other) AND p <> other
        RETURN other.full_name as name, a.address as addr
        """
        return [{"type": "Shared Asset", "details": r} for r in tx.run(query, uuid=uuid)]

    @staticmethod
    def _check_procurement_conflict(tx, uuid: str):
        query = """
        MATCH (p:Person {uuid: $uuid})-[:WORKS_AT|OWNS_COMPANY_SHARE|BENEFICIARY_OWNER]->(c:Company)
        MATCH (c)-[:WON_TENDER]->(org:Organization)
        MATCH (p)-[:WORKS_AT]->(org)
        RETURN c.name as company, org.name as organization,
               "Procurement Conflict: Company of declarant won tenders in declarant's institution" as risk_type
        """
        return [{"type": r["risk_type"], "details": dict(r)} for r in tx.run(query, uuid=uuid)]

    @staticmethod
    def _check_family_owned_companies(tx, uuid: str):
        query = """
        MATCH (p:Person {uuid: $uuid})-[:FAMILY_MEMBER]->(fam:Person)
        MATCH (fam)-[:OWNS_COMPANY_SHARE|BENEFICIARY_OWNER]->(c:Company)
        RETURN fam.full_name as relative, c.name as company,
               "Hidden Ownership: Family member owns business potentially linked to declarant" as risk_type
        """
        return [{"type": r["risk_type"], "details": dict(r)} for r in tx.run(query, uuid=uuid)]

    @staticmethod
    def _check_multiple_jobs(tx, uuid: str):
        query = """
        MATCH (p:Person {uuid: $uuid})-[:WORKS_AT]->(c:Company)
        WITH p, collect(c) as jobs
        WHERE size(jobs) > 1
        RETURN jobs, "Multiple Jobs: Potential violation of Art.25 (incompatible second job)" as risk_type
        """
        return [{"type": r["risk_type"], "details": dict(r)} for r in tx.run(query, uuid=uuid)]

    @staticmethod
    def _check_assets_vs_income(tx, uuid: str):
        query = """
        MATCH (p:Person {uuid: $uuid})
        OPTIONAL MATCH (p)-[:RECEIVED_INCOME]->(i:Income)
        OPTIONAL MATCH (p)-[:OWNS_ASSET]->(a:Asset)
        WITH p,
             sum(toInteger(i.amount)) as total_income,
             sum(toInteger(a.value)) as assets_value
        WHERE assets_value > total_income * 3   // коефіцієнт гнучкий
        RETURN total_income, assets_value,
               "Wealth Mismatch: Assets exceed income" as risk_type
        """
        return [{"type": r["risk_type"], "details": dict(r)} for r in tx.run(query, uuid=uuid)]

    @staticmethod
    def _check_gifts_from_subordinates(tx, uuid: str):
        query = """
        MATCH (boss:Person {uuid: $uuid})<-[:REPORTS_TO]-(sub:Person)
        MATCH (sub)-[inc:RECEIVED_INCOME]->(boss)
        WHERE toLower(inc.type) CONTAINS 'подар'
        RETURN sub.full_name as subordinate, inc.amount as amount,
               "Gift from subordinate: Prohibited gift relationship" as risk_type
        """
        return [{"type": r["risk_type"], "details": dict(r)} for r in tx.run(query, uuid=uuid)]

    @staticmethod
    def _check_state_enterprise_conflict(tx, uuid: str):
        query = """
        MATCH (p:Person {uuid: $uuid})-[:RECEIVED_INCOME]->(c:Company)
        MATCH (p)-[:INFLUENCES]->(c)  // Наприклад: куратор/регулятор
        RETURN c.name as company,
               "Influence Conflict: Income from company overseen by declarant" as risk_type
        """
        return [{"type": r["risk_type"], "details": dict(r)} for r in tx.run(query, uuid=uuid)]

    @staticmethod
    def _check_suspicious_loans(tx, uuid: str):
        query = """
        MATCH (p:Person {uuid: $uuid})<-[:GAVE_LOAN]-(lender:Person)
        WHERE NOT (p)-[:FAMILY_MEMBER]-(lender)
        RETURN lender.full_name as lender,
               "Suspicious Loan: Large loan from non-family person" as risk_type
        """
        return [{"type": r["risk_type"], "details": dict(r)} for r in tx.run(query, uuid=uuid)]

    @staticmethod
    def _check_minor_assets(tx, uuid: str):
        query = """
        MATCH (p:Person {uuid: $uuid})-[:FAMILY_MEMBER]->(child:Person)
        WHERE child.age < 18
        MATCH (child)-[:OWNS_ASSET]->(a:Asset)
        RETURN child.full_name as child, a.address as asset,
               "Minor Asset: Expensive assets owned by minor child" as risk_type
        """
        return [{"type": r["risk_type"], "details": dict(r)} for r in tx.run(query, uuid=uuid)]

    @staticmethod
    def _check_previous_ownership(tx, uuid: str):
        query = """
        MATCH (p:Person {uuid: $uuid})-[old:OWNED_COMPANY_SHARE]->(c:Company)
        MATCH (fam:Person)-[:FAMILY_MEMBER]->(p)
        MATCH (fam)-[:RECEIVED_INCOME]->(c)
        RETURN c.name as company, fam.full_name as relative,
               "Proxy Ownership: Family receives income from company previously owned by declarant" as risk_type
        """
        return [{"type": r["risk_type"], "details": dict(r)} for r in tx.run(query, uuid=uuid)]

    @staticmethod
    def _check_undeclared_use_of_property(tx, uuid: str):
        query = """
        MATCH (p:Person {uuid: $uuid})-[:USES_ASSET]->(a:Asset)
        WHERE NOT (p)-[:OWNS_ASSET]->(a)
        RETURN a.address as asset,
               "Undeclared Use: Asset used but not declared as owned or rented" as risk_type
        """
        return [{"type": r["risk_type"], "details": dict(r)} for r in tx.run(query, uuid=uuid)]

    @staticmethod
    def _check_large_family_income(tx, uuid: str):
        """
        Шукає випадки, коли член сім'ї отримує понад 1 000 000 одиниць доходу
        від компанії, де декларант НЕ працює.
        """
        query = """
            MATCH (p:Person {uuid: $uuid})-[:FAMILY_MEMBER]->(fam:Person)
            MATCH (c:Company)-[inc:RECEIVED_INCOME]->(fam)
            WHERE toInteger(inc.amount) > 1000000 
            AND NOT (p)-[:WORKS_AT]->(c)  // Виключаємо офіційну спільну роботу
            RETURN fam.full_name as relative, c.name as company, inc.amount as amount, "High Family Income Risk" as risk_type
            """
        return [{"type": r["risk_type"], "details": dict(r)} for r in tx.run(query, uuid=uuid)]

    def upsert_liability(self, uuid: str, props: dict):
        """Зберігає ноду з міткою :Liability"""
        with self.driver.session() as session:
            query = """
            MERGE (l:Liability {uuid: $uuid})
            ON CREATE SET l = $props
            ON MATCH SET l += $props
            """
            session.run(query, uuid=uuid, props=props)



