# Hatchling and editable installs (making `from app...` work)

- **Category:** Python / packaging
- **Learned while:** setting up the FastAPI backend of Document Copilot (uv-managed project, code in `backend/app/`)
- **Date:** 2026-11-29

## The problem

Backend code lives in a folder (here `backend/app/`) and other files import from it:

```python
from app.config import settings
```

Python only finds `app` if its parent folder is on Python's import path (`sys.path`). Without extra setup, that depends on **which folder you run the command from**. Running from `backend/` works. Running from a test runner, a notebook in another folder or an IDE run button may fail with:

```
ModuleNotFoundError: No module named 'app'
```

**Fix:** install your own code into the project's virtual environment (`.venv`), the same way third-party packages like FastAPI are installed. After that, `app` can be imported from anywhere that uses that environment.

## Key terms

- **Build backend:** the tool that turns a folder of Python code into an installable package. You don't run it yourself. The package manager (`uv`, `pip`) calls it.
- **Hatchling:** one build backend (from the Hatch project). Others include setuptools, flit-core and poetry-core.
- **Editable install:** an install where the environment *points at* your source folder instead of copying it. Code changes take effect immediately, without reinstalling.

## How it works with uv (order of events)

1. `pyproject.toml` contains a `[build-system]` section that names hatchling.
2. `uv sync` sees that section and treats the project as a package. Without the section, uv installs only the dependencies, not your own code. Source: [uv docs: build systems](https://docs.astral.sh/uv/concepts/projects/config/#build-systems)
3. uv calls hatchling, and hatchling installs your package into `.venv` in editable mode.
4. `from app...` now works from uvicorn, pytest, notebooks and IDE run buttons.

## The config

```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["app"]
```

- `[build-system]` says "this project is a package; build it with hatchling".
- `[tool.hatch.build.targets.wheel] packages = ["app"]` tells hatchling **which folder** is the package. Hatchling guesses the folder from the project name by default. A project named `document-copilot-backend` makes it look for `document_copilot_backend/`, not `app/`, so without this line the build fails. Source: [Hatch build configuration](https://hatch.pypa.io/latest/config/build/)

## Steps, in order

1. Create the package folder with an `__init__.py` (an empty file is fine). Hatchling fails if the folder doesn't exist.
2. Add the two sections above to `pyproject.toml`.
3. Run `uv sync`.

## Gotchas

- Forgetting step 1 makes `uv sync` fail at the build step.
- Imports working only from one folder is a sign the project isn't installed as a package.

## Not needed yet (go deeper later)

- What a "wheel" is (the standard built-package file format, `.whl`).
- How editable installs work internally (`.pth` files / import hooks).
- Comparing build backends (hatchling vs setuptools vs others).
