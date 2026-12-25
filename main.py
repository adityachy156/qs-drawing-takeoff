import os
import mimetypes
import math
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Literal, Optional
from uuid import uuid4
import pymupdf as fitz
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.responses import FileResponse, HTMLResponse, Response, StreamingResponse
from sqlalchemy import inspect, text
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import SQLModel, Session, create_engine, select
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from models import DrawingDocument, DrawingMeasurement, DrawingScaleCalibration, Project, QuantityCalculation
from engine import calculate
from calculators import calculate_site_clearance
from drawing import analyze
from excel import build_excel

BASE_DIR = Path(__file__).resolve().parent
load_dotenv()
db=os.getenv("DATABASE_URL","sqlite:///./qs_takeoff.db")
engine=create_engine(db,connect_args={"check_same_thread":False} if db.startswith("sqlite") else {})
SQLModel.metadata.create_all(engine)
PROJECT_ADDITIVE_COLUMNS = {
    "contractor": "VARCHAR NOT NULL DEFAULT ''",
    "engineer": "VARCHAR NOT NULL DEFAULT ''",
    "project_type": "VARCHAR NOT NULL DEFAULT 'residential'",
    "status": "VARCHAR NOT NULL DEFAULT 'pending'",
    "start_date": "DATE",
    "end_date": "DATE",
    "budget": "FLOAT NOT NULL DEFAULT 0",
    "progress": "INTEGER NOT NULL DEFAULT 0",
}

def ensure_project_schema(database_engine):
    existing = {column["name"] for column in inspect(database_engine).get_columns("project")}
    with database_engine.begin() as connection:
        for name, declaration in PROJECT_ADDITIVE_COLUMNS.items():
            if name not in existing:
                connection.execute(text(f'ALTER TABLE project ADD COLUMN "{name}" {declaration}'))

ensure_project_schema(engine)
app=FastAPI(title="CIVILPRO — Civil Engineering & Construction Management",version="1.0")
UPLOADS_DIR = Path(os.getenv("UPLOADS_DIR", BASE_DIR / "uploads")).expanduser()
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)

ProjectType = Literal["residential", "commercial", "industrial", "infrastructure"]
ProjectStatus = Literal["pending", "in_progress", "completed"]
DrawingCategory = Literal[
    "architectural",
    "structural",
    "foundation",
    "column",
    "beam",
    "slab",
    "electrical",
    "plumbing",
    "elevation",
    "section",
    "site layout",
    "schedule",
]

