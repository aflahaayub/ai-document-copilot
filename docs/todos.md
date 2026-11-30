# Todos

Steps follow the "Implementation Sequence" in [architecture.md](architecture.md). Only the current milestone is planned in detail.

# Milestone 1: backend + database ✅ done 2026-11-30

The goal: **a running backend connected to Supabase, with tables shaped by what the real filings contain.** Nothing user-facing yet.

## 1. Look at the real data (≈1 hour)

Why first: the product's promise is "cite the filing and the page". The chunk table needs to store page/section info, so we need to know what the filings actually give us before we design that table.

- [x] Set `USER_AGENT` in [data/download.py](../data/download.py) to your name + email (SEC asks automated clients to identify themselves).
- [x] Run `uv run data/download.py` from the repo root.
- [x] Open 2 filings (e.g. one Apple, one NVIDIA) in a browser and in a text editor. Write down in [docs/data-notes.md](data-notes.md):
  - What file format is it (HTML? something else)?
  - Is there anything that marks a page break or a page number? What does it look like in the source?
  - How are sections marked ("Item 1A. Risk Factors", "Item 7. MD&A")?
  - Which metadata is in `manifest.json` (ticker, fiscal year, filing date, accession number, URL)?

Done when: `data-notes.md` answers those four questions. Don't write a parser yet.

## 2. Backend skeleton (≈half a day)

- [x] Install deps as in [backend-setup.md](guides/backend-setup.md).
- [x] Add the `[build-system]` and `[tool.hatch.build.targets.wheel]` sections to [backend/pyproject.toml](../backend/pyproject.toml). The setup guide says they exist, but the file doesn't have them yet, so `from app...` imports won't work.
- [x] `app/config.py`: pydantic-settings class with every var from [backend/.env.example](../backend/.env.example). App fails on startup if one is missing.
- [x] `app/main.py`: FastAPI app, CORS from `ALLOWED_ORIGINS`, and `GET /health` returning `{"status": "ok"}`.
- [x] Copy `.env.example` → `.env` and fill it in (needs the Supabase project from [supabase-setup.md](guides/supabase-setup.md)).

Done when: `uv run uvicorn app.main:app --reload` starts and `curl localhost:8000/health` returns ok. Deleting a var from `.env` makes startup fail with a clear error.

## 3. Database tables (≈1 day)

- [x] `uv run alembic init alembic`; make `alembic/env.py` read `DATABASE_URL` from `app.config.settings`.
- [x] `app/database/models.py`: `source_documents` and `document_chunks` first (fields listed in [architecture.md § Data Model](architecture.md#data-model)). Use your notes from step 1 to decide the page/section columns.
- [x] Generate the migration, then add by hand: `create extension if not exists vector`, the generated `tsvector` column, HNSW + GIN indexes.
- [x] `uv run alembic upgrade head` against Supabase.
- [x] Chat tables (`user_profiles`, `chat_threads`, `chat_messages`, `message_citations`) in a second migration.

Done when: the tables are visible in the Supabase dashboard and `alembic downgrade base` followed by `alembic upgrade head` works cleanly.

# Milestone 2: sign in and call the backend

The goal: **an analyst signs in in the browser, and the backend knows who they are.** This is architecture steps 1 (frontend half), 4 and 5. Still no chat.

Why next: every chat request must carry a verified user (chats are saved per user, and `chat_threads` needs a `user_id`). Building this before the chat means the chat is built on top of a working sign-in instead of being retrofitted.

## 4. Frontend skeleton (≈half a day) ✅ done 2026-11-30

- [x] Scaffold as in [frontend-setup.md](guides/frontend-setup.md): Vite + React + TS, Tailwind, shadcn/ui, React Router.
- [x] `src/lib/env.ts`: reads and checks the three `VITE_` vars from [frontend/.env.example](../frontend/.env.example). App fails at boot if one is missing.
- [x] One placeholder page at `/` (Vite demo files removed).
- [x] `pnpm lint` passes: `react-refresh/only-export-components` is turned off for the generated `src/components/ui/` files only.

Done when: `pnpm dev` shows the page, and `pnpm tsc --noEmit` and `pnpm lint` pass.

## 5. Sign-in in the frontend (≈half a day)

- [x] `src/lib/supabase.ts`: the browser Supabase client (anon key only).
- [x] `/login` page: email + password form using Supabase Auth.
- [x] Redirect to `/login` when signed out, and to `/` after signing in. Add a sign-out button.
- [x] Supabase dashboard: public sign-up off, Site URL set to `http://localhost:5173`, your user created under Authentication → Users with "Auto Confirm User".

Done when: a user created in the dashboard can sign in, refresh the page and stay signed in, then sign out. Visiting `/` while signed out goes to `/login`.

**Decided 2026-11-30: who can sign up.** Public sign-up is off; an admin creates each analyst's account in the Supabase dashboard. This replaces the old open question about limiting sign-up to Driftwood emails: nobody can sign up on their own, so no email check is needed.

## 6. Backend knows the user (≈half a day)

- [ ] `app/auth/dependencies.py`: `get_current_user` reads `Authorization: Bearer <token>` and verifies it with Supabase Auth. Missing or invalid token → `401`.
- [ ] On the first verified request, create the user's `user_profiles` row if it doesn't exist yet.
- [ ] `GET /me`: protected route returning the user's id and email.
- [ ] **Parked decision: the Supabase client file.** [architecture.md](architecture.md#backend-llm-layer) lists `app/database/supabase.py` for "user-scoped and admin Supabase clients". Decided so far: **database reads/writes use SQLAlchemy**, not the Supabase client. Hybrid search needs custom SQL, the models already exist, and RLS blocks the Supabase API anyway. Still open: verifying the token needs a call to Supabase Auth, either via the Supabase Python client or one plain `httpx` call. Pick one, put it in `app/auth/` (not `app/database/`), and update architecture.md to match.

Done when: `curl localhost:8000/me` without a token returns `401`.

## 7. Frontend calls the backend (≈half a day)

- [ ] `src/lib/http.ts` + `src/lib/api.ts`: `fetch` wrapper that adds the base URL and the bearer token automatically (see [frontend/AGENTS.md](../frontend/AGENTS.md)).
- [ ] The `/` page calls `GET /me` and shows the email it returns.

Done when: signed in, the page shows your email **as returned by the backend**, and a `user_profiles` row exists in Supabase.

## Later (not now)

Stub streaming chat → chat UI → ingestion → retrieval → grounding → final UI (architecture steps 6–13).
