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

## Ingestion (filings → database)

Reads `../data/downloads/manifest.json` and the downloaded filings. Safe to re-run: each filing is matched by its accession number and updated, never duplicated.

```bash
uv run --group ingest python -m ingest.run              # all 25 filings
uv run --group ingest python -m ingest.run --only AAPL  # one company
uv run --group ingest python -m ingest.run --dry-run    # convert + chunk, write nothing
uv run --group ingest python -m ingest.run --preview    # also write each filing's chunks to ../data/preview/ (gitignored)
```

A real run (without `--dry-run`) embeds every chunk with OpenAI and replaces each filing's `source_documents` row and its `document_chunks` in one transaction. A full run costs ≈ $0.04, and `--only AAPL` ≈ $0.005. It stops at the first error. Filings finished before the error stay saved, so just run it again.

## Search

How a question becomes cited passages (and what's built vs. planned): [app/retrieval/README.md](app/retrieval/README.md).

```bash
uv run python -m evals.search "How did AWS sales change?" --ticker AMZN --year 2023   # try one question (1 OpenAI embedding)
uv run --group ingest python -m evals.check_questions                                 # re-check the test questions' answers against the filings
uv run python -m evals.ask "How did AWS sales change in 2023?"                        # ask the assistant one question (≈ $0.001, gpt-6-luna)
```

## Dependencies

```bash
uv add <package>                  # runtime dep (justify it in the commit, see ../AGENTS.md)
uv add --dev <package>            # dev-only dep
uv add --group ingest <package>   # ingestion-only dep (never installed on the deployed backend)
```

## Check

```bash
uv run ruff check .
uv run ruff format .
uv run --group ingest pytest      # all tests (the ingestion tests need the ingest group)
uv run --group ingest pytest -m "not integration"   # only the fast ones: no database, no network
```

## Layout

- `app/main.py`: app, CORS and routes
- `app/config.py`: all settings, loaded from `.env`
- `app/database/models/`: one file per table (source of truth for the schema). A new model must be imported in `models/__init__.py`, or Alembic won't see it.
- `alembic/versions/`: reviewed migration files
- `ingest/`: one-off ingestion scripts (not part of the deployed app); tests in `tests/ingest/`. How it works: [ingest/README.md](ingest/README.md)

More: [conventions](AGENTS.md) · [full setup guide](../docs/guides/backend-setup.md)
