# CIVILPRO Implementation Plan

## Goal and constraints

Evolve the existing QS Drawing Takeoff application into CIVILPRO while preserving its FastAPI, SQLModel, SQLite, calculation engine, drawing analyzer, and Excel export. Deliver the requested domains in small, testable phases; do not present unbuilt modules as working.

Engineering calculations are estimates, not structural certifications. Never infer dimensions or reinforcement from incomplete drawings. Make units, assumptions, source, and review status visible. Keep OpenAI credentials server-side and optional.

## Current-state assessment

- Full-stack web application: FastAPI API plus a single HTML/CSS/JavaScript page served at `/`.
- Runtime entry point: `uvicorn main:app`; current persistence is a local SQLite database.
- Existing API: health, project create/list/detail, drawing upload/analysis, takeoff calculation, and XLSX export.
- Existing quantity engine covers footing/column/beam/slab concrete, footing excavation, brickwork/mortar, reinforcement weight from user-entered bar lengths, and priced BOQ lines.
- Existing drawing analysis supports basic DXF parsing; PDF/image AI extraction is opt-in via server-side `OPENAI_API_KEY`. Without it, analysis reports that extraction is unavailable.
- Existing records are limited to one `Project` table with project identity, drawings JSON, takeoff input JSON, and results JSON. No task, inventory, report-history, user, finance, schedule, quality, safety, site, or test-record entities exist.
- The project contains downloaded duplicate files with names such as `main (1).py`; only canonical filenames are used by the documented runtime.
- No automated test suite or version-control repository is present. The SQLite database currently has an empty `project` table.
- A source/database snapshot is stored at `.backups/civilpro-pre-phase1-20261225.tar.gz`.

## Delivery approach

Preserve the current runtime and API shapes. Extend the existing Project model additively, validate all new inputs, and add tests before widening the domain. New records should be normalized into project-scoped SQLModel tables instead of accumulating unrelated state in JSON blobs. Introduce schema migration/versioning before production data growth. Each module gets API, UI, and calculation tests before being marked complete.

### Phase 1 — Foundation (complete)

1. Keep setup cross-platform and document optional AI configuration.
2. Add a standard-library unittest suite for health, existing project/takeoff/export behavior, and new project/dashboard behavior.
3. Add project metadata with validated status, building type, dates, budget, roles, and progress.
4. Add a safe additive migration for existing SQLite databases; keep existing project rows and JSON results intact.
5. Add a dashboard aggregation endpoint whose numbers are derived from persisted projects/results. Return unavailable values explicitly where no inventory/task/report subsystem exists.
6. Verify existing takeoff, drawing upload fallback, and XLSX output after the schema change.

**Acceptance:** app starts on supported Python, old columns/data survive schema initialization, create/list/detail/update/delete are validated, dashboard totals match persisted data, and existing takeoff and Excel paths still pass.

### Phase 2 — Dashboard and project management (active)

- Build CIVILPRO shell with responsive sidebar, dashboard cards, project listing/search/status filters, create/edit forms, and confirmed deletion.
- Show total/ongoing/completed/pending projects, budget/estimated cost, computed concrete/steel only when calculations exist, progress only when recorded, and recent drawings with timestamps.
- Label inventory, pending-task, notification, and saved-report metrics as unavailable until their source modules exist; never synthesize values.
- Add project status/type, client/contractor/engineer, location, dates, budget, floor count, and progress with server validation.
- **Delivered in the first slice:** responsive CIVILPRO navigation/dashboard, persisted project metadata, create/edit/search/status filtering, progress and recent-drawing summaries, API validation, and explicit unavailable states for tasks/inventory/notifications/saved reports.
- **Still pending in this phase:** saved-report history and dashboard budget visualizations. Task/notification metrics remain unavailable until their own records are implemented.

### Phase 3 — Drawing management and measurement

- Add category validation, floor/revision metadata, project-scoped document listing and download, revision history, and upload audit fields.
- Add a browser viewer for supported PDF/images, zoom/pan/rotate, explicit scale calibration, manual length/area/volume measurement, and visible review status.
- Keep DXF local parsing. Treat DWG as unsupported unless a licensed/available parser is confirmed.
- Add extraction provenance and confidence/review markers; no scale-derived or AI-generated value is silently promoted to verified quantity.
- **Delivered in T004:** normalized drawing records, required revision labels, optional user-entered floor/level, project-scoped listing/download, unique stored files per revision, and review-required status.
- **Delivered in T005:** PDF page rendering and image preview, browser zoom/pan/rotate, page-specific two-point scale calibration, persisted length/area/volume measurements, and explicit reviewer approval state.
- **Still pending:** richer AI extraction provenance; DXF remains available for local parsing but is not part of the browser measurement viewer.

### Phase 4 — Quantity estimation

- Add separate tested calculators for site clearance, earthwork, foundation, stairs, lintels, blockwork, plaster, flooring/tiles/skirting, paint, waterproofing, openings, roof/ceiling, drainage, doors/windows, parapets, and boundary walls.
- Standardize units, quantity, waste handling, floor/room references, formula trace, inclusions/deductions, and input validation.
- Keep existing beam/column/slab/footing and masonry calculations compatible; specify measurement conventions before changing formulas.

### Phase 5 — Concrete and materials

- Add material quantities for concrete, mortar, plaster, blocks, tiles, paint, waterproofing, and floor finishes.
- Accept approved mix proportions/design inputs. Do not equate M10–M40 grades to fixed nominal ratios.
- Show wet/dry volume, each component, water only when the design provides a water/cement ratio, waste, rate source, and calculation trace.

