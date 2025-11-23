from neo4j import GraphDatabase
from app.core.config import settings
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
        with self.driver.session() as session:
            query = """
            MERGE (p:Person {uuid: $uuid})
            ON CREATE SET p = $props
            ON MATCH SET p += $props
            """
            session.run(query, uuid=uuid, props=all_props)

    def upsert_company(self, edrpou: str, props: dict):
        with self.driver.session() as session:
            query = """
            MERGE (c:Company {edrpou: $edrpou})
            ON CREATE SET c = $props
            ON MATCH SET c += $props
            """
            session.run(query, edrpou=edrpou, props=props)

    def upsert_asset(self, uuid: str, props: dict):
        with self.driver.session() as session:
            query = """
            MERGE (a:Asset {uuid: $uuid})
            ON CREATE SET a = $props
            ON MATCH SET a += $props
            """
            session.run(query, uuid=uuid, props=props)

    def upsert_liability(self, uuid: str, props: dict):
        with self.driver.session() as session:
            query = """
            MERGE (l:Liability {uuid: $uuid})
            ON CREATE SET l = $props
            ON MATCH SET l += $props
            """
            session.run(query, uuid=uuid, props=props)

    def create_relationship_by_uuid(self, rel_type: str, from_uuid: str, to_uuid: str, props: dict):
        with self.driver.session() as session:
            # Шукаємо по UUID або EDRPOU (для компаній)
            query = f"""
            MATCH (a), (b) 
            WHERE (a.uuid = $from_id OR a.edrpou = $from_id) 
            AND (b.uuid = $to_id OR b.edrpou = $to_id) 
            MERGE (a)-[r:`{rel_type}`]->(b) 
            ON CREATE SET r += $props
            """
            session.run(query, from_id=from_uuid, to_id=to_uuid, props=props)

    def analyze_risks(self, declarant_uuid: str) -> List[Dict[str, Any]]:
        with self.driver.session() as session:
            risks = []
            # 1. Прямий конфлікт
            risks.extend(session.execute_read(self._check_self_interest, declarant_uuid))
            # 2. Незаконне сумісництво
            risks.extend(session.execute_read(self._check_business_ownership, declarant_uuid))
            # 3. NGO ризики
            risks.extend(session.execute_read(self._check_ngo_risk, declarant_uuid))
            # 4. Сімейний конфлікт
            risks.extend(session.execute_read(self._check_family_conflict, declarant_uuid))
            # 5. Підозрілі подарунки
            risks.extend(session.execute_read(self._check_suspicious_gifts, declarant_uuid))
            # 6. Великі доходи сім'ї
            risks.extend(session.execute_read(self._check_large_family_income, declarant_uuid))
            return risks

    # --- RISK QUERIES (Без змін) ---
    @staticmethod
    def _check_self_interest(tx, uuid: str):
        query = """
        MATCH (p:Person {uuid: $uuid})
        MATCH (p)-[:WORKS_AT|RECEIVED_INCOME]->(c:Company)
        MATCH (p)-[:OWNS_COMPANY_SHARE|BENEFICIARY_OWNER]->(c)
        RETURN c.name as company_name, c.edrpou as company_code, "Self-Interest: Working in/Income from own company" as risk_type
        """
        return [{"type": r["risk_type"], "details": dict(r)} for r in tx.run(query, uuid=uuid)]

    @staticmethod
    def _check_business_ownership(tx, uuid: str):
        query = """
            MATCH (p:Person {uuid: $uuid})
            MATCH (p)-[r:OWNS_COMPANY_SHARE]->(c:Company)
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
        query = """
            MATCH (p:Person {uuid: $uuid})
            MATCH (p)-[r:OWNS_COMPANY_SHARE|IS_MEMBER_OF]->(c:Company)
            WHERE (
                toLower(c.name) CONTAINS 'благодійн' OR 
                toLower(c.name) CONTAINS 'фонд' OR 
                toLower(c.name) CONTAINS 'громадськ' OR
                toLower(c.legal_form) CONTAINS 'благодійн'
            )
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
        query = """
        MATCH (p:Person {uuid: $uuid})-[:FAMILY_MEMBER]->(fam:Person)
        MATCH (fam)-[inc:RECEIVED_INCOME]->(c:Company)
        WHERE (p)-[:WORKS_AT|OWNS_COMPANY_SHARE|BENEFICIARY_OWNER]->(c)
        RETURN fam.full_name as family_member, c.name as company, "Family Conflict: Relative gets income from Declarant's company" as risk_type
        """
        return [{"type": r["risk_type"], "details": dict(r)} for r in tx.run(query, uuid=uuid)]

    @staticmethod
    def _check_suspicious_gifts(tx, uuid: str):
        query = """
            MATCH (p:Person {uuid: $uuid})
            MATCH (sender:Person)-[inc:RECEIVED_INCOME]->(p)
            WHERE NOT (p)-[:FAMILY_MEMBER]-(sender) 
            AND toLower(inc.type) CONTAINS 'подарунок'
            RETURN sender.full_name as sender_name, inc.amount as amount, "Suspicious Gift" as risk_type
            """
        return [{"type": r["risk_type"], "details": dict(r)} for r in tx.run(query, uuid=uuid)]

    @staticmethod
    def _check_large_family_income(tx, uuid: str):
        query = """
            MATCH (p:Person {uuid: $uuid})-[:FAMILY_MEMBER]->(fam:Person)
            MATCH (c:Company)-[inc:RECEIVED_INCOME]->(fam)
            WHERE toInteger(inc.amount) > 1000000 
            AND NOT (p)-[:WORKS_AT]->(c)
            RETURN fam.full_name as relative, c.name as company, inc.amount as amount, "High Family Income Risk" as risk_type
            """
        return [{"type": r["risk_type"], "details": dict(r)} for r in tx.run(query, uuid=uuid)]

    # --- GRAPH VISUALIZATION ---
    def get_whole_graph(self, limit: int = 500) -> Dict[str, Any]:
        """
        Отримує візуалізацію бази даних.
        Повертає ноди та зв'язки у форматі, сумісному з frontend parser.
        """
        with self.driver.session() as session:
            # Беремо тільки ті ноди, у яких є UUID (наші)
            query = """
            MATCH (n)-[r]->(m)
            WHERE n.uuid IS NOT NULL AND m.uuid IS NOT NULL
            RETURN n, r, m
            LIMIT $limit
            """
            result = session.run(query, limit=limit)

            nodes_map = {}
            relationships = []

            for record in result:
                n_node = record["n"]
                m_node = record["m"]
                rel = record["r"]

                # Функція для очищення та форматування ноди
                def process_node(node):
                    props = dict(node)
                    # Видаляємо системні хеші, щоб не смітити в JSON
                    for secret in ["search_key", "family_hashes", "region_hash", "nazk_id_hash", "tax_hash",
                                   "birthday_hash"]:
                        props.pop(secret, None)

                    node_uuid = props.get("uuid")
                    # Якщо раптом немає UUID (старі дані), беремо element_id, але це fallback
                    identity = node_uuid if node_uuid else str(node.element_id)

                    return identity, {
                        "type": list(node.labels)[0] if node.labels else "Unknown",
                        "properties": props,
                        "identity": identity
                    }

                n_id, n_data = process_node(n_node)
                m_id, m_data = process_node(m_node)

                if n_id not in nodes_map: nodes_map[n_id] = n_data
                if m_id not in nodes_map: nodes_map[m_id] = m_data

                relationships.append({
                    "from_key": n_id,
                    "to_key": m_id,
                    "type": rel.type,
                    "properties": dict(rel)
                })

            return {
                "nodes": list(nodes_map.values()),
                "relationships": relationships
            }

    def find_candidates_by_names(self, search_key: str) -> List[Dict[str, Any]]:
        with self.driver.session() as session:
            # ВИПРАВЛЕНИЙ ЗАПИТ: Беремо хеші для порівняння
            query = """
            MATCH (p:Person {search_key: $search_key})

            // Отримуємо коди компаній, де працює (вони не шифровані)
            OPTIONAL MATCH (p)-[:WORKS_AT]->(company:Company)

            RETURN 
                p.uuid as uuid,
                p.region_hash as region_hash,    // <--- БЕРЕМО ХЕШ
                p.family_hashes as family_hashes, // <--- БЕРЕМО СПИСОК ХЕШІВ
                collect(DISTINCT company.edrpou) as work_edrpous
            """
            results = session.run(query, search_key=search_key)
            return [dict(r) for r in results]