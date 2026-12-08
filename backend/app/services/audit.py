from sqlalchemy.orm import Session

from app.models import AuditEvent, User


def audit(db: Session, user: User, action: str, entity_type: str, entity_id: str | None = None, **detail):
    db.add(AuditEvent(workspace_id=user.workspace_id, user_id=user.id, action=action,
                      entity_type=entity_type, entity_id=entity_id, detail=detail))
