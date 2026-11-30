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

# Milestone 2: sign in and call the backend ✅ done 2026-11-30

The goal: **an analyst signs in in the browser, and the backend knows who they are.** This is architecture steps 1 (frontend half), 4 and 5. Still no chat.

Why next: every chat request must carry a verified user (chats are saved per user, and `chat_threads` needs a `user_id`). Building this before the chat means the chat is built on top of a working sign-in instead of being retrofitted.

## 4. Frontend skeleton (≈half a day) ✅ done 2026-11-30

- [x] Scaffold as in [frontend-setup.md](guides/frontend-setup.md): Vite + React + TS, Tailwind, shadcn/ui, React Router.
- [x] `src/lib/env.ts`: reads and checks the three `VITE_` vars from [frontend/.env.example](../frontend/.env.example). App fails at boot if one is missing.
- [x] One placeholder page at `/` (Vite demo files removed).
- [x] `pnpm lint` passes: `react-refresh/only-export-components` is turned off for the generated `src/components/ui/` files only.

Done when: `pnpm dev` shows the page, and `pnpm tsc --noEmit` and `pnpm lint` pass.

## 5. Sign-in in the frontend (≈half a day) ✅ done 2026-11-30

- [x] `src/lib/supabase.ts`: the browser Supabase client (anon key only).
- [x] `/login` page: email + password form using Supabase Auth.
- [x] Redirect to `/login` when signed out, and to `/` after signing in. Add a sign-out button.
- [x] Supabase dashboard: public sign-up off, Site URL set to `http://localhost:5173`, your user created under Authentication → Users with "Auto Confirm User".

Done when: a user created in the dashboard can sign in, refresh the page and stay signed in, then sign out. Visiting `/` while signed out goes to `/login`.

**Decided 2026-11-30: who can sign up.** Public sign-up is off; an admin creates each analyst's account in the Supabase dashboard. This replaces the old open question about limiting sign-up to Driftwood emails: nobody can sign up on their own, so no email check is needed.

## 6. Backend knows the user (≈half a day) ✅ done 2026-11-30

