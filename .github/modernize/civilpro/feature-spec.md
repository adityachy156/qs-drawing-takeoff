# CIVILPRO — Active Project Management Feature Specification

## Context

This specification covers the currently active dashboard/project-management slice. The existing drawing upload, takeoff, and Excel workflows remain in place. The complete domain roadmap is in `plan.md`; unimplemented domains are not acceptance claims for this slice.

## Requirements

### REQ-001 — Truthful dashboard summary

As a project user, I need the dashboard to summarize saved projects and takeoff data so I can see current work without relying on fabricated metrics.

Acceptance criteria:
- Counts for total, pending, ongoing, and completed projects are derived from persisted projects.
- Budget is derived from project budget fields; estimated cost/concrete/steel metrics are shown only when corresponding saved takeoff data exists.
- Progress and recent drawings are sourced from persisted records.
- Tasks, inventory, saved-report history, and notifications are explicitly unavailable until their source modules exist.

### REQ-002 — Project create and edit

As a project user, I need to create and update projects with common construction metadata.

Acceptance criteria:
- Project name, client, location, building type, floors, status, contractor, engineer, dates, budget, and progress are persisted.
- Validation rejects invalid status/type, negative floors/budget, progress outside 0–100, and end dates before start dates.
- Updates preserve fields omitted from a partial update.
- Existing project, drawing, and takeoff data remains readable after schema upgrade.

### REQ-003 — Confirmed project deletion

As a project user, I need to delete an unwanted project after explicit confirmation.

Acceptance criteria:
- The project list provides a delete action with a confirmation dialog naming the project and warning that its takeoff/project data will be removed.
- Deletion removes the project row and its stored uploads only when each upload path is verified to be inside the application uploads directory.
- Files outside the uploads directory are never deleted; any preserved/cleanup-pending files are reported in the API response.
- A database deletion failure restores staged upload files and returns an explicit error.
- Deleting a missing project returns 404; the dashboard and project list refresh after successful deletion.
- The UI does not report a successful deletion until the API transaction finishes.

### REQ-004 — Drawing revision and floor metadata

As a project user, I need drawings assigned to a category, floor, and revision so related documents can be reviewed and compared.

Acceptance criteria:
- Supported uploads retain the current extension and size checks.
- Each drawing record has project, category, floor, revision label, upload timestamp, and analysis review status.
- New uploads require an explicit revision label and allow an optional user-entered floor/level; no floor is inferred.
- Re-uploading a filename or revision creates a distinct stored record and does not overwrite an earlier upload.
- The project view can list and retrieve only its own drawing records; downloads validate ownership and containment under the managed uploads directory.
- Legacy JSON drawing records remain listable and downloadable without being destructively migrated.

### REQ-005 — Browser viewing and manual measurement

As a quantity surveyor, I need to view supported drawings and record explicitly calibrated measurements.

Acceptance criteria:
- PDF and image viewing supports zoom/pan/rotate in modern browsers.
- Scale calibration records the two known points, real distance, and unit before any scale-based measurement is allowed.
- Length, area, and volume measurements retain source drawing/revision, unit, value, and reviewer verification state.
- No scale-derived measurement is automatically treated as an approved quantity.

## Safety and compatibility constraints

- Keep database and workbook records for other projects unchanged.
- Never infer dimensions or structural data as part of deletion or dashboard aggregation.
- Upload paths are untrusted persisted data; enforce resolved-path containment before file operations.
- The endpoint is currently unauthenticated and local-workspace oriented; role-based authorization remains a later release requirement.
