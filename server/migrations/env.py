from alembic import context

from server.database import Base, connect
from server.settings import Settings

engine = connect(Settings().database_url).kw["bind"]
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
