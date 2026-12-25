# Existing Data Model

## Entity: `Project` (`models.py`)

SQLite table name is SQLModel's `project`. It has an integer primary key and no declared relationships.

| Field | Type/default | Storage/meaning |
|---|---|---|
| `id` | optional integer, primary key | Database identifier |
| `name` | string, required | Project name |
| `client` | string, default empty | Client display name |
| `location` | string, default empty | Project location |
| `floors` | integer, default `0` | Non-negative floors above ground |
| `contractor` | string, default empty | Contractor display name |
| `engineer` | string, default empty | Engineer display name |
| `project_type` | string, default `residential` | `residential`, `commercial`, `industrial`, or `infrastructure` |
| `status` | string, default `pending` | `pending`, `in_progress`, or `completed` |
| `start_date` | nullable date | Planned project start |
| `end_date` | nullable date | Planned project end |
| `budget` | float, default `0` | Non-negative project budget |
| `progress` | integer, default `0` | Project progress, 0–100 |
| `created_at` | timezone-aware datetime, default current UTC time | Creation timestamp |
| `drawings` | JSON list, default empty | Legacy upload metadata retained for backwards compatibility |
| `takeoff_input` | JSON object, default empty | Last submitted calculation input |
| `results` | JSON object, default empty | Last calculated output |

Database configuration defaults to local SQLite URL `sqlite:///./qs_takeoff.db`, with `DATABASE_URL` override. Tables are created at application import/startup via `SQLModel.metadata.create_all`; `ensure_project_schema` additively adds the new project columns to an existing `project` table.

Existing `drawings`, `takeoff_input`, and `results` fields remain JSON columns. New drawing uploads are stored as normalized `drawingdocument` rows; older JSON drawing records remain readable and downloadable through a project-scoped compatibility path.

## Entity: `DrawingDocument` (`models.py`)

| Field | Type/default | Storage/meaning |
|---|---|---|
| `id` | optional integer, primary key | Drawing document identifier |
| `project_id` | integer foreign key, indexed | Owning project; list and file routes enforce this scope |
| `filename` | string, max 255 | Sanitized client-visible filename |
| `category` | string, max 32 | Validated drawing category |
| `floor_label` | string, default empty, max 80 | User-entered floor/level; no floor is inferred |
| `revision_label` | string, required, max 80 | User-entered drawing revision |
| `stored_as` | string | Generated internal upload path, validated under `uploads/` before file access |
| `uploaded_at` | timezone-aware datetime, default current UTC time | Upload timestamp |
| `review_status` | string, default `review_required` | Analysis requires user review |
| `analysis` | JSON object, default empty | Drawing analyzer response |

`SQLModel.metadata.create_all` creates the additive drawing table for existing databases. Project deletion explicitly removes associated document rows and applies the same managed-upload containment rules to both normalized documents and legacy JSON records.

## Entity: `DrawingScaleCalibration` (`models.py`)

| Field | Type/default | Storage/meaning |
|---|---|---|
| `id` | optional integer, primary key | Calibration identifier |
| `drawing_document_id` | integer foreign key, indexed | Owning normalized drawing revision |
| `page_number` | integer, 1-based | PDF page, or page 1 for an image |
| `point1`, `point2` | JSON points | User-selected source-image pixel coordinates |
| `known_distance` | positive float | User-entered real distance between the points |
| `unit` | `mm`, `cm`, `m`, `in`, or `ft` | Length unit used by measurements based on this calibration |
| `created_at` | timezone-aware datetime | Calibration creation time |

Each calibration is page-specific. Coordinates and distance are retained; no scale is inferred from drawing metadata.

## Entity: `DrawingMeasurement` (`models.py`)

| Field | Type/default | Storage/meaning |
|---|---|---|
| `id` | optional integer, primary key | Measurement identifier |
| `drawing_document_id` | integer foreign key, indexed | Source drawing revision |
| `calibration_id` | integer foreign key, indexed | Page-specific calibration used |
| `page_number` | integer, 1-based | Source page |
| `measurement_type` | `length`, `area`, or `volume` | Geometry calculation type |
| `points` | JSON list | User-selected source-image pixel coordinates |
| `depth` | nullable positive float | User-entered depth in the calibration unit for volume |
| `unit` | length unit | Base length unit; area and volume use its square or cube |
| `value` | positive float | Calculated result from the stored points and calibration |
| `verified` | boolean, default false | Explicit reviewer approval state |
| `reviewer_name`, `reviewed_at` | empty/nullable | Reviewer attribution and approval timestamp |
| `created_at` | timezone-aware datetime | Measurement creation time |

Measurements are tied to the source drawing/revision through the normalized drawing foreign key, are unverified by default, and are deleted with their owning project/drawing records.
