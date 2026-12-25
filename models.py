from typing import Optional
from datetime import date, datetime, timezone
from sqlmodel import SQLModel, Field, Column, JSON

class Project(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(min_length=1, max_length=200)
    client: str = Field(default="", max_length=200)
    location: str = Field(default="", max_length=300)
    floors: int = Field(default=0, ge=0)
    contractor: str = Field(default="", max_length=200)
    engineer: str = Field(default="", max_length=200)
    project_type: str = Field(default="residential", max_length=32)
    status: str = Field(default="pending", max_length=32)
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    budget: float = Field(default=0, ge=0)
    progress: int = Field(default=0, ge=0, le=100)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    drawings: list = Field(default_factory=list, sa_column=Column(JSON))
    takeoff_input: dict = Field(default_factory=dict, sa_column=Column(JSON))
    results: dict = Field(default_factory=dict, sa_column=Column(JSON))

class DrawingDocument(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    filename: str = Field(max_length=255)
    category: str = Field(max_length=32)
    floor_label: str = Field(default="", max_length=80)
    revision_label: str = Field(max_length=80)
    stored_as: str
    uploaded_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    review_status: str = Field(default="review_required", max_length=32)
    analysis: dict = Field(default_factory=dict, sa_column=Column(JSON))

class DrawingScaleCalibration(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    drawing_document_id: int = Field(foreign_key="drawingdocument.id", index=True)
    page_number: int = Field(ge=1)
    point1: dict = Field(sa_column=Column(JSON))
    point2: dict = Field(sa_column=Column(JSON))
    known_distance: float = Field(gt=0)
    unit: str = Field(max_length=8)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class DrawingMeasurement(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    drawing_document_id: int = Field(foreign_key="drawingdocument.id", index=True)
    calibration_id: int = Field(foreign_key="drawingscalecalibration.id", index=True)
    page_number: int = Field(ge=1)
    measurement_type: str = Field(max_length=16)
    points: list = Field(sa_column=Column(JSON))
    depth: Optional[float] = Field(default=None, gt=0)
    unit: str = Field(max_length=8)
    value: float = Field(gt=0)
    verified: bool = Field(default=False)
    reviewer_name: str = Field(default="", max_length=120)
    reviewed_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class QuantityCalculation(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", index=True)
    calculation_type: str = Field(max_length=40)
    input_data: dict = Field(sa_column=Column(JSON))
    result_data: dict = Field(sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