- [x] `app/auth/dependencies.py`: `get_current_user` reads `Authorization: Bearer <token>` and verifies it with Supabase Auth. Missing or invalid token → `401`; Supabase unreachable → `503`.
- [x] On the first verified request, create the user's `user_profiles` row if it doesn't exist yet: `ensure_user_profile` inside `get_current_user`, using async SQLAlchemy (`app/database/session.py`). Plan: [step-6b-user-profiles-row.md](plans/step-6b-user-profiles-row.md).
- [x] `GET /me`: protected route returning the user's id and email.
- [x] Test `/me` with a real token (see [the plan](plans/step-6-get-current-user.md#part-c-get-me-how-we-test-part-a)): `200` with your id + email, and exactly one `user_profiles` row in Table Editor.
- **Decided 2026-11-30: the Supabase client.** Token checks use the **Supabase Python client** (`supabase.auth.get_user(token)`), matching the course we follow. The client lives in `app/database/supabase.py` as [architecture.md](architecture.md) lists. It's created once at startup (FastAPI lifespan) and given to code through the `get_supabase` dependency. **Database reads/writes still use SQLAlchemy:** hybrid search needs custom SQL, the models already exist, and RLS blocks the Supabase API anyway.

Done when: `curl localhost:8000/me` without a token returns `401`.

## 7. Frontend calls the backend (≈half a day) ✅ done 2026-11-30

- [x] `src/lib/http.ts` + `src/lib/api.ts`: `fetch` wrapper that adds the base URL and the bearer token automatically (see [frontend/AGENTS.md](../frontend/AGENTS.md)). Split as in [architecture.md](architecture.md#frontend-chat-layer): `http.ts` = base URL, token, 15 s timeout, `ApiError`; `api.ts` = one function per route (`api.getMe()`).
- [x] The `/` page calls `GET /me` and shows the email it returns.
- [x] Check the "done when" below in the browser (backend running with `--reload`).

Done when: signed in, the page shows your email **as returned by the backend**, and a `user_profiles` row exists in Supabase.

# Milestone 3: chat end to end, with a stub assistant

The goal: **an analyst types a question, watches an answer stream in word by word, and finds the conversation again after a refresh.** This is architecture steps 6 and 7. The "assistant" is a **stub**: it sends back a fixed answer. No OpenAI, no documents yet.

Why next: streaming, saving chats per user, and the chat UI are the plumbing every real answer will flow through. Building them with a stub means we can test them without paying for OpenAI calls and without answers that change every time. Later milestones swap the stub for the real agent behind the same endpoint, so nothing here gets thrown away.

Steps 9 and 10 bring in new ideas (streaming responses, the AI SDK), so each gets a plan in [docs/plans/](plans/) to read before any code, like step 6 did.

## 8. Chat threads API (backend, ≈half a day)

- [ ] `app/database/chats.py`: create a thread, list the user's threads (newest first), list a thread's messages (in order).
- [ ] `app/api/chat.py`: a FastAPI router with `POST /threads`, `GET /threads`, `GET /threads/{thread_id}/messages`. All use `get_current_user`.
- [ ] A user can only see their own threads. Someone else's thread → `404` (not `403`, so we don't confirm the thread exists).
- [ ] `api.ts`: `createThread()`, `listThreads()`, `listMessages(threadId)`.

Done when: with your token in `/docs`, you can create a thread and see it listed. With a second test user (create one in the dashboard), your thread's messages return `404`.

Open question (decide in this step): what's a new thread's title? For example, the first question cut to a fixed length, or "New chat" until the first question arrives.

## 9. Stub streaming endpoint (backend, ≈1 day, plan first)

- [ ] Plan: `docs/plans/step-9-stub-streaming.md`. It covers how streaming works over HTTP and the exact format the AI SDK expects (the [Streaming Contract](architecture.md#streaming-contract) says to check it against the installed version).
- [ ] `POST /chat/stream`, body `{ threadId, messages }`: checks the user owns the thread, then streams a fixed answer word by word in the AI SDK's format.
- [ ] After the stream finishes, save the user's question and the assistant's answer to `chat_messages`. Save nothing if the stream fails, as the Streaming Contract says.

Done when: `curl -N` (no buffering) shows the answer arriving in pieces, and two new rows (`user`, `assistant`) appear in `chat_messages` in the right order.

Open questions (decide in the plan):
- Write the stream format by hand, or use PydanticAI's built-in adapter for the AI SDK, if the installed version has one?
- Store each message as plain text (`content`, what the table has now) or as the AI SDK's message JSON? The second needs a migration.

## 10. Chat page (frontend, ≈1 day, plan first)

- [ ] Plan: `docs/plans/step-10-chat-page.md`, covering what the AI SDK's `useChat` does and how it reaches FastAPI with your token.
- [ ] Install the AI SDK packages (`ai`, `@ai-sdk/react`) with pnpm. The 7-day minimum release age applies.
- [ ] `/chat/:threadId` page: the messages, an input box, and a send button. Uses `useChat` pointed at `POST /chat/stream`, with the bearer token added on every request.
- [ ] shadcn components for the input and the message list. No hand-rolled versions.

Done when: in an existing thread, you type a question and watch the stub answer appear word by word.

## 11. Thread list and history (frontend, ≈half a day)

- [ ] `/` becomes the thread list: your threads, newest first, plus a "New chat" button that creates a thread and opens it.
- [ ] Opening `/chat/:threadId` loads the saved messages first (`listMessages`), then lets `useChat` continue from them.
- [ ] Opening a thread that isn't yours, or doesn't exist, shows a "not found" message, not a crash.

Done when: start a new chat, ask 2 questions, refresh, and both questions and answers are still there. The thread shows in the list on `/`.

## Later (not now)

Ingestion → semantic search → full-text search + RRF → PydanticAI agent → citations and grounding → final UI (architecture steps 8–13). Deploying to Railway isn't in that list yet; schedule it when there's something worth showing.
