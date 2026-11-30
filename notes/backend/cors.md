# CORS (Cross-Origin Resource Sharing)

- **Category:** Backend / web security
- **Learned while:** setting up FastAPI for Document Copilot, where the React frontend (`http://localhost:5173`) calls the API (`http://localhost:8000`)
- **Date:** 2026-11-29

## The problem

The frontend and the backend run on different **origins**. By default, the **browser** blocks JavaScript on one origin from reading responses from another origin. So the React app's `fetch("http://localhost:8000/...")` fails unless the backend says "this origin is allowed".

CORS is that permission system: the server sends headers saying which origins, methods and headers it accepts.

## Key terms

- **Origin:** scheme + host + port. `http://localhost:5173` and `http://localhost:8000` are **different** origins because the ports differ.
- **Preflight request:** before some requests (e.g. ones with an `Authorization` header or a JSON body), the browser first sends an `OPTIONS` request asking "may I?". The real request is sent only if the answer allows it.
- **`Access-Control-Allow-Origin`:** the response header that grants permission to a specific origin.

## Important: who enforces it

CORS is enforced by the **browser**, not the server. `curl`, Python scripts and Postman ignore it. CORS stops *other websites in a user's browser* from calling your API. It is **not** authentication: you still need tokens.

## FastAPI setup

```python
from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],      # exact origins, from config
    allow_methods=["*"],                           # GET, POST, ...
    allow_headers=["Authorization", "Content-Type"],
)
```

- `allow_origins` should come from configuration (e.g. an `ALLOWED_ORIGINS` env var), because it differs between local dev and production.
- `allow_credentials=True` is only needed for **cookies**. An app that sends a bearer token in the `Authorization` header doesn't need it.

## What it looks like (observed with curl against the Document Copilot API)

Preflight from the allowed origin: `200 OK` and the response includes
`access-control-allow-origin: http://localhost:5173`.

Preflight from an unknown origin (`http://evil.example`): `400 Bad Request` with **no** `access-control-allow-origin` header, so a browser would block the call.

## Gotchas

- A CORS error in the browser console often hides a different problem (server down, wrong URL, 500 error). Check the network tab.
- Origins must match exactly: `http://localhost:5173` ≠ `http://127.0.0.1:5173` ≠ `http://localhost:5173/` (trailing slash).
- `allow_origins=["*"]` is convenient but allows any website. Avoid it for an authenticated internal API.

## Not needed yet (go deeper later)

- Which requests are "simple" and skip preflight.
- `Access-Control-Max-Age` (preflight caching).
- How the same-origin policy relates to CSRF.

## Sources

- MDN, CORS: https://developer.mozilla.org/en-US/docs/Web/HTTP/CORS
- FastAPI CORS: https://fastapi.tiangolo.com/tutorial/cors/
