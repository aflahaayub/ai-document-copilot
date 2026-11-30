# Plan: step 6, the backend knows the user

Status: **Part A and Part C built 2026-11-30 with option B (the Supabase Python client), not the recommended option A.** Steps 4–5 below describe the request the client sends for us. Decision 2 is dropped (the `supabase` package is now used). Part B (profile row, decision 3) is still to do.

## The problem

From step 7 on, the frontend will send requests to FastAPI. Later, those requests save chats, and every chat belongs to a user (`chat_threads.user_id`). So for every request the backend must answer one question:

> **Who is this, and can I trust that answer?**

The browser already knows who you are: after sign-in, supabase-js holds an **access token** (the `sb-…` entry you saw in Local Storage). The frontend will send that token with each request, in a header:

```
Authorization: Bearer eyJhbGciOi...
```

The backend **cannot just believe the header.** Anyone can send any header with `curl`. So the backend must check the token with the party that issued it (Supabase Auth) before doing any work.

`get_current_user` is the function that does that check. A route that needs a signed-in user asks for it, and FastAPI runs it before the route.

## Words you need for this step

| Word | Meaning here |
|---|---|
| **Access token** | A string Supabase Auth gives the browser at sign-in. It proves "Supabase signed this user in". It expires after 3600 seconds (1 hour), Supabase's default "JWT expiry" setting; supabase-js renews it automatically (the `autoRefreshToken` default we checked in step 5). |
| **Bearer token** | The format `Authorization: Bearer <token>`: "whoever bears (carries) this token is allowed in". It's a standard HTTP convention ([RFC 6750](https://datatracker.ietf.org/doc/html/rfc6750)). |
| **Dependency** (FastAPI) | A function a route lists in its parameters with `Depends(...)`. FastAPI runs it first and passes its result to the route. If it raises an error, the route never runs. |
| **401 Unauthorized** | The HTTP status for "you didn't prove who you are". Despite the name, it means *unauthenticated*. |

You don't need to understand how the token is built inside (it's a JWT) to do this step. See "Optional: deeper why" at the bottom if you're curious.

## What happens on each request (the order)

1. A request arrives at a protected route, e.g. `GET /me`.
2. FastAPI sees the route depends on `get_current_user` and runs it first.
3. `get_current_user` reads the `Authorization` header.
   - Missing, or not in the form `Bearer <token>` → **401**. FastAPI's built-in `HTTPBearer` helper does this part for us. (Checked: in our installed FastAPI 0.165.0 it returns 401 "Not authenticated", in `fastapi/security/http.py`.)
4. It sends the token to Supabase Auth: `GET <SUPABASE_URL>/auth/v1/user`, with two headers:
   - `Authorization: Bearer <the user's token>`: the thing being checked
   - `apikey: <SUPABASE_ANON_KEY>`: identifies our Supabase project (Supabase requires it on every API call)

   This is the same request supabase-js itself makes for `supabase.auth.getUser()` (checked in `@supabase/auth-js` 2.119.2, `GoTrueClient.js`, `_getUser`).
5. Supabase answers:
   - **200** with the user's details (`id`, `email`, …) → the token is valid. Go on.
   - **401 or 403** → the token is fake, expired or signed out → we return **401**.
   - **No answer / 5xx / timeout** → Supabase is down, not the user's fault → we return **503** ("service unavailable"). Returning 401 here would wrongly tell a signed-in user their token is bad.
6. `get_current_user` returns a small object, `CurrentUser(id, email)`, and FastAPI passes it to the route.
7. *(Part B)* Before returning, make sure the user has a `user_profiles` row.
8. The route runs, knowing exactly who the user is.

## What gets built, in order

### Part A: verify the token (the core of this step)

