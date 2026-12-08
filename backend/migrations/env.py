from alembic import context

import app.models  # noqa: F401
from app.core.db import Base, UTCDateTime, engine


def render_item(type_, obj, _):
    if type_ == "type" and isinstance(obj, UTCDateTime):
        return "sa.DateTime(timezone=True)"
    return False


with engine.connect() as conn:
    context.configure(connection=conn, target_metadata=Base.metadata, render_as_batch=conn.dialect.name == "sqlite", render_item=render_item)
    with context.begin_transaction():
        context.run_migrations()
