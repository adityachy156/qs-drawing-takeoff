# CIVILPRO — Civil Engineering & Construction Management

The current release preserves the existing QS takeoff workflow and starts the phased CIVILPRO expansion.

## Available now
- Project dashboard with saved project counts, progress, recent drawings, and metrics derived from saved calculations.
- Create, edit, search, filter, and confirmed-delete projects with type, status, client/contractor/engineer, dates, floors, budget, and progress.
- Upload categorized PDF/JPG/PNG/DXF drawings with floor and revision labels; project-scoped revision lists and downloads are available. Basic DXF parsing is local. AI-assisted extraction is optional and requires review.
- View PDF pages and PNG/JPG drawings in the browser with zoom, pan, and rotation. Calibrate each page from two user-selected points and a known distance, then save length, area, or volume measurements. Measurements keep drawing/revision provenance and remain review-required until a named reviewer verifies them.
- Enter and review quantity takeoff JSON, then calculate footing, column, beam, slab, excavation, brickwork/mortar, concrete material quantities, and reinforcement weight from supplied bar data.
- Calculate project-scoped site-clearance areas by floor/room, convert feet to square metres, apply an explicit wastage allowance, and review saved calculation history.
- Download a multi-sheet Excel workbook with Summary, Concrete, Masonry, Steel, BOQ, Rate Analysis, and Assumptions.
- Existing project databases are upgraded additively when the app starts. New metadata fields are added without replacing prior project/takeoff JSON.

Inventory, task tracking, report history, PDF/CSV reports, authentication, and the other requested domains are planned phases and are not represented as working features yet.

## Run
Python 3.10+
```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
uvicorn main:app --reload
```

Windows PowerShell:
```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
uvicorn main:app --reload
```

Open http://127.0.0.1:8000. By default, data is stored in `qs_takeoff.db`; `DATABASE_URL` can override the database connection.

Set `OPENAI_API_KEY` in the server environment to enable AI-assisted drawing extraction. The key is not needed to run the application; without it, uploads are stored and the analyzer clearly reports that extraction is unavailable.

## Publish a shared website on Render

The included `render.yaml` configures a Render web service and a persistent disk for the SQLite database and uploaded drawings. In Render, create a new Blueprint from this repository and deploy it. Render will provide a public `onrender.com` URL to share. The configured Starter service and persistent disk are paid Render resources; check current pricing before deployment.

This deployment is a single shared workspace with no sign-in: visitors can see and change the same projects and drawings, including deleting projects. Do not store confidential or personal information in it. Add authentication and per-user access before using it for private or client data.

## Tests
```bash
python -m unittest discover -s tests -v
```

## Critical engineering limitations
AI output is draft data, not certified measurements. Review all dimensions and units.
For concrete, dry-volume factor and mix proportions are editable assumptions. M20/M25 structural
concrete normally requires an approved design mix, not an assumed nominal ratio.
Steel cannot be reliably inferred from column/beam/slab geometry alone. Supply verified bar
diameters, quantities, spacing, lengths, hooks, laps and cover/BBS data. The engine calculates
weight from that schedule. No structural design is performed.

## API
- `POST /api/projects` create project
- `PUT /api/projects/{id}` update project metadata
- `DELETE /api/projects/{id}` delete a project after UI confirmation; only uploads contained under the managed uploads directory are removed
- `GET /api/dashboard` retrieve data-backed metrics and explicit availability for modules not implemented yet
- `POST /api/projects/{id}/drawings` upload drawing; form fields `category`, required `revision_label`, optional `floor_label`
- `GET /api/projects/{id}/drawings` list only that project's drawing revisions
- `GET /api/projects/{id}/drawings/{drawing_id}/file` download a project-owned drawing after managed-path validation
- `GET /api/projects/{id}/drawings/{drawing_id}/preview` inline preview for a project-owned image drawing
- `GET /api/projects/{id}/drawings/{drawing_id}/pages/{page_number}` render one PDF page as PNG
- `GET /api/projects/{id}/drawings/{drawing_id}/measurements` list that drawing's scale calibrations and measurements
- `POST /api/projects/{id}/drawings/{drawing_id}/calibrations` save two selected points, known distance, and unit
- `POST /api/projects/{id}/drawings/{drawing_id}/measurements` calculate and save calibrated length, area, or volume
- `PATCH /api/projects/{id}/drawings/{drawing_id}/measurements/{measurement_id}/review` record reviewer approval or return it to review-required
- `POST /api/projects/{id}/takeoff` calculate using reviewed JSON
- `POST /api/projects/{id}/calculators/site-clearance` calculate and save validated site-clearance areas
- `GET /api/projects/{id}/calculations` list that project's saved calculator history
- `GET /api/projects/{id}/excel` download workbook
- `GET /api/projects/{id}` inspect project and results
- `GET /api/health`

## Engineering review
AI output is draft data, not certified measurements. Verify all dimensions, drawing scale, units, quantity rules, mix design, rates, and reinforcement/BBS inputs. The application does not certify structural safety or perform structural design.
Manual measurements depend on a reviewer selecting the correct page points and known scale. They are stored as unverified until explicitly approved and must be checked against approved project documents.

## Implementation plan
See `.github/modernize/civilpro/plan.md` for the phased delivery scope and acceptance checks.

## Example takeoff JSON
See `sample_takeoff.json`. Units are feet unless a field explicitly says otherwise.
