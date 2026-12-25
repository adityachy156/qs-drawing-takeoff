# QS Drawing Takeoff — AI-assisted building quantity software

## What this MVP does
- Create a building project (G to G+3).
- Upload multiple dimensioned PDF/JPG/PNG/DXF drawings, categorized as architectural, column, beam, footing or slab.
- AI-assisted extraction from PDF/image drawings when OPENAI_API_KEY is configured. DXF is parsed locally for basic entities/text.
- Enter/review verified dimensions and reinforcement schedule in a structured takeoff JSON.
- Calculate footing, column, beam, slab, excavation, brickwork mortar, concrete dry-volume materials and reinforcement steel.
- Export a multi-sheet Excel workbook: Summary, Concrete, Masonry, Steel, BOQ, Assumptions.

## Run
Python 3.10+
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```
Open http://127.0.0.1:8000

## Critical engineering limitations
AI output is draft data, not certified measurements. Review all dimensions and units.
For concrete, dry-volume factor and mix proportions are editable assumptions. M20/M25 structural
concrete normally requires an approved design mix, not an assumed nominal ratio.
Steel cannot be reliably inferred from column/beam/slab geometry alone. Supply verified bar
diameters, quantities, spacing, lengths, hooks, laps and cover/BBS data. The engine calculates
weight from that schedule. No structural design is performed.

## API
- `POST /api/projects` create project
- `POST /api/projects/{id}/drawings` upload drawing; form field `category`
- `POST /api/projects/{id}/takeoff` calculate using reviewed JSON
- `GET /api/projects/{id}/excel` download workbook
- `GET /api/projects/{id}` inspect project and results
- `GET /api/health`

## Example takeoff JSON
See `examples/sample_takeoff.json`. Units are feet unless a field explicitly says otherwise.