class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    client: str = Field(default="", max_length=200)
    location: str = Field(default="", max_length=300)
    floors: int = Field(default=0, ge=0)
    contractor: str = Field(default="", max_length=200)
    engineer: str = Field(default="", max_length=200)
    project_type: ProjectType = "residential"
    status: ProjectStatus = "pending"
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    budget: float = Field(default=0, ge=0)
    progress: int = Field(default=0, ge=0, le=100)

    @model_validator(mode="after")
    def validate_date_range(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("End date must be on or after start date")
        return self

class ProjectUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    client: Optional[str] = Field(default=None, max_length=200)
    location: Optional[str] = Field(default=None, max_length=300)
    floors: Optional[int] = Field(default=None, ge=0)
    contractor: Optional[str] = Field(default=None, max_length=200)
    engineer: Optional[str] = Field(default=None, max_length=200)
    project_type: Optional[ProjectType] = None
    status: Optional[ProjectStatus] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    budget: Optional[float] = Field(default=None, ge=0)
    progress: Optional[int] = Field(default=None, ge=0, le=100)

class DrawingPoint(BaseModel):
    x: float = Field(ge=0, allow_inf_nan=False)
    y: float = Field(ge=0, allow_inf_nan=False)

class DrawingCalibrationIn(BaseModel):
    page_number: int = Field(ge=1)
    point1: DrawingPoint
    point2: DrawingPoint
    known_distance: float = Field(gt=0, allow_inf_nan=False)
    unit: Literal["mm", "cm", "m", "in", "ft"]

    @model_validator(mode="after")
    def validate_points(self):
        if self.point1 == self.point2:
            raise ValueError("Calibration points must be different")
        return self

class DrawingMeasurementIn(BaseModel):
    calibration_id: int = Field(gt=0)
    measurement_type: Literal["length", "area", "volume"]
    points: list[DrawingPoint] = Field(min_length=2, max_length=1000)
    depth: Optional[float] = Field(default=None, gt=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def validate_shape(self):
        required_points = 2 if self.measurement_type == "length" else 3
        if len(self.points) < required_points:
            raise ValueError(
                f"{self.measurement_type.title()} measurements need at least {required_points} points"
            )
        if self.measurement_type == "volume" and self.depth is None:
            raise ValueError("Volume measurements require a depth")
        if self.measurement_type != "volume" and self.depth is not None:
            raise ValueError("Depth is only valid for volume measurements")
        return self

class DrawingMeasurementReviewIn(BaseModel):
    verified: bool
    reviewer_name: Optional[str] = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def validate_reviewer(self):
        if self.verified and not (self.reviewer_name or "").strip():
            raise ValueError("Reviewer name is required when verifying a measurement")
        return self

class SiteClearanceAreaIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    floor_label: str = Field(default="", max_length=80)
    room_label: str = Field(default="", max_length=80)
    length: float = Field(gt=0, le=1_000_000, allow_inf_nan=False)
    width: float = Field(gt=0, le=1_000_000, allow_inf_nan=False)
    quantity: int = Field(default=1, ge=1, le=100000)
    unit: Literal["m", "ft"]

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Area name cannot be blank")
        return value

class SiteClearanceIn(BaseModel):
    areas: list[SiteClearanceAreaIn] = Field(min_length=1, max_length=500)
    wastage_percent: float = Field(default=0, ge=0, le=100, allow_inf_nan=False)

@app.get("/",response_class=HTMLResponse)
def home(): return (BASE_DIR / "index.html").read_text()

@app.get("/api/health")
def health(): return {"status":"ok"}

@app.get("/api/dashboard")
def dashboard():
    with Session(engine) as session:
        projects = session.exec(select(Project)).all()
        drawing_documents = session.exec(select(DrawingDocument)).all()

    status_counts = {
        "total": len(projects),
        "ongoing": sum(project.status == "in_progress" for project in projects),
        "completed": sum(project.status == "completed" for project in projects),
        "pending": sum(project.status == "pending" for project in projects),
    }
    results = [project.results or {} for project in projects]
    totals = [result.get("totals") or {} for result in results]
    concrete_available = any(result.get("concrete") for result in results)
    steel_available = any(result.get("steel") for result in results)
    cost_available = any(result.get("priced_boq") for result in results)

    project_names = {project.id: project.name for project in projects}
    recent_drawings = []
    for drawing in drawing_documents:
        recent_drawings.append({
            "id": drawing.id,
            "project_id": drawing.project_id,
            "project_name": project_names.get(drawing.project_id, ""),
            "filename": drawing.filename,
            "category": drawing.category,
            "floor_label": drawing.floor_label,
            "revision_label": drawing.revision_label,
            "uploaded_at": drawing.uploaded_at.isoformat(),
            "review_status": drawing.review_status,
        })
    for project in projects:
        for index, drawing in enumerate(project.drawings or []):
            recent_drawings.append({
                "id": f"legacy-{index}",
                "project_id": project.id,
                "project_name": project.name,
                "filename": drawing.get("filename", ""),
                "category": drawing.get("category", ""),
                "floor_label": drawing.get("floor_label", ""),
                "revision_label": drawing.get("revision_label", "Unspecified"),
                "uploaded_at": drawing.get("uploaded_at"),
                "review_status": drawing.get("review_status", "review_required"),
            })
    recent_drawings.sort(key=lambda item: str(item["uploaded_at"] or ""), reverse=True)

    return {
        "project_counts": status_counts,
        "estimated_cost": {
            "value": round(sum(float(item.get("priced_boq_total", 0) or 0) for item in totals), 2),
            "available": cost_available,
        },
        "budget_total": round(sum(float(project.budget or 0) for project in projects), 2),
        "concrete_quantity_cft": {
            "value": round(sum(float(item.get("concrete_wet_cft", 0) or 0) for item in totals), 3),
            "available": concrete_available,
        },
        "steel_quantity_kg": {
            "value": round(sum(float(item.get("steel_kg", 0) or 0) for item in totals), 2),
            "available": steel_available,
        },
        "material_stock": {"value": None, "available": False},
        "pending_tasks": {"value": None, "available": False},
        "notifications": {"items": [], "available": False},
        "recent_reports": {"items": [], "available": False},
        "recent_drawings": recent_drawings[:8],
        "project_progress": [
            {"id": project.id, "name": project.name, "status": project.status, "progress": project.progress}
            for project in projects
        ],
    }

@app.post("/api/projects")
def create_project(x:ProjectIn):
    with Session(engine) as s:
        p=Project(**x.model_dump()); s.add(p); s.commit(); s.refresh(p); return p

@app.get("/api/projects")
def projects():
    with Session(engine) as s: return s.exec(select(Project)).all()

@app.put("/api/projects/{pid}")
def update_project(pid: int, updates: ProjectUpdate):
    changes = updates.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(422, "At least one project field is required")
    non_nullable = set(changes) - {"start_date", "end_date"}
    if any(changes[field] is None for field in non_nullable):
        raise HTTPException(422, "Project fields cannot be null")

    with Session(engine) as s:
        project = s.get(Project, pid)
        if not project:
            raise HTTPException(404, "Project not found")
        start_date = changes.get("start_date", project.start_date)
        end_date = changes.get("end_date", project.end_date)
        if start_date and end_date and end_date < start_date:
            raise HTTPException(422, "End date must be on or after start date")
        for field, value in changes.items():
            setattr(project, field, value)
        s.add(project)
        s.commit()
        s.refresh(project)
        return project

def _restore_staged_uploads(staged_files):
    restore_failures = []
    for original, staged in reversed(staged_files):
        if staged.exists():
            try:
                original.parent.mkdir(parents=True, exist_ok=True)
                staged.replace(original)
            except OSError:
                restore_failures.append(staged.name)
    return restore_failures

def _resolve_managed_upload(stored_as):
    if not isinstance(stored_as, str) or not stored_as:
        return None
    source = Path(stored_as)
    if not source.is_absolute():
        source = BASE_DIR / source
    try:
        resolved = source.resolve(strict=False)
        parent = source.parent.resolve(strict=False)
    except (OSError, RuntimeError) as error:
        raise HTTPException(500, "Could not safely validate a stored drawing path") from error
    uploads_root = UPLOADS_DIR.resolve()
    if source.is_symlink() or not resolved.is_relative_to(uploads_root) or not parent.is_relative_to(uploads_root):
        return None
    return resolved

@app.delete("/api/projects/{pid}")
def delete_project(pid: int):
    staged_files = []
    preserved_uploads = 0

    with Session(engine) as s:
        project = s.get(Project, pid)
        if not project:
            raise HTTPException(404, "Project not found")

        drawing_documents = s.exec(
            select(DrawingDocument).where(DrawingDocument.project_id == pid)
        ).all()
        upload_paths = set()
        drawing_entries = list(project.drawings or []) + [
            {"stored_as": drawing.stored_as} for drawing in drawing_documents
        ]
        for drawing in drawing_entries:
            stored_as = drawing.get("stored_as") if isinstance(drawing, dict) else None
            resolved = _resolve_managed_upload(stored_as)
            if resolved is None:
                preserved_uploads += 1
                continue
            if resolved.is_file():
                upload_paths.add(resolved)

        trash_dir = UPLOADS_DIR / ".trash"
        try:
            for source in upload_paths:
                trash_dir.mkdir(parents=True, exist_ok=True)
                staged = trash_dir / f"{uuid4().hex}_{source.name}"
                source.replace(staged)
                staged_files.append((source, staged))
        except OSError as error:
            restore_failures = _restore_staged_uploads(staged_files)
            detail = "Project deletion stopped; staged uploads were restored."
            if restore_failures:
                detail += f" Files still in uploads/.trash: {', '.join(restore_failures)}"
            raise HTTPException(500, detail) from error

        for drawing in drawing_documents:
            calibrations = s.exec(
                select(DrawingScaleCalibration).where(
                    DrawingScaleCalibration.drawing_document_id == drawing.id
                )
            ).all()
            for calibration in calibrations:
                measurements = s.exec(
                    select(DrawingMeasurement).where(
                        DrawingMeasurement.calibration_id == calibration.id
                    )
                ).all()
                for measurement in measurements:
                    s.delete(measurement)
                s.delete(calibration)
            s.delete(drawing)
        calculations = s.exec(
            select(QuantityCalculation).where(QuantityCalculation.project_id == pid)
        ).all()
        for calculation in calculations:
            s.delete(calculation)
        s.delete(project)
        try:
            s.commit()
        except SQLAlchemyError as error:
            s.rollback()
            restore_failures = _restore_staged_uploads(staged_files)
            detail = "Project deletion failed; staged uploads were restored."
            if restore_failures:
                detail += f" Files still in uploads/.trash: {', '.join(restore_failures)}"
            raise HTTPException(500, detail) from error

    cleanup_pending = []
    for _, staged in staged_files:
        try:
            staged.unlink()
        except OSError:
            cleanup_pending.append(staged.name)

    return {
        "status": "deleted",
        "project_id": pid,
        "uploads_removed": len(staged_files),
        "uploads_preserved": preserved_uploads,
        "cleanup_pending": cleanup_pending,
    }

@app.get("/api/projects/{pid}")
def get_project(pid:int):
    with Session(engine) as s:
        p=s.get(Project,pid)
        if not p: raise HTTPException(404,"Project not found")
        project_data = p.model_dump()
        project_data["drawings"] = _project_drawing_payloads(s, p)
        return project_data

def _project_drawing_payloads(session, project):
    drawings = []
    for index, drawing in enumerate(project.drawings or []):
        if not isinstance(drawing, dict):
            raise HTTPException(500, "Stored drawing metadata is invalid")
        legacy_id = f"legacy-{index}"
        payload = {
            **drawing,
            "id": legacy_id,
            "project_id": project.id,
            "floor_label": drawing.get("floor_label", ""),
            "revision_label": drawing.get("revision_label", "Unspecified"),
            "review_status": drawing.get("review_status", "review_required"),
            "download_url": f"/api/projects/{project.id}/drawings/{legacy_id}/file",
        }
        drawings.append(payload)

    documents = session.exec(
        select(DrawingDocument).where(DrawingDocument.project_id == project.id)
    ).all()
    for drawing in documents:
        payload = drawing.model_dump()
        payload["uploaded_at"] = drawing.uploaded_at.isoformat()
        payload["download_url"] = f"/api/projects/{project.id}/drawings/{drawing.id}/file"
        drawings.append(payload)
    drawings.sort(key=lambda item: str(item.get("uploaded_at") or ""), reverse=True)
    return drawings

@app.get("/api/projects/{pid}/drawings")
def list_project_drawings(pid: int):
    with Session(engine) as s:
        project = s.get(Project, pid)
        if not project:
            raise HTTPException(404, "Project not found")
        return _project_drawing_payloads(s, project)

@app.get("/api/projects/{pid}/drawings/{drawing_id}/file")
def download_project_drawing(pid: int, drawing_id: str):
    with Session(engine) as s:
        project = s.get(Project, pid)
        if not project:
            raise HTTPException(404, "Project not found")

        if drawing_id.startswith("legacy-"):
            try:
                index = int(drawing_id.removeprefix("legacy-"))
                drawing = project.drawings[index]
            except (ValueError, IndexError, TypeError):
                raise HTTPException(404, "Drawing not found")
            stored_as = drawing.get("stored_as") if isinstance(drawing, dict) else None
            filename = drawing.get("filename", "drawing") if isinstance(drawing, dict) else "drawing"
        else:
            try:
                document_id = int(drawing_id)
            except ValueError:
                raise HTTPException(404, "Drawing not found")
            drawing = s.get(DrawingDocument, document_id)
            if not drawing or drawing.project_id != pid:
                raise HTTPException(404, "Drawing not found")
            stored_as = drawing.stored_as
            filename = drawing.filename

        path = _resolve_managed_upload(stored_as)
        if path is None or not path.is_file():
            raise HTTPException(404, "Drawing file not found")
        filename = Path(str(filename).replace("\\", "/")).name or "drawing"

    media_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    return FileResponse(path, media_type=media_type, filename=filename)

def _owned_drawing(session: Session, pid: int, drawing_id: int):
    if not session.get(Project, pid):
        raise HTTPException(404, "Project not found")
    drawing = session.get(DrawingDocument, drawing_id)
    if not drawing or drawing.project_id != pid:
        raise HTTPException(404, "Drawing not found")
    path = _resolve_managed_upload(drawing.stored_as)
    if path is None or not path.is_file():
        raise HTTPException(404, "Drawing file not found")
    return drawing, path

def _validate_drawing_page(path: Path, page_number: int):
    if path.suffix.lower() == ".pdf":
        try:
            with fitz.open(path) as document:
                page_count = document.page_count
        except (fitz.FileDataError, RuntimeError) as error:
            raise HTTPException(422, "Drawing PDF could not be opened") from error
        if page_number > page_count:
            raise HTTPException(404, "Drawing page not found")
        return
    if path.suffix.lower() not in {".png", ".jpg", ".jpeg"}:
        raise HTTPException(415, "Viewing and measurement support PDF and image drawings only")
    if page_number != 1:
        raise HTTPException(404, "Drawing page not found")

def _calibration_payload(calibration: DrawingScaleCalibration, drawing: DrawingDocument):
    payload = calibration.model_dump()
    payload.update({
        "created_at": calibration.created_at.isoformat(),
        "source_drawing": drawing.filename,
        "source_revision": drawing.revision_label,
    })
    return payload

def _measurement_payload(measurement: DrawingMeasurement, drawing: DrawingDocument):
    payload = measurement.model_dump()
    payload.update({
        "created_at": measurement.created_at.isoformat(),
        "reviewed_at": measurement.reviewed_at.isoformat() if measurement.reviewed_at else None,
        "source_drawing": drawing.filename,
        "source_revision": drawing.revision_label,
    })
    return payload

@app.get("/api/projects/{pid}/drawings/{drawing_id}/pages/{page_number}")
def render_drawing_page(pid: int, drawing_id: int, page_number: int):
    with Session(engine) as session:
        drawing, path = _owned_drawing(session, pid, drawing_id)
        if path.suffix.lower() != ".pdf":
            raise HTTPException(415, "PDF page rendering is only available for PDF drawings")
        try:
            with fitz.open(path) as document:
                if page_number < 1 or page_number > document.page_count:
                    raise HTTPException(404, "Drawing page not found")
                page = document.load_page(page_number - 1)
                bounds = page.rect
                if bounds.width <= 0 or bounds.height <= 0:
                    raise HTTPException(422, "Drawing page has invalid dimensions")
                scale = min(
                    1.5,
                    3000 / max(bounds.width, bounds.height),
                    math.sqrt(9_000_000 / (bounds.width * bounds.height)),
                )
                image = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False).tobytes("png")
        except (fitz.FileDataError, RuntimeError) as error:
            raise HTTPException(422, "Drawing PDF page could not be rendered") from error
    return Response(content=image, media_type="image/png")

@app.get("/api/projects/{pid}/drawings/{drawing_id}/preview")
def preview_drawing_image(pid: int, drawing_id: int):
    with Session(engine) as session:
        drawing, path = _owned_drawing(session, pid, drawing_id)
        media_type = mimetypes.guess_type(drawing.filename)[0] or ""
        if media_type not in {"image/png", "image/jpeg"}:
            raise HTTPException(415, "Inline preview is only available for image drawings")
    return FileResponse(path, media_type=media_type)

@app.get("/api/projects/{pid}/drawings/{drawing_id}/measurements")
def list_drawing_measurements(pid: int, drawing_id: int):
    with Session(engine) as session:
        drawing, path = _owned_drawing(session, pid, drawing_id)
        calibrations = session.exec(
            select(DrawingScaleCalibration)
            .where(DrawingScaleCalibration.drawing_document_id == drawing_id)
            .order_by(DrawingScaleCalibration.created_at)
        ).all()
        measurements = session.exec(
            select(DrawingMeasurement)
            .where(DrawingMeasurement.drawing_document_id == drawing_id)
            .order_by(DrawingMeasurement.created_at)
        ).all()
        return {
            "calibrations": [_calibration_payload(item, drawing) for item in calibrations],
            "measurements": [_measurement_payload(item, drawing) for item in measurements],
        }

@app.post("/api/projects/{pid}/drawings/{drawing_id}/calibrations")
def create_drawing_calibration(pid: int, drawing_id: int, data: DrawingCalibrationIn):
    with Session(engine) as session:
        drawing, path = _owned_drawing(session, pid, drawing_id)
        _validate_drawing_page(path, data.page_number)
        pixel_distance = math.hypot(
            data.point2.x - data.point1.x,
            data.point2.y - data.point1.y,
        )
        if pixel_distance == 0:
            raise HTTPException(422, "Calibration points must be different")
        calibration = DrawingScaleCalibration(
            drawing_document_id=drawing_id,
            page_number=data.page_number,
            point1=data.point1.model_dump(),
            point2=data.point2.model_dump(),
            known_distance=data.known_distance,
            unit=data.unit,
        )
        session.add(calibration)
        session.commit()
        session.refresh(calibration)
        return _calibration_payload(calibration, drawing)

@app.post("/api/projects/{pid}/drawings/{drawing_id}/measurements")
def create_drawing_measurement(pid: int, drawing_id: int, data: DrawingMeasurementIn):
    with Session(engine) as session:
        drawing, path = _owned_drawing(session, pid, drawing_id)
        calibration = session.get(DrawingScaleCalibration, data.calibration_id)
        if not calibration or calibration.drawing_document_id != drawing_id:
            raise HTTPException(404, "Scale calibration not found")
        _validate_drawing_page(path, calibration.page_number)
        calibration_points = (calibration.point1, calibration.point2)
        reference_pixels = math.dist(
            (calibration_points[0]["x"], calibration_points[0]["y"]),
            (calibration_points[1]["x"], calibration_points[1]["y"]),
        )
        if reference_pixels == 0:
            raise HTTPException(422, "Scale calibration has invalid reference points")
        unit_per_pixel = calibration.known_distance / reference_pixels
        points = [point.model_dump() for point in data.points]
        if data.measurement_type == "length":
            pixel_measure = math.dist(
                (points[0]["x"], points[0]["y"]),
                (points[1]["x"], points[1]["y"]),
            )
            value = pixel_measure * unit_per_pixel
        else:
            double_area = sum(
                point["x"] * points[(index + 1) % len(points)]["y"]
                - points[(index + 1) % len(points)]["x"] * point["y"]
                for index, point in enumerate(points)
            )
            area = abs(double_area) / 2 * unit_per_pixel ** 2
            value = area * data.depth if data.measurement_type == "volume" else area
        if not math.isfinite(value) or value <= 0:
            raise HTTPException(422, "Measurement points must describe a non-zero, finite quantity")
        measurement = DrawingMeasurement(
            drawing_document_id=drawing_id,
            calibration_id=calibration.id,
            page_number=calibration.page_number,
            measurement_type=data.measurement_type,
            points=points,
            depth=data.depth,
            unit=calibration.unit,
            value=value,
        )
        session.add(measurement)
        session.commit()
        session.refresh(measurement)
        return _measurement_payload(measurement, drawing)

@app.patch("/api/projects/{pid}/drawings/{drawing_id}/measurements/{measurement_id}/review")
def review_drawing_measurement(
    pid: int,
    drawing_id: int,
    measurement_id: int,
    data: DrawingMeasurementReviewIn,
):
    with Session(engine) as session:
        drawing, _ = _owned_drawing(session, pid, drawing_id)
        measurement = session.get(DrawingMeasurement, measurement_id)
        if not measurement or measurement.drawing_document_id != drawing_id:
            raise HTTPException(404, "Measurement not found")
        measurement.verified = data.verified
        measurement.reviewer_name = (data.reviewer_name or "").strip() if data.verified else ""
        measurement.reviewed_at = datetime.now(timezone.utc) if data.verified else None
        session.add(measurement)
        session.commit()
        session.refresh(measurement)
        return _measurement_payload(measurement, drawing)

@app.post("/api/projects/{pid}/drawings")
async def upload(
    pid: int,
    category: DrawingCategory = Form(...),
    revision_label: str = Form(..., min_length=1, max_length=80),
    floor_label: str = Form(default="", max_length=80),
    file: UploadFile = File(...),
):
    with Session(engine) as s:
        p=s.get(Project,pid)
        if not p: raise HTTPException(404,"Project not found")
        revision_label = revision_label.strip()
        floor_label = floor_label.strip()
        if not revision_label:
            raise HTTPException(422, "Revision label is required")
        ext=Path(file.filename or "").suffix.lower()
        if ext not in [".pdf",".png",".jpg",".jpeg",".dxf"]: raise HTTPException(400,"Supported: PDF, PNG, JPG, DXF")
        raw=await file.read()
        if len(raw)>25*1024*1024: raise HTTPException(413,"File limit is 25 MB")
        original_filename = Path((file.filename or "drawing").replace("\\", "/")).name
        dest=UPLOADS_DIR/f"p{pid}_{uuid4().hex}{ext}"
        dest.write_bytes(raw)
        result=analyze(dest,category)
        drawing = DrawingDocument(
            project_id=pid,
            filename=original_filename,
            category=category,
            floor_label=floor_label,
            revision_label=revision_label,
            stored_as=str(dest),
            uploaded_at=datetime.now(timezone.utc),
            review_status="review_required",
            analysis=result,
        )
        s.add(drawing)
        try:
            s.commit()
        except SQLAlchemyError as error:
            s.rollback()
            try:
                dest.unlink()
            except OSError as cleanup_error:
                raise HTTPException(
                    500,
                    f"Drawing metadata could not be saved; upload file remains as {dest.name}.",
                ) from cleanup_error
            raise HTTPException(500, "Drawing metadata could not be saved; uploaded file was removed.") from error
        s.refresh(drawing)
        drawing_payload = drawing.model_dump()
        drawing_payload["uploaded_at"] = drawing.uploaded_at.isoformat()
        drawing_payload["download_url"] = f"/api/projects/{pid}/drawings/{drawing.id}/file"
        return {**result, "drawing": drawing_payload}
@app.post("/api/projects/{pid}/takeoff")
def takeoff(pid:int,data:dict):
    result=calculate(data)
    with Session(engine) as s:
        p=s.get(Project,pid)
        if not p: raise HTTPException(404,"Project not found")
        p.takeoff_input=data; p.results=result; s.add(p); s.commit()
    return result

def _quantity_calculation_payload(calculation: QuantityCalculation):
    payload = calculation.model_dump()
    payload["created_at"] = calculation.created_at.isoformat()
    return payload

@app.get("/api/projects/{pid}/calculations")
def list_project_calculations(pid: int):
    with Session(engine) as session:
        if not session.get(Project, pid):
            raise HTTPException(404, "Project not found")
        calculations = session.exec(
            select(QuantityCalculation)
            .where(QuantityCalculation.project_id == pid)
            .order_by(QuantityCalculation.created_at.desc())
        ).all()
        return [_quantity_calculation_payload(item) for item in calculations]

@app.post("/api/projects/{pid}/calculators/site-clearance")
def create_site_clearance_calculation(pid: int, data: SiteClearanceIn):
    input_data = data.model_dump()
    result = calculate_site_clearance(input_data)
    with Session(engine) as session:
        if not session.get(Project, pid):
            raise HTTPException(404, "Project not found")
        calculation = QuantityCalculation(
            project_id=pid,
            calculation_type="site_clearance",
            input_data=input_data,
            result_data=result,
        )
        session.add(calculation)
        session.commit()
        session.refresh(calculation)
        return _quantity_calculation_payload(calculation)

@app.get("/api/projects/{pid}/excel")
def excel(pid:int):
    with Session(engine) as s:
        p=s.get(Project,pid)
        if not p: raise HTTPException(404,"Project not found")
        if not p.results: raise HTTPException(400,"Calculate takeoff first")
        bio=build_excel(p,p.results)
    return StreamingResponse(bio,media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition":f'attachment; filename="QS_Project_{pid}_Quantity_Report.xlsx"'})
