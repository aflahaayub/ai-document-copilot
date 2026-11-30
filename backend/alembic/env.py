from logging.config import fileConfig

from sqlalchemy import create_engine, pool
from sqlalchemy.engine import make_url

from alembic import context
from app.config import settings
from app.database.models import Base

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Autogenerate compares these models against the real database.
target_metadata = Base.metadata

# DATABASE_URL is a plain postgresql:// URL; point SQLAlchemy at the installed psycopg (v3) driver.
DATABASE_URL = make_url(settings.database_url.get_secret_value()).set(
    drivername="postgresql+psycopg"
)


def include_object(obj, name, type_, reflected, compare_to) -> bool:
    # Supabase manages the `auth` schema; models only reference it, so Alembic must never touch it.
    return getattr(obj, "schema", None) != "auth"


def run_migrations_offline() -> None:
    """Print the SQL instead of running it (`alembic upgrade head --sql`)."""
    context.configure(
        url=DATABASE_URL,
        target_metadata=target_metadata,
        include_object=include_object,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(DATABASE_URL, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_object=include_object,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
