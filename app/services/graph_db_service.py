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
        """Декларант має частку в компанії (ризик порушення ст. 25 про сумісництво)."""
        query = """
        MATCH (p:Person {uuid: $uuid})
        MATCH (p)-[r:OWNS_COMPANY_SHARE]->(c:Company)
        RETURN c.name as company_name, r.percent as percent, "Business Ownership: Public official owns company" as risk_type
        """
        return [{"type": r["risk_type"], "details": dict(r)} for r in tx.run(query, uuid=uuid)]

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