# Plan: step 6, Part B: the `user_profiles` row

Status: **built 2026-11-30 with all 3 recommendations** (backend upsert, async SQLAlchemy, inside `get_current_user`). Still to do: the checkpoint test with your real token.
Follows [Part A + C](step-6-get-current-user.md) (`get_current_user` and `GET /me`, already built).

## The problem

Two tables hold "users", and only one of them fills itself:

| Table | Who creates the row |
|---|---|
| `auth.users` | **Supabase**, when you created your user in the dashboard |
| `user_profiles` (ours) | **nobody yet** |

That matters because the chat tables point at **our** table: `chat_threads.user_id` is a foreign key to `user_profiles.id`. Postgres refuses to save a chat thread for a user who has no `user_profiles` row. So before any chat is saved, the row must exist.

The todo's plan: **on every verified request, make sure the row exists.** The first request creates it; every later request finds it and does nothing.

## Words you need for this step

| Word | Meaning here |
|---|---|
| **Engine** | SQLAlchemy's object that knows how to reach the database (the URL, the driver). Created **once**, at startup. |
| **Connection pool** | The engine keeps a few database connections open and reuses them, because opening a new one is slow (it's a network handshake + login). SQLAlchemy's defaults: 5 kept open, up to 10 extra when busy ([docs](https://docs.sqlalchemy.org/en/20/core/pooling.html)). |
| **Session** | One "unit of work" with the database: you run statements, then `commit()` to save them. Created **per request**, borrowing a connection from the pool. |
| **Upsert** | "Insert this row, unless it already exists." In Postgres: `INSERT … ON CONFLICT DO NOTHING`. One statement, safe to run every time. |

You already know **dependency** and **lifespan** from Part A. Part B reuses both.

## What happens on each request (the order)

1. A request with a token arrives at `/me`.
2. `get_current_user` verifies the token with Supabase (Part A, unchanged). Invalid → 401, and **the database is never touched**.
3. *(new)* FastAPI also gives `get_current_user` a **database session** (a new dependency, `get_db_session`).
4. *(new)* `get_current_user` runs one statement:

   ```sql
   INSERT INTO user_profiles (id, email) VALUES (<user id>, <email>)
   ON CONFLICT (id) DO NOTHING;
   ```

   - First request ever for this user → the row is inserted.
   - Every later request → the row exists, nothing happens.
5. *(new)* `commit()` saves it.
6. `get_current_user` returns `CurrentUser` as before; the route runs.
7. After the response, the session closes and its connection goes back to the pool.

Why the insert is allowed even though `user_profiles` has RLS on with no policies: the backend connects as the `postgres` role, which **owns** the table (it ran the migration that created it). Postgres doesn't apply RLS to a table's owner unless the table is set to `FORCE ROW LEVEL SECURITY` ([Postgres docs: Row Security Policies](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)). Browser requests with the anon key are still blocked.

## What gets built, in order

1. **Add the async extra to SQLAlchemy:** `uv add "sqlalchemy[asyncio]==2.1.9"`.
   - This installs **one new package, `greenlet`**. SQLAlchemy's async mode requires it (checked: SQLAlchemy 2.1.9's metadata says `Requires-Dist: greenlet>=1; extra == "asyncio"`; it is not installed today).
   - Commit message answers for the dependency policy: (1) SQLAlchemy can't run async without it, and there is no way to write it ourselves; (2) used on every database call; (3) a single package, no dependencies of its own, maintained by the Python greenlet project and required by SQLAlchemy itself.
2. **`app/database/session.py`** (new, ~25 lines):
   - `database_url()`: the `DATABASE_URL` from settings, pointed at the psycopg driver. `alembic/env.py` already builds this exact URL; it would import it from here instead, so there's one copy.
   - `create_db_engine()`: the async engine.
   - `get_db_session`: the dependency that hands each request a session and closes it afterwards.
3. **`app/main.py` lifespan:** create the engine at startup and keep it on `app.state` (like the Supabase client), and **dispose of it at shutdown** (the code after `yield`, which closes the pooled connections cleanly).
4. **`app/database/user_profiles.py`** (new, ~10 lines): `ensure_user_profile(session, user)`, the upsert above, written with SQLAlchemy's Postgres `insert(...).on_conflict_do_nothing(...)`.
5. **`app/auth/dependencies.py`:** `get_current_user` takes the session, calls `ensure_user_profile`, commits.

No new settings: it reuses `DATABASE_URL` (the session pooler, port 5432), same as Alembic.

**Checkpoint, test:**

| Test | Expected |
|---|---|
| `/me` with no token | still `401`, and no database query |
| `/me` with your real token | `200`, and **one** row appears in Table Editor → `user_profiles` with your id + email |
| `/me` again | `200`, still **one** row |
| Delete the row in Table Editor, call `/me` | the row comes back |

That last line finishes step 7's "a `user_profiles` row exists in Supabase" early.

## ⚠️ Windows gotcha: run with `--reload` locally

Checked in our installed packages:

- **psycopg** (our database driver) **refuses** to run async on Windows' default event loop: it raises *"Psycopg cannot use the 'ProactorEventLoop' to run in async mode"* (`psycopg/connection_async.py`).
- **uvicorn** on Windows picks that loop **unless** it runs in a subprocess, which it does when `--reload` is on (`uvicorn/loops/asyncio.py` and `config.py`: `use_subprocess = reload or workers > 1`).

So:

| How you start it | Works? |
|---|---|
| `uv run uvicorn app.main:app --reload` (what the README says) | ✅ |
| `uv run python -m app.main` (uses `reload=True`) | ✅ |
| `uv run uvicorn app.main:app` without `--reload` | ❌ every request touching the database fails |
| Railway (Linux) | ✅ Linux doesn't have this loop |

The fix would be one line in the README. You don't need to understand event loops to work with this. See "Optional: deeper why".

## Decisions for you to confirm

1. **Who creates the row**

   | Option | How | Trade-off |
   |---|---|---|
   | **A. The backend, on each request** *(recommended; it's what the todo says)* | The upsert above | Self-healing (a missing row is recreated). Also gives us the app's database connection, which chat saving needs next anyway. Cost: one small statement per request. |
   | B. A database trigger | SQL in a migration: "when a row is added to `auth.users`, add one to `user_profiles`" (a common Supabase pattern) | No per-request statement, but the logic hides in SQL, it attaches to Supabase's own `auth` schema, and your existing user would need a one-time backfill. |

2. **Async SQLAlchemy** *(recommended)* vs plain (sync) SQLAlchemy.
   - Async matches [backend/AGENTS.md](../../backend/AGENTS.md): "Async by default in request-path code … network calls must be async". Costs: the `greenlet` package and the Windows `--reload` gotcha above.
   - Sync would avoid both, but goes against that rule, and the chat routes later are async (streaming).

3. **Create the row inside `get_current_user`** *(recommended; decision 3 from Part A's plan)*, not only in `/me`. Every protected route then gets the guarantee for free.

## Not needed yet

- **Updating the email** if a user's email changes in Supabase (`ON CONFLICT DO NOTHING` keeps the old one). Accounts are admin-created, so changes are rare; easy to switch to `DO UPDATE` later.
- **Tuning the pool size** against Supabase's connection limit. The defaults are fine for development.
- **Automated tests** that need a database (the fast test suite must not hit the network).
- `relationship()` on the models.

## Optional: deeper why

- **Event loop:** the part of async Python that waits on many network calls at once. Windows has two kinds; the default ("Proactor") lacks a feature psycopg needs, the other ("Selector") has it. psycopg's own docs describe it: https://www.psycopg.org/psycopg3/docs/advanced/async.html#async
- **Why `greenlet`:** SQLAlchemy's core is written as normal (sync) code. `greenlet` lets it pause and resume that code inside async functions without rewriting it all. https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html
- **Sources:**
  - SQLAlchemy asyncio: https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html
  - Postgres `INSERT … ON CONFLICT`: https://www.postgresql.org/docs/current/sql-insert.html#SQL-ON-CONFLICT
  - SQLAlchemy Postgres upsert: https://docs.sqlalchemy.org/en/20/dialects/postgresql.html#insert-on-conflict-upsert
  - FastAPI dependencies with `yield` (how the session gets closed): https://fastapi.tiangolo.com/tutorial/dependencies/dependencies-with-yield/