1. **`app/auth/__init__.py`**: empty, makes `auth` a package.
2. **`app/auth/dependencies.py`**, about 40 lines:
   - `CurrentUser`: a pydantic model with `id: UUID` and `email: str`.
   - One shared `httpx.AsyncClient` pointed at `<SUPABASE_URL>/auth/v1`, with the `apikey` header set once. Shared, so we don't open a new HTTPS connection on every request.
   - Timeout: **5 seconds**. That's httpx's own default ([httpx docs: Timeouts](https://www.python-httpx.org/advanced/timeouts/)); I'd write it out explicitly so it's visible.
   - `get_current_user`: steps 3–6 above.
   - Uses only values already in `app/config.py` (`supabase_url`, `supabase_anon_key`). **No new settings, no new packages.**

### Part C: `GET /me` (how we test part A)

3. **`app/main.py`**: add

   ```python
   @app.get("/me")
   async def me(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
       return user
   ```

   That one parameter is the whole "protection": the route can't run unless `get_current_user` succeeded.

**Checkpoint, test before going on:**

| Test | Expected |
|---|---|
| `curl -i localhost:8000/me` (no token) | `401` (this is step 6's "done when") |
| `curl -i -H "Authorization: Bearer nonsense" localhost:8000/me` | `401` |
| Same with your real token | `200` and your id + email |

Where to get your real token: browser DevTools → Application → Local Storage → `sb-…-auth-token` → the `access_token` field. Or open `localhost:8000/docs`: `HTTPBearer` adds an **Authorize** button there, and you can paste the token in.

### Part B: create the `user_profiles` row

4. On each verified request, run one SQL statement: "insert this user's profile; if it already exists, do nothing" (`INSERT … ON CONFLICT DO NOTHING`). It's safe to run every time, and it guarantees the row exists before any chat is saved (the chat tables point at `user_profiles`).
5. This needs something the app doesn't have yet: **a database connection for the app itself** (so far only Alembic connects). That's a new file, `app/database/session.py`.

That connection setup has its own small decisions (sync vs async SQLAlchemy). **We'll plan it when we get there.** You don't need it to understand or finish part A.

## Decisions for you to confirm

1. **How to check the token** *(this resolves the parked decision in todos step 6)*

   | Option | How | Trade-off |
   |---|---|---|
   | **A. One `httpx` call** *(recommended)* | Steps 4–5 above, written by us | ~15 clear lines, `httpx` already installed, async, you can see exactly what happens |
   | B. Supabase Python client | `supabase.auth.get_user(token)` | Same request under the hood, but hidden inside a large library that brings database, storage and realtime clients we won't use |
   | C. Check the token locally | Verify the token's signature with Supabase's public keys | No network call per request (faster), but more to get right, and a signed-out token keeps working until it expires (up to 1 hour) |

   [architecture.md](../architecture.md#supabase-and-fastapi-communication) already says the same: "For the first implementation, calling Supabase Auth is simpler and avoids local JWT validation mistakes." Option C can replace A later without changing any route.

   **Cost of A:** one extra network call per request. For an internal tool with a handful of analysts that's acceptable; I haven't measured the actual latency.

2. **Remove the `supabase` Python package?** It's in `pyproject.toml` but, with option A, nothing would use it. Our dependency policy says unused dependencies are a liability. (Checked: nothing in `backend/app/` or `backend/alembic/` imports it today.) I'd remove it with `uv remove supabase`, and remove `app/database/supabase.py` from architecture.md.

3. **Create the profile row inside `get_current_user`** *(recommended)*, rather than only in `/me`. Then *every* protected route can rely on the row existing. Cost: one small database statement per request.

## Not needed yet

- Closing the shared `httpx` client on shutdown (FastAPI "lifespan"). Harmless to skip in development; we'll add it when the app gets other startup/shutdown work.
- Roles or permissions (admin vs analyst). Every signed-in user is treated the same for now.
- Caching verified tokens to save the network call.
- Option C (local verification).

## Optional: deeper why

- **What's inside the token?** It's a JWT: three base64 parts (header, payload, signature). The payload holds the user id (`sub`), email and expiry (`exp`). The signature is what makes it trustworthy. Option A lets Supabase check the signature for us. Paste a token into [jwt.io](https://jwt.io) to look inside (only do that with development tokens).
- **Why the anon key is OK in the backend request:** it's public and only identifies the project. What proves the user is their access token.
- **Sources:**
  - FastAPI dependencies: https://fastapi.tiangolo.com/tutorial/dependencies/
  - FastAPI security, `HTTPBearer`: https://fastapi.tiangolo.com/reference/security/#fastapi.security.HTTPBearer
  - Supabase: securing your API, verifying JWTs: https://supabase.com/docs/guides/auth/jwts
  - httpx async client: https://www.python-httpx.org/async/
