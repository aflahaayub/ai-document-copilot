# FastAPI app entry point (`main.py`)

- **Category:** Backend / FastAPI
- **Learned while:** creating the first backend file for Document Copilot (FastAPI + uvicorn, managed with uv)
- **Date:** 2026-11-29

## The problem

A backend has to listen for HTTP requests (e.g. `GET /health`) and run the right Python function for each one. FastAPI is the framework that maps "URL + method" to a Python function. `main.py` is where the app object is created and the routes are attached.

## Key terms

- **FastAPI:** a Python web framework. You write functions; FastAPI turns them into HTTP endpoints and converts return values to JSON.
- **Uvicorn:** the **server** program that actually opens a network port, receives HTTP requests and hands them to the FastAPI app. FastAPI on its own does not listen on a port.
- **ASGI:** the standard interface between a Python async server (uvicorn) and a Python async web app (FastAPI). It's why uvicorn can run a FastAPI app.
- **Route / endpoint:** one URL + HTTP method (e.g. `GET /health`) bound to one function.
- **Decorator (`@app.get(...)`):** registers the function below it as the handler for that route.
- **Middleware:** code that runs on every request/response *around* the route handlers (e.g. CORS, logging).

## Minimal example

```python
import uvicorn
from fastapi import FastAPI

app = FastAPI(title="My API")          # 1. create the app object


@app.get("/health")                    # 2. register a route
async def health() -> dict[str, str]:
    return {"status": "ok"}            # 3. dict is returned to the client as JSON


if __name__ == "__main__":             # 4. only when run as `python app/main.py`
    uvicorn.run("app.main:app", reload=True)
```

## What happens, in order, when a request arrives

1. Uvicorn (already running, listening on a port, default `127.0.0.1:8000`) receives `GET /health`.
2. It passes the request to the FastAPI `app` object.
3. Middleware runs first (e.g. CORS checks).
4. FastAPI finds the function registered for `GET /health` and calls it.
5. The returned `dict` is converted to JSON: `{"status":"ok"}` with status `200 OK`.

## Running it

- `uv run uvicorn app.main:app --reload`: `app.main` = module path (`app/main.py`), `:app` = the variable name inside it. `--reload` restarts the server when code changes (development only).
- `uv run python app/main.py` runs the `if __name__ == "__main__":` block, which calls `uvicorn.run(...)` itself.
- Interactive docs are generated automatically at `http://localhost:8000/docs`.

## Why `async def`

FastAPI accepts both `def` and `async def`. `async def` lets the server handle other requests while this one waits on network I/O (database, OpenAI). Rule: use `async def`, and don't call blocking network code inside it.

## Gotchas

- Importing settings at the top of `main.py` means a missing env var crashes the server **at startup**, not on the first request. This is deliberate (fail fast).
- `"app.main:app"` is a string so `reload=True` can re-import the module. Passing the `app` object directly disables reload.

## Not needed yet (go deeper later)

- Routers (`APIRouter`) to split routes across files.
- Dependencies (`Depends`) for auth and DB sessions.
- Request/response models with Pydantic.
- Lifespan events (startup/shutdown hooks).

## Sources

- FastAPI first steps: https://fastapi.tiangolo.com/tutorial/first-steps/
- Uvicorn: https://www.uvicorn.org/
- `async def` vs `def`: https://fastapi.tiangolo.com/async/
