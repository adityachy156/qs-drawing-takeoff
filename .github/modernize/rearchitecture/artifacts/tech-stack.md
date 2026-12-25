# Existing Technology Stack

- **Language/runtime:** Python; README declares Python 3.10+. Workspace interpreter observed during inspection: Python 3.14.6.
- **Backend/framework:** FastAPI (`>=0.115`), Uvicorn (`>=0.30`), Pydantic v2, SQLModel (`>=0.0.22`) and SQLAlchemy.
- **Database:** SQLite by default; SQLModel metadata creates tables on startup. `DATABASE_URL` can override the default. No migration framework is configured.
- **Frontend:** plain HTML/CSS/JavaScript in `index.html`; served by FastAPI. No Node package manifest, bundler, frontend framework, or frontend test tooling exists.
- **Calculation and document dependencies:** `openpyxl>=3.1` for XLSX; `ezdxf>=1.3` for optional local DXF parsing; `pymupdf>=1.24` for PDF page rasterization when AI extraction is enabled.
- **AI integration:** `openai>=1.40`; `OPENAI_API_KEY` is optional and read server-side; model defaults to `gpt-4.1-mini`, overridable by `OPENAI_MODEL`. Without a key, drawing extraction returns a review-required text fallback.
- **Upload/form support:** `python-multipart>=0.0.9`; configuration loading uses `python-dotenv>=1.0`.
- **Version policy:** requirements use lower bounds rather than lock/pin versions; no project Python version metadata or CI configuration is present. A standard-library `unittest` regression suite now lives under `tests/`.
- **Current observed installed versions in the local `.venv`:** FastAPI 0.168.4, Uvicorn 0.58.0, SQLModel 0.0.51, Pydantic 2.14.4, openpyxl 3.1.5, python-dotenv 1.2.4, PyMuPDF 2.3, OpenAI 3.76.1, and ezdxf 1.4.5.
