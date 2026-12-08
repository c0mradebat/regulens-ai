"""Knowledge graph. SQL rows are the tenant-scoped record with evidence; when NEO4J_URI is set they are
projected into Neo4j and traversals run there."""
import logging
from functools import lru_cache

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import GraphEntity, GraphRelation

log = logging.getLogger("regulens.graph")
NODE_TYPES = ["Company", "Facility", "Permit", "Agency", "Regulation", "ProcessUnit", "Product", "Pollutant",
              "GeographicRegion", "RegulatorySignal", "ComplianceEvent"]
REL_TYPES = ["OWNS", "OPERATES", "LOCATED_IN", "HAS_PERMIT", "REGULATED_BY", "PERMITS_ACTIVITY", "PRODUCES", "AFFECTED_BY",
             "AMENDS", "REFERENCES", "EXPERIENCED", "ASSOCIATED_WITH"]


@lru_cache
def neo4j_driver():
    s = get_settings()
    if not s.neo4j_uri:
        return None
    from neo4j import GraphDatabase

    d = GraphDatabase.driver(s.neo4j_uri, auth=(s.neo4j_user, s.neo4j_password))
    d.execute_query("CREATE CONSTRAINT regulens_entity IF NOT EXISTS FOR (n:Entity) REQUIRE n.id IS UNIQUE")
    return d


class GraphWriter:
    """Collects upserts inside the caller's transaction; `project()` mirrors to Neo4j after commit."""

    def __init__(self, db: Session, workspace_id: str):
        self.db, self.ws = db, workspace_id
        self.entities: dict[str, GraphEntity] = {}
        self.relations: dict[str, GraphRelation] = {}

    def entity(self, label: str, key: str | None, name: str | None = None, **props) -> GraphEntity | None:
        if not key:
            return None
        assert label in NODE_TYPES
        key = key[:300]
        e = self.db.scalar(select(GraphEntity).where(GraphEntity.workspace_id == self.ws, GraphEntity.label == label,
                                                    GraphEntity.key == key))
        if not e:
            e = GraphEntity(workspace_id=self.ws, label=label, key=key, name=(name or key)[:500], props={})
            self.db.add(e)
        e.props = {**e.props, **{k: v for k, v in props.items() if v is not None}}
        self.db.flush()
        self.entities[e.id] = e
        return e

    def relate(self, src, rel: str, dst, evidence: dict | None = None):
        if not src or not dst:
            return
        assert rel in REL_TYPES
        r = self.db.scalar(select(GraphRelation).where(GraphRelation.source_id == src.id, GraphRelation.target_id == dst.id,
                                                      GraphRelation.type == rel))
        if not r:
            r = GraphRelation(workspace_id=self.ws, source_id=src.id, target_id=dst.id, type=rel, evidence=[])
            self.db.add(r)
        if evidence and evidence not in r.evidence:
            r.evidence = [*r.evidence, evidence][-10:]
        self.db.flush()
        self.relations[r.id] = r

    def project(self):
        d = neo4j_driver()
        if not d:
            return "sql"
        # Labels and relationship types come from the fixed allowlists asserted above.
        for e in self.entities.values():
            d.execute_query(f"MERGE (n:Entity {{id:$id}}) SET n:{e.label}, n.workspace_id=$ws, n.name=$name",
                            id=e.id, ws=self.ws, name=e.name)
        for r in self.relations.values():
            d.execute_query(f"MATCH (a:Entity {{id:$a}}),(b:Entity {{id:$b}}) MERGE (a)-[x:{r.type} {{id:$id}}]->(b)",
                            a=r.source_id, b=r.target_id, id=r.id)
        return "neo4j"


def remove_document(db: Session, ws: str, document_id: str) -> list[str]:
    """Drop what only this document supports: its evidence, unsupported relations, then orphaned entities."""
    for r in db.scalars(select(GraphRelation).where(GraphRelation.workspace_id == ws)):
        kept = [e for e in r.evidence if e["document_id"] != document_id]
        if len(kept) != len(r.evidence):
            if kept:
                r.evidence = kept
            else:
                db.delete(r)
    db.flush()
    linked = {x for pair in db.execute(select(GraphRelation.source_id, GraphRelation.target_id).where(GraphRelation.workspace_id == ws)) for x in pair}
    gone = []
    for e in db.scalars(select(GraphEntity).where(GraphEntity.workspace_id == ws)):
        own = e.props.get("document_id") == document_id
        if e.id not in linked or (own and "signal_id" in e.props):
            gone.append(e.id)
            db.delete(e)
        elif own:
            e.props = {k: v for k, v in e.props.items() if k != "document_id"}
    db.flush()
    return gone


def project_removal(ids: list[str]):
    d = neo4j_driver()
    if d and ids:
        d.execute_query("MATCH (n:Entity) WHERE n.id IN $ids DETACH DELETE n", ids=ids)


def _payload(db: Session, ws: str, ids: set[str], rel_types: list[str] | None = None) -> dict:
    ents = db.scalars(select(GraphEntity).where(GraphEntity.workspace_id == ws, GraphEntity.id.in_(ids))).all()
    q = select(GraphRelation).where(GraphRelation.workspace_id == ws, GraphRelation.source_id.in_(ids),
                                    GraphRelation.target_id.in_(ids))
    if rel_types:
        q = q.where(GraphRelation.type.in_(rel_types))
    return {"nodes": [{"id": e.id, "label": e.label, "name": e.name, "props": e.props} for e in ents],
            "edges": [{"id": r.id, "source": r.source_id, "target": r.target_id, "type": r.type, "evidence": r.evidence}
                      for r in db.scalars(q)]}


def search(db: Session, ws: str, q: str = "", labels: list[str] | None = None, limit: int = 200) -> dict:
    stmt = select(GraphEntity.id).where(GraphEntity.workspace_id == ws)
    if q:
        stmt = stmt.where(GraphEntity.name.ilike(f"%{q}%"))
    if labels:
        stmt = stmt.where(GraphEntity.label.in_(labels))
    return _payload(db, ws, set(db.scalars(stmt.order_by(GraphEntity.created_at).limit(limit))))


def neighbors(db: Session, ws: str, entity_id: str, depth: int = 1, rel_types: list[str] | None = None) -> dict:
    d = neo4j_driver()
    if d:
        try:
            types = [t for t in rel_types or [] if t in REL_TYPES]
            pattern = ":" + "|".join(types) if types else ""
            recs, _, _ = d.execute_query(
                f"MATCH (n:Entity {{id:$id, workspace_id:$ws}}) OPTIONAL MATCH (n)-[{pattern}*1..{int(depth)}]-(m:Entity {{workspace_id:$ws}}) "
                "RETURN n.id AS n, collect(DISTINCT m.id)[..200] AS ms", id=entity_id, ws=ws)
            if recs:
                return _payload(db, ws, {recs[0]["n"], *recs[0]["ms"]}, rel_types) | {"backend": "neo4j"}
        except Exception as e:
            log.warning("Neo4j traversal failed, using SQL: %s", e)
    ids = frontier = {entity_id}
    for _ in range(depth):
        q = select(GraphRelation).where(GraphRelation.workspace_id == ws,
                                        or_(GraphRelation.source_id.in_(frontier), GraphRelation.target_id.in_(frontier)))
        if rel_types:
            q = q.where(GraphRelation.type.in_(rel_types))
        frontier = {x for r in db.scalars(q) for x in (r.source_id, r.target_id)} - ids
        ids = ids | frontier
        if not frontier or len(ids) > 200:
            break
    return _payload(db, ws, ids, rel_types) | {"backend": "sql"}
