# Existing Project Structure

- **Classification:** full-stack web application.
- **Runtime entry point:** `main.py` exposes a FastAPI application; the documented launch command is `uvicorn main:app`.
- **Browser entry point:** `GET /` serves the root `index.html`, a single-page UI with inline CSS and JavaScript.
- **Backend layers:** `main.py` combines routing, request validation, session handling, and persistence calls; `models.py` defines SQLModel persistence; `engine.py` computes quantity/material values; `drawing.py` extracts basic DXF/text/optional AI content; `excel.py` builds XLSX output.
- **Persistence:** SQLite by default, configurable through `DATABASE_URL`; SQLModel tables are `project` and the additive `drawingdocument` table.
- **Functional areas present:** dashboard aggregation; project create/list/detail/update/delete; categorized drawing upload/analysis with floor and revision metadata, project-scoped listing/download; takeoff calculations; Excel export; health check.
- **Functional areas absent from current source:** task/schedule, inventory, stored report history, accounts/roles, finance, site records, quality, safety, structural design workspace, plumbing/electrical/roads/surveying, student mode.
- **Source layout:** canonical Python modules are top-level, with no Python package directory. The root also contains download-suffix duplicate files (`(1)` variants); canonical run instructions do not import those duplicates.
- **Observed file counts before this implementation:** 20 regular files at the workspace top level, including download duplicates; 8 top-level `.py` files including duplicate copies, of which 5 canonical modules are used by `main.py`. No automated tests were present before this implementation.
- **Runtime-generated directories/files:** `.venv`, `__pycache__`, `uploads/`, and `qs_takeoff.db`; uploads directory was empty at inspection and the database had zero project rows.
- **Configuration/documentation:** `requirements.txt` lists Python dependencies; `.env` may load optional settings; `README.md` and `WORKFLOW.md` document setup, API, and manual quantity workflow.
