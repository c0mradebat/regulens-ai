from typing import Annotated

from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import current_user, require
from app.models import User

DB = Annotated[Session, Depends(get_db)]
Viewer = Annotated[User, Depends(current_user)]
Analyst = Annotated[User, Depends(require("analyst"))]
Admin = Annotated[User, Depends(require("admin"))]


def owned(db: Session, model, id_: str, user: User):
    """Load a tenant-owned row. Another tenant's row is indistinguishable from a missing one."""
    row = db.get(model, id_)
    if row is None or row.workspace_id != user.workspace_id:
        raise HTTPException(404, f"{model.__name__} not found")
    return row
