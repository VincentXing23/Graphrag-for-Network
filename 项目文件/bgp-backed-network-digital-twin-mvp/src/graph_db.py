"""Neo4j helpers for the GraphRAG demo."""

from __future__ import annotations

import re
from typing import Any

from .config import get_settings

try:
    from neo4j import GraphDatabase
except ModuleNotFoundError:  # pragma: no cover - optional dependency
    GraphDatabase = None


_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _validate_identifier(value: str) -> str:
    if not _IDENTIFIER_RE.match(value):
        raise ValueError(f"Invalid Cypher identifier: {value}")
    return value


class Neo4jClient:
    """Small wrapper around the Neo4j driver with graceful local fallback."""

    def __init__(
        self,
        uri: str | None = None,
        username: str | None = None,
        password: str | None = None,
        database: str | None = None,
    ) -> None:
        settings = get_settings()
        self.uri = uri or settings.neo4j_uri
        self.username = username or settings.neo4j_username
        self.password = password or settings.neo4j_password
        self.database = database or settings.neo4j_database
        self.driver = None
        self.available = False

    def connect(self) -> "Neo4jClient":
        if GraphDatabase is None:
            self.available = False
            return self
        self.driver = GraphDatabase.driver(self.uri, auth=(self.username, self.password))
        try:
            self.driver.verify_connectivity()
            self.available = True
        except Exception:
            self.available = False
        return self

    def close(self) -> None:
        if self.driver is not None:
            self.driver.close()
            self.driver = None
        self.available = False

    def run_query(self, query: str, parameters: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        if not self.driver or not self.available:
            raise RuntimeError("Neo4j is not connected")
        with self.driver.session(database=self.database) as session:
            result = session.run(query, parameters or {})
            return [record.data() for record in result]

    def ensure_schema(self) -> None:
        if not self.available:
            return
        statements = [
            "CREATE CONSTRAINT snapshot_id_unique IF NOT EXISTS FOR (n:Snapshot) REQUIRE n.id IS UNIQUE",
            "CREATE CONSTRAINT device_id_unique IF NOT EXISTS FOR (n:Device) REQUIRE n.id IS UNIQUE",
            "CREATE CONSTRAINT interface_id_unique IF NOT EXISTS FOR (n:Interface) REQUIRE n.id IS UNIQUE",
            "CREATE CONSTRAINT link_id_unique IF NOT EXISTS FOR (n:Link) REQUIRE n.id IS UNIQUE",
            "CREATE CONSTRAINT bgp_session_id_unique IF NOT EXISTS FOR (n:BgpSession) REQUIRE n.id IS UNIQUE",
            "CREATE CONSTRAINT prefix_cidr_unique IF NOT EXISTS FOR (n:Prefix) REQUIRE n.cidr IS UNIQUE",
            "CREATE CONSTRAINT route_observation_id_unique IF NOT EXISTS FOR (n:RouteObservation) REQUIRE n.id IS UNIQUE",
            "CREATE CONSTRAINT event_id_unique IF NOT EXISTS FOR (n:Event) REQUIRE n.id IS UNIQUE",
            "CREATE CONSTRAINT document_chunk_id_unique IF NOT EXISTS FOR (n:DocumentChunk) REQUIRE n.id IS UNIQUE",
            "CREATE CONSTRAINT explanation_id_unique IF NOT EXISTS FOR (n:Explanation) REQUIRE n.id IS UNIQUE",
        ]
        for statement in statements:
            self.run_query(statement)

    def upsert_nodes(self, label: str, rows: list[dict[str, Any]], key_field: str = "id") -> None:
        if not self.available or not rows:
            return
        safe_label = _validate_identifier(label)
        safe_key = _validate_identifier(key_field)
        query = (
            f"UNWIND $rows AS row "
            f"MERGE (n:{safe_label} {{{safe_key}: row.{safe_key}}}) "
            "SET n += row.properties"
        )
        self.run_query(query, {"rows": rows})

    def upsert_relationships(
        self,
        relationship_type: str,
        rows: list[dict[str, Any]],
        start_label: str,
        end_label: str,
        start_key: str = "id",
        end_key: str = "id",
    ) -> None:
        if not self.available or not rows:
            return
        safe_rel = _validate_identifier(relationship_type)
        safe_start = _validate_identifier(start_label)
        safe_end = _validate_identifier(end_label)
        safe_start_key = _validate_identifier(start_key)
        safe_end_key = _validate_identifier(end_key)
        has_snapshot_key = all(row.get("properties", {}).get("snapshot_id") is not None for row in rows)
        relationship_merge = (
            f"MERGE (a)-[r:{safe_rel} {{snapshot_id: row.properties.snapshot_id}}]->(b) "
            if has_snapshot_key
            else f"MERGE (a)-[r:{safe_rel}]->(b) "
        )
        query = (
            "UNWIND $rows AS row "
            f"MATCH (a:{safe_start} {{{safe_start_key}: row.start}}) "
            f"MATCH (b:{safe_end} {{{safe_end_key}: row.end}}) "
            f"{relationship_merge}"
            "SET r += row.properties"
        )
        self.run_query(query, {"rows": rows})