### Phase 6 — Steel and BBS

- Create project-scoped bar marks and schedules for footing, foundation, column, beam, slab, and staircase.
- Calculate cutting length/weight from explicit shape dimensions and editable code rules; surface hooks, bends, laps, development length, and cover as inputs or verified rules.
- Add bar-wise summary and XLSX/PDF export. Require approved drawings and engineer/QS review; geometry alone is not a reinforcement schedule.

### Phase 7 — BOQ, costing, and reports

- Add normalized BOQ items, dated/location-specific custom rate books, labour/material/equipment build-ups, overhead, profit, waste, taxes, and budget comparison.
- Preserve existing rate rows and define currency/rounding policy before expanding totals.
- Add saved, project-scoped report metadata and tested XLSX/CSV/PDF generation, with company/project details, dates, pagination, and optional logo.

### Phase 8 — Plumbing, electrical, roads, and surveying

- Deliver each domain as independent input models, formula modules, traceable outputs, and tested BOQ exports.
- Include units and required survey closure/consistency checks. Do not combine unrelated formulas into a generic calculator.

### Phase 9 — Site, inventory, planning, and finance

- Add daily progress, labour/attendance/wages, contractor/supplier, equipment, material receipts/issues/stock/valuation, purchase records, and expenses/payments.
- Add project WBS, activities, assignments, milestones, planned/actual dates and progress, dependencies, and delay alerts.
- Derive stock, costs, and progress from ledger/events; do not make dashboard-only counters the source of truth.

### Phase 10 — Quality and safety

- Add test templates/results, sample IDs, units, acceptance criteria, inspection checklists, NCRs, certificates, and laboratory attachments.
- Add PPE, hazard/risk assessments, incident records, training, emergency contacts, and audit history.
- Keep pass/fail rules tied to explicit project/specification criteria.

### Phase 11 — Structural and infrastructure workspace

- First deliver verified data capture and calculation-report plumbing for structural and infrastructure domains.
- Any structural/road design calculations require named applicable standards, independently checked equations, validation cases, input limits, and engineer review. Do not claim certification or structural safety.

### Phase 12 — AI assistant and Student Mode

- Implement server-side, opt-in AI for document summaries/extraction/explanations with secrets only in environment configuration, explicit API errors, usage controls, and source references.
- Keep AI-created dimensions/recommendations marked as unverified. No AI result directly changes approved takeoff values.
- Add student learning content, unit conversions, practice problems, formulas, lab records, MCQs, and glossary as a separate role/workspace.

### Phase 13 — Release, security, and cross-platform validation

- Add authentication/authorization and project-level access before multi-user deployment; password hashing, CSRF/session strategy, rate limits, secure upload/download, path isolation, audit logs, and backup/restore.
- Validate migrations, unit/API/browser flows, export integrity, large-file handling, and responsive layouts on macOS Apple Silicon, Windows, and current browsers.
- Add CI, operational logging, documented recovery, configuration, and deployment guidance only after the run path is stable.

## First implementation slice (delivered)

Phase 1, the data-backed core of Phase 2, and the tracked Phase 3 drawing-viewing slice are implemented: project metadata, safe additive schema migration, truthful dashboard totals, project-scoped drawing records, browser viewing, calibrated manual measurements, and reviewer state. Modules that need new domain data remain explicitly unavailable rather than showing decorative or fabricated cards.

## Active task breakdown

- **T001 — Foundation and additive project schema** — complete. Preserved existing JSON fields, added the safe additive migration, and added isolated regression coverage.
- **T002 — Dashboard and project create/edit** — complete for the initial slice. Added the responsive dashboard, truthful aggregation, project metadata validation, create/edit, and list search/filter. Project deletion remains separate.
- **T003 — Confirmed project deletion** — complete. Added confirmation in the UI, safe in-app upload path checks, staged cleanup with rollback restoration, and explicit cleanup/preserved-file results.
- **T004 — Drawing revisions and document management** — complete. Added normalized floor/revision metadata, project-scoped listing/download, unique storage per upload, and legacy JSON drawing compatibility.
- **T005 — Drawing viewing and manual measurement** — complete. Added PDF/image viewing controls, persisted page-specific calibration and geometry measurements, reviewer verification, and regression coverage.

### Requirement mapping

| Requirement | Plan items | Tasks | Current status |
|---|---|---|---|
| REQ-001 truthful dashboard | Phase 1.5, Phase 2 | T001, T002 | Implemented and tested |
| REQ-002 project create/edit | Phase 1.3, Phase 2 | T001, T002 | Implemented and tested |
| REQ-003 confirmed deletion | Phase 2 | T003 | Implemented and tested |
| REQ-004 drawing revisions/documents | Phase 3 | T004 | Implemented and tested |
| REQ-005 viewer/manual measurement | Phase 3 | T005 | Implemented and tested |

## Verification gates

- `python -m unittest discover -s tests -v`
- Exercise the root page and `/api/health`.
- Create, list, retrieve, update, and delete an isolated test project; reject invalid dates, floors, budget, progress, and status.
- Verify dashboard aggregation against known test records and verify unimplemented inventory/tasks/reports are reported as unavailable.
- Calculate a fixed takeoff fixture and confirm Excel export remains readable with expected sheets.
- Test migration against both a fresh database and a legacy project table containing existing data.
- Repeat each module's formula/API/UI checks before marking its phase done.

## Out of scope for the first slice

No claim that all 23 modules are complete. No certified structural design, inferred drawing dimensions, unsupported DWG handling, hard-coded grade-to-mix assumptions, authentication, payment processing, or fabricated inventory/progress/report data.
