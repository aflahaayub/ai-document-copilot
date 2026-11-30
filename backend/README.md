# Backend

FastAPI service for Document Copilot. Run every command below from `backend/`.

## Setup

```bash
uv sync                  # install deps + the local `app` package
cp .env.example .env     # then fill in the values
```

The app won't start if a variable in `.env` is missing.

## Run

```bash
uv run uvicorn app.main:app --reload
```

On Windows, keep `--reload`: without it, uvicorn uses an event loop that psycopg can't run async on, and every request that touches the database fails.

- Health check: http://localhost:8000/health
- Interactive API docs: http://localhost:8000/docs

## Database migrations

```bash
uv run alembic upgrade head                             # apply all migrations
uv run alembic revision --autogenerate -m "<change>"    # after editing app/database/models/
uv run alembic upgrade head --sql                       # preview the SQL without running it
uv run alembic current                                  # which migration the database is on
```

Always read a generated migration before applying it. Autogenerate misses imports for pgvector types, extensions and row-level security, so those are added by hand.

`DATABASE_URL` must be the direct or **session** pooler connection (port 5432), never the transaction pooler (6543).

## Dependencies

```bash
uv add <package>         # runtime dep (justify it in the commit, see ../AGENTS.md)
uv add --dev <package>   # dev-only dep
```

## Check

```bash
uv run ruff check .
uv run ruff format .
uv run pytest
```

## Layout

- `app/main.py`: app, CORS and routes
- `app/config.py`: all settings, loaded from `.env`
- `app/database/models/`: one file per table (source of truth for the schema). A new model must be imported in `models/__init__.py`, or Alembic won't see it.
- `alembic/versions/`: reviewed migration files

More: [conventions](AGENTS.md) · [full setup guide](../docs/guides/backend-setup.md)
