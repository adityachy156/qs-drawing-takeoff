# CIVILPRO Architecture Index

## Implementation Guide

This index is not the full contract. Do not implement from this file alone; follow the listed artifact paths below.

### Global artifacts

- `unit_graph.yaml` — all implementation workers: current external entry points, source anchors, call dependencies, and API signatures.
- `migration_boundary.yaml` — all implementation workers: the phased runtime scope and files to preserve; do not infer scope from source anchors.
- `wire_contracts.yaml` — workers changing UI/API behavior: preserve HTTP paths, payloads, errors, and file response formats.
- `shared_modules.yaml` — workers touching code used by multiple units; currently no cross-unit source module is recorded.
- `cross_unit_state.yaml` — workers changing project state; currently no implicit cross-unit session/thread state is present.
- `project-structure.md`, `tech-stack.md`, `data-model.md` — implementation and planning context for existing layers, dependencies, and persisted fields.
- `seams.yaml` is intentionally absent: no partial migration boundary or frozen legacy service was found.

### Unit: `web-dashboard`

- External trigger: `GET /`, with browser actions calling the dashboard and project REST APIs.
- Must read `units/web-dashboard/behavior.yaml` for page states, API interactions, and user-visible errors.
- Must read `units/web-dashboard/bindings.yaml` for the root-page route and existing DOM/event wiring.
- Must read `units/web-dashboard/unit_decomposition.yaml` for advisory split candidates only (`commit: false`).
- Relevant global rows: `wire_contracts.yaml` rows for `web-dashboard`; `cross_unit_state.yaml` flows touching this unit; `shared_modules.yaml` rows used by this unit.
- Before DONE report: artifact paths read, preserved page interactions, unresolved/deferred modules, browser and API evidence.

### Unit: `http-api`

- External trigger: HTTP routes `/api/health`, `/api/dashboard`, `/api/projects`, `/api/projects/{pid}`, `/api/projects/{pid}/drawings`, `/api/projects/{pid}/drawings/{drawing_id}/file`, `/api/projects/{pid}/takeoff`, and `/api/projects/{pid}/excel`; project updates/deletion use `PUT`/`DELETE /api/projects/{pid}`.
- Must read `units/http-api/behavior.yaml` for validation, persistence, project-scoped drawing listing/download, upload, calculation, and error behavior.
- Must read `units/http-api/bindings.yaml` for FastAPI route declarations and runtime configuration.
- Must read `units/http-api/unit_decomposition.yaml` for advisory split candidates only (`commit: false`).
- Relevant global rows: `wire_contracts.yaml` rows for `http-api`; shared module rows where `used_by_units` includes `http-api`; state flows where writer/reader is `http-api`.
- Before DONE report: artifact paths read, preserved API contracts, unresolved/deferred contracts, tests and runtime evidence.
