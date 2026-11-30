# Database models (SQLAlchemy ORM models)

- **Category:** Backend / databases
- **Learned while:** writing the database models for Document Copilot (FastAPI, SQLAlchemy 2.x, Alembic, Supabase Postgres), first in one `models.py`, then split into a `models/` package with one file per table
- **Date:** 2026-11-30
- **Related:** [sqlalchemy-and-alembic.md](sqlalchemy-and-alembic.md)

## The problem

The database stores data in **tables** (rows and columns). Python code works with **classes and objects**. Something has to describe, in Python, what each table looks like: its name, its columns, their types, and which ones are required.

A **model** is that description: **one Python class = one database table.**

## The mapping

| Python (model) | Database (table) |
|---|---|
| the class | a table |
| `__tablename__ = "source_documents"` | the table's name |
| an attribute, e.g. `ticker` | a column |
| `Mapped[str]` | a text column that is **required** (`NOT NULL`) |
| `Mapped[str \| None]` | a text column that **may be empty** (`NULL` allowed) |
| `Mapped[int]`, `Mapped[date]` | integer / date columns |
| `mapped_column(primary_key=True)` | the row's unique ID |
| `mapped_column(unique=True)` | no two rows may have the same value |
| `ForeignKey("source_documents.id")` | this column must point at an existing row in another table |
| `server_default=func.now()` | the **database** fills the value in when a row is inserted |

## Example

```python
class SourceDocument(Base):
    __tablename__ = "source_documents"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    ticker: Mapped[str]
    accession_number: Mapped[str] = mapped_column(unique=True)
    filing_date: Mapped[date]
```

describes roughly this table (the exact SQL appears in the generated migration):

```sql
CREATE TABLE source_documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ticker VARCHAR NOT NULL,
    accession_number VARCHAR NOT NULL UNIQUE,
    filing_date DATE NOT NULL
);
```

## Important: a model does not create anything by itself

Writing the class changes **nothing** in the database. The table is created only when a migration runs (`alembic upgrade head`).

## Why use models (what they're for)

1. **Blueprint for migrations:** Alembic's autogenerate compares the models with the real database and drafts a migration for the differences. Without models, you write every `CREATE TABLE` / `ALTER TABLE` by hand. That's possible, just more work.
2. **One readable source of truth:** the table structure lives in code, in git, reviewed like any other change.
3. **Working with rows as Python objects (optional):** SQLAlchemy can insert and query rows using these classes, e.g. `SourceDocument(ticker="AAPL", ...)`, instead of writing SQL strings.

## `Base` / `DeclarativeBase`

```python
class Base(DeclarativeBase):
    pass
```

Every model inherits from `Base`. `Base.metadata` collects all the tables, and Alembic reads it (`target_metadata = Base.metadata` in `alembic/env.py`).

## One file per model (a `models/` package)

**The problem:** with six models in one `models.py`, the file is long and hard to read. Splitting it into one file per class makes each table easy to find.

**The layout:**

```
app/database/models/
├── __init__.py          ← imports every model
├── base.py              ← Base, the parent class all models share
├── source_document.py   ← SourceDocument
├── document_chunk.py    ← DocumentChunk
├── user_profile.py      ← UserProfile
├── chat_thread.py       ← ChatThread
├── chat_message.py      ← ChatMessage
└── message_citation.py  ← MessageCitation
```

`Base` gets its own file because every model file imports it. If it lived inside one of the model files, the other model files would all have to import from that model's file, which is confusing.

### The one rule: every model must be imported in `__init__.py`

How it works, in order:

1. Alembic's `env.py` runs `from app.database.models import Base`.
2. Importing a package (a folder with an `__init__.py`) runs that `__init__.py` first.
3. Our `__init__.py` imports each model file, for example `from app.database.models.chat_thread import ChatThread`.
4. Importing a model file runs its `class ChatThread(Base): ...` statement. **That is the moment the table is added to `Base.metadata`.**
5. Alembic compares `Base.metadata` with the real database.

So a model file that nobody imports never runs its `class` statement, its table is never added to `Base.metadata`, and Alembic doesn't know it exists. Autogenerate would then produce no migration for it, with no error.

```python
# app/database/models/__init__.py
from app.database.models.base import Base
from app.database.models.chat_message import ChatMessage
from app.database.models.chat_thread import ChatThread
# ... one line per model

__all__ = ["Base", "ChatMessage", "ChatThread", ...]
```

`__all__` lists the names the package offers to other code. It also tells linters such as ruff that these imports are used on purpose, so they aren't flagged as unused.

### Checking that a split changed nothing

Moving classes between files should not change the schema. To confirm:

```bash
uv run alembic check
```

It compares the models with the database. "No new upgrade operations detected" means Alembic sees exactly the same tables as before, so no new migration is needed.

## Gotchas

- Some database features can't be expressed (or detected) through models alone, e.g. enabling Postgres extensions or row-level security. Those go into the migration by hand.
- `server_default` (database fills the value) is different from `default` (Python fills the value). `server_default` also works when rows are inserted by other tools.
- Changing a model without generating and applying a migration leaves the code and database out of sync.
- A new model file that isn't imported in `models/__init__.py` is silently ignored by Alembic (see "One file per model" above).
- Foreign keys are written as strings, e.g. `ForeignKey("chat_threads.id")`. That's why a model file doesn't need to import the model it points to: SQLAlchemy resolves the string from `Base.metadata` later, once all models are registered.

## Not needed yet (go deeper later)

- `relationship()` (navigating from a document to its chunks in Python).
- Sessions: how SQLAlchemy actually inserts and queries rows.
- Naming conventions for constraints and indexes.

## Sources

- SQLAlchemy ORM quick start: https://docs.sqlalchemy.org/en/20/orm/quickstart.html
- Declarative table configuration (`Mapped`, `mapped_column`): https://docs.sqlalchemy.org/en/20/orm/declarative_tables.html
- Python packages and `__init__.py`: https://docs.python.org/3/tutorial/modules.html#packages
- Alembic autogenerate (what it can and can't detect, and why models must be imported for `target_metadata`): https://alembic.sqlalchemy.org/en/latest/autogenerate.html
- `alembic check`: https://alembic.sqlalchemy.org/en/latest/autogenerate.html#running-alembic-check-to-test-for-new-upgrade-operations
