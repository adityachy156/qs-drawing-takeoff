import os
import sqlite3
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import pymupdf as fitz
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session, SQLModel, select

import main
from calculators import calculate_site_clearance
from models import DrawingMeasurement, DrawingScaleCalibration, Project, QuantityCalculation


class CivilProAppTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        database_path = Path(self.temp_dir.name) / "test.db"
        self.original_uploads_dir = main.UPLOADS_DIR
        main.UPLOADS_DIR = Path(self.temp_dir.name) / "uploads"
        main.UPLOADS_DIR.mkdir()
        self.test_engine = create_engine(
            f"sqlite:///{database_path}",
            connect_args={"check_same_thread": False},
        )
        SQLModel.metadata.create_all(self.test_engine)
        main.ensure_project_schema(self.test_engine)
        self.original_engine = main.engine
        main.engine = self.test_engine
        self.client = TestClient(main.app)

    def tearDown(self):
        self.client.close()
        main.engine = self.original_engine
        main.UPLOADS_DIR = self.original_uploads_dir
        self.test_engine.dispose()
        self.temp_dir.cleanup()

    def create_project(self, **overrides):
        payload = {"name": "North Residence", **overrides}
        response = self.client.post("/api/projects", json=payload)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_health_and_civilpro_homepage(self):
        self.assertEqual(self.client.get("/api/health").json(), {"status": "ok"})
        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertIn("CIVILPRO", page.text)
        self.assertIn("Site clearance calculator", page.text)
        self.assertIn("Quantity takeoff", page.text)

    def test_project_creation_update_and_validation(self):
        project = self.create_project(
            floors=5,
            project_type="commercial",
            status="in_progress",
            progress=35,
            budget=1250000,
            start_date="2026-01-01",
            end_date="2026-12-31",
        )
        self.assertEqual(project["floors"], 5)
        self.assertEqual(project["status"], "in_progress")
        self.assertEqual(self.client.get("/api/projects").json()[0]["id"], project["id"])
        self.assertEqual(self.client.get(f"/api/projects/{project['id']}").json()["name"], "North Residence")

        updated = self.client.put(
            f"/api/projects/{project['id']}",
            json={"progress": 60, "engineer": "A. Engineer"},
        )
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertEqual(updated.json()["progress"], 60)
        self.assertEqual(updated.json()["engineer"], "A. Engineer")

        invalid_update = self.client.put(
            f"/api/projects/{project['id']}",
            json={"start_date": "2027-01-01"},
        )
        self.assertEqual(invalid_update.status_code, 422)
        self.assertEqual(
            self.client.post("/api/projects", json={"name": "Bad", "progress": 101}).status_code,
            422,
        )
        self.assertEqual(
            self.client.post(
                "/api/projects",
                json={"name": "Bad dates", "start_date": "2026-12-31", "end_date": "2026-01-01"},
            ).status_code,
            422,
        )

    def test_dashboard_uses_saved_takeoff_data_and_marks_unbuilt_domains(self):
        project = self.create_project(
            status="in_progress",
            progress=40,
            budget=500000,
        )
        result = self.client.post(
            f"/api/projects/{project['id']}/takeoff",
            json={
                "slabs": [{"id": "S1", "count": 1, "length_ft": 10, "width_ft": 10, "thickness_ft": 0.5}],
                "reinforcement": [
                    {"element": "Slab bars", "diameter_mm": 12, "number_of_bars": 10, "cut_length_m": 2}
                ],
                "rates": [{"description": "Concrete", "quantity": 10, "unit": "CFT", "rate": 12}],
            },
        )
        self.assertEqual(result.status_code, 200, result.text)

        dashboard = self.client.get("/api/dashboard")
        self.assertEqual(dashboard.status_code, 200, dashboard.text)
        data = dashboard.json()
        self.assertEqual(data["project_counts"], {"total": 1, "ongoing": 1, "completed": 0, "pending": 0})
        self.assertEqual(data["concrete_quantity_cft"], {"value": 50.0, "available": True})
        self.assertEqual(data["steel_quantity_kg"], {"value": 17.78, "available": True})
        self.assertEqual(data["estimated_cost"], {"value": 120.0, "available": True})
        self.assertEqual(data["budget_total"], 500000.0)
        self.assertEqual(data["material_stock"], {"value": None, "available": False})
        self.assertEqual(data["pending_tasks"], {"value": None, "available": False})
        self.assertFalse(data["recent_reports"]["available"])
        self.assertEqual(data["project_progress"][0]["progress"], 40)

    def test_site_clearance_converts_units_saves_history_and_cleans_up_with_project(self):
        project = self.create_project()
        other_project = self.create_project(name="Other project")
        response = self.client.post(
            f"/api/projects/{project['id']}/calculators/site-clearance",
            json={
                "wastage_percent": 10,
                "areas": [
                    {
                        "name": "North work zone",
                        "floor_label": "Ground",
                        "room_label": "North side",
                        "length": 10,
                        "width": 10,
                        "quantity": 2,
                        "unit": "ft",
                    },
                    {
                        "name": "Store yard",
                        "floor_label": "Ground",
                        "room_label": "Yard",
                        "length": 2,
                        "width": 3,
                        "quantity": 1,
                        "unit": "m",
                    },
                ],
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        calculation = response.json()
        self.assertEqual(calculation["calculation_type"], "site_clearance")
        self.assertAlmostEqual(calculation["result_data"]["measured_area_m2"], 24.5806)
        self.assertAlmostEqual(calculation["result_data"]["wastage_area_m2"], 2.4581)
        self.assertAlmostEqual(calculation["result_data"]["total_area_m2"], 27.0387)
        self.assertEqual(calculation["result_data"]["lines"][0]["floor_label"], "Ground")
        self.assertEqual(calculation["result_data"]["lines"][0]["input_unit"], "ft")
        self.assertIn("verify boundaries", calculation["result_data"]["review_note"])

        history = self.client.get(f"/api/projects/{project['id']}/calculations")
        self.assertEqual(history.status_code, 200, history.text)
        self.assertEqual([item["id"] for item in history.json()], [calculation["id"]])
        self.assertEqual(
            self.client.get(f"/api/projects/{other_project['id']}/calculations").json(),
            [],
        )
        with Session(self.test_engine) as session:
            saved = session.get(QuantityCalculation, calculation["id"])
            self.assertEqual(saved.input_data["areas"][0]["room_label"], "North side")

        deleted = self.client.delete(f"/api/projects/{project['id']}")
        self.assertEqual(deleted.status_code, 200, deleted.text)
        self.assertEqual(
            self.client.get(f"/api/projects/{project['id']}/calculations").status_code,
            404,
        )
        with Session(self.test_engine) as session:
            self.assertIsNone(session.get(QuantityCalculation, calculation["id"]))

    def test_site_clearance_rejects_empty_or_invalid_dimensions(self):
        project = self.create_project()
        route = f"/api/projects/{project['id']}/calculators/site-clearance"
        self.assertEqual(self.client.post(route, json={"areas": []}).status_code, 422)
        for invalid_area in (
            {"name": "Blank dimensions", "length": 0, "width": 5, "unit": "m"},
            {"name": "Unreasonably large", "length": 1e300, "width": 5, "unit": "m"},
            {"name": "Bad unit", "length": 2, "width": 5, "unit": "yd"},
            {"name": " ", "length": 2, "width": 5, "unit": "m"},
        ):
            response = self.client.post(route, json={"areas": [invalid_area]})
            self.assertEqual(response.status_code, 422, response.text)
        self.assertEqual(self.client.get(f"/api/projects/{project['id']}/calculations").json(), [])

    def test_site_clearance_totals_round_after_aggregating_full_precision(self):
        area = {"name": "Zone", "length": 0.33335, "width": 1, "unit": "m"}
        result = calculate_site_clearance({
            "wastage_percent": 0,
            "areas": [{**area, "room_label": "", "floor_label": "", "quantity": 1} for _ in range(3)],
        })
        self.assertEqual(result["measured_area_m2"], 1.0001)
        self.assertEqual(result["total_area_m2"], 1.0001)

    def test_drawing_upload_uses_explicit_no_key_fallback_and_appears_on_dashboard(self):
        project = self.create_project()
        with patch.dict(os.environ, {"OPENAI_API_KEY": ""}):
            response = self.client.post(
                f"/api/projects/{project['id']}/drawings",
                data={"category": "architectural", "floor_label": "Ground", "revision_label": "A"},
                files={"file": ("../../plan.png", b"sample drawing bytes", "image/png")},
            )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["method"], "text fallback")

        record = self.client.get(f"/api/projects/{project['id']}").json()["drawings"][0]
        self.assertEqual(record["filename"], "plan.png")
        self.assertEqual(record["floor_label"], "Ground")
        self.assertEqual(record["revision_label"], "A")
        self.assertEqual(record["review_status"], "review_required")
        self.assertEqual(Path(record["stored_as"]).parent.resolve(), main.UPLOADS_DIR.resolve())
        downloaded = self.client.get(record["download_url"])
        self.assertEqual(downloaded.status_code, 200)
        self.assertEqual(downloaded.content, b"sample drawing bytes")
        dashboard = self.client.get("/api/dashboard").json()
        self.assertEqual(len(dashboard["recent_drawings"]), 1)
        self.assertEqual(dashboard["recent_drawings"][0]["filename"], "plan.png")
        self.assertTrue(dashboard["recent_drawings"][0]["uploaded_at"])

    def test_drawing_upload_rejects_unknown_category(self):
        project = self.create_project()
        response = self.client.post(
            f"/api/projects/{project['id']}/drawings",
            data={"category": "../../outside", "revision_label": "A"},
            files={"file": ("plan.png", b"sample drawing bytes", "image/png")},
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.client.get(f"/api/projects/{project['id']}").json()["drawings"], [])

    def test_drawing_revisions_are_project_scoped_and_downloadable(self):
        project = self.create_project()
        other_project = self.create_project(name="Other project")
        uploaded = []
        for revision, contents in (("A", b"revision A"), ("B", b"revision B")):
            response = self.client.post(
                f"/api/projects/{project['id']}/drawings",
                data={
                    "category": "architectural",
                    "floor_label": "Floor 1",
                    "revision_label": revision,
                },
                files={"file": ("plan.pdf", contents, "application/pdf")},
            )
            self.assertEqual(response.status_code, 200, response.text)
            uploaded.append(response.json()["drawing"])

        listing = self.client.get(f"/api/projects/{project['id']}/drawings")
        self.assertEqual(listing.status_code, 200, listing.text)
        self.assertEqual({drawing["revision_label"] for drawing in listing.json()}, {"A", "B"})
        self.assertEqual(self.client.get(f"/api/projects/{other_project['id']}/drawings").json(), [])
        self.assertEqual(
            self.client.get(
                f"/api/projects/{other_project['id']}/drawings/{uploaded[0]['id']}/file"
            ).status_code,
            404,
        )
        self.assertEqual(self.client.get(uploaded[0]["download_url"]).content, b"revision A")
        self.assertEqual(self.client.get(uploaded[1]["download_url"]).content, b"revision B")
        self.assertNotEqual(uploaded[0]["stored_as"], uploaded[1]["stored_as"])

    def test_drawing_list_keeps_legacy_project_records_downloadable(self):
        project = self.create_project()
        legacy_file = main.UPLOADS_DIR / "legacy.png"
        legacy_file.write_bytes(b"legacy drawing")
        with Session(self.test_engine) as session:
            record = session.get(Project, project["id"])
            record.drawings = [{
                "filename": "legacy.png",
                "category": "structural",
                "stored_as": str(legacy_file),
                "uploaded_at": "2026-01-01T00:00:00+00:00",
                "analysis": {"method": "legacy"},
            }]
            session.add(record)
            session.commit()

        listing = self.client.get(f"/api/projects/{project['id']}/drawings").json()
        self.assertEqual(listing[0]["id"], "legacy-0")
        self.assertEqual(self.client.get(listing[0]["download_url"]).content, b"legacy drawing")

    def test_pdf_viewer_calibration_measurements_and_review_state(self):
        project = self.create_project()
        pdf = fitz.open()
        pdf.new_page(width=200, height=200)
        pdf_bytes = pdf.tobytes()
        pdf.close()
        with patch.dict(os.environ, {"OPENAI_API_KEY": ""}):
            uploaded = self.client.post(
                f"/api/projects/{project['id']}/drawings",
                data={"category": "architectural", "revision_label": "C"},
                files={"file": ("plan.pdf", pdf_bytes, "application/pdf")},
            )
        self.assertEqual(uploaded.status_code, 200, uploaded.text)
        drawing_id = uploaded.json()["drawing"]["id"]
        drawing_url = f"/api/projects/{project['id']}/drawings/{drawing_id}"

        page = self.client.get(f"{drawing_url}/pages/1")
        self.assertEqual(page.status_code, 200, page.text)
        self.assertEqual(page.headers["content-type"], "image/png")
        self.assertTrue(page.content.startswith(b"\x89PNG\r\n\x1a\n"))

        calibration = self.client.post(
            f"{drawing_url}/calibrations",
            json={
                "page_number": 1,
                "point1": {"x": 0, "y": 0},
                "point2": {"x": 100, "y": 0},
                "known_distance": 10,
                "unit": "ft",
            },
        )
        self.assertEqual(calibration.status_code, 200, calibration.text)
        calibration_id = calibration.json()["id"]

        length = self.client.post(
            f"{drawing_url}/measurements",
            json={
                "calibration_id": calibration_id,
                "measurement_type": "length",
                "points": [{"x": 10, "y": 10}, {"x": 60, "y": 10}],
            },
        )
        self.assertEqual(length.status_code, 200, length.text)
        self.assertAlmostEqual(length.json()["value"], 5)
        self.assertEqual(length.json()["unit"], "ft")
        self.assertEqual(length.json()["source_revision"], "C")
        self.assertFalse(length.json()["verified"])

        area = self.client.post(
            f"{drawing_url}/measurements",
            json={
                "calibration_id": calibration_id,
                "measurement_type": "area",
                "points": [
                    {"x": 0, "y": 0},
                    {"x": 100, "y": 0},
                    {"x": 100, "y": 100},
                    {"x": 0, "y": 100},
                ],
            },
        )
        self.assertEqual(area.status_code, 200, area.text)
        self.assertAlmostEqual(area.json()["value"], 100)

        volume = self.client.post(
            f"{drawing_url}/measurements",
            json={
                "calibration_id": calibration_id,
                "measurement_type": "volume",
                "points": [
                    {"x": 0, "y": 0},
                    {"x": 100, "y": 0},
                    {"x": 100, "y": 100},
                    {"x": 0, "y": 100},
                ],
                "depth": 2,
            },
        )
        self.assertEqual(volume.status_code, 200, volume.text)
        self.assertAlmostEqual(volume.json()["value"], 200)

        measurement_id = length.json()["id"]
        review_url = f"{drawing_url}/measurements/{measurement_id}/review"
        self.assertEqual(
            self.client.patch(review_url, json={"verified": True}).status_code,
            422,
        )
        reviewed = self.client.patch(
            review_url,
            json={"verified": True, "reviewer_name": "QS Reviewer"},
        )
        self.assertEqual(reviewed.status_code, 200, reviewed.text)
        self.assertTrue(reviewed.json()["verified"])
        self.assertEqual(reviewed.json()["reviewer_name"], "QS Reviewer")

        persisted = self.client.get(f"{drawing_url}/measurements")
        self.assertEqual(persisted.status_code, 200, persisted.text)
        self.assertEqual(len(persisted.json()["calibrations"]), 1)
        self.assertEqual(len(persisted.json()["measurements"]), 3)
        self.assertTrue(persisted.json()["measurements"][0]["source_drawing"])

        deleted = self.client.delete(f"/api/projects/{project['id']}")
        self.assertEqual(deleted.status_code, 200, deleted.text)
        with Session(self.test_engine) as session:
            self.assertEqual(session.exec(select(DrawingScaleCalibration)).all(), [])
            self.assertEqual(session.exec(select(DrawingMeasurement)).all(), [])

    def test_image_preview_and_calibration_validation(self):
        project = self.create_project()
        page = fitz.open()
        image_bytes = page.new_page(width=200, height=100).get_pixmap().tobytes("png")
        page.close()
        with patch.dict(os.environ, {"OPENAI_API_KEY": ""}):
            uploaded = self.client.post(
                f"/api/projects/{project['id']}/drawings",
                data={"category": "architectural", "revision_label": "B"},
                files={"file": ("plan.png", image_bytes, "image/png")},
            )
        self.assertEqual(uploaded.status_code, 200, uploaded.text)
        drawing_id = uploaded.json()["drawing"]["id"]
        drawing_url = f"/api/projects/{project['id']}/drawings/{drawing_id}"
        preview = self.client.get(f"{drawing_url}/preview")
        self.assertEqual(preview.status_code, 200, preview.text)
        self.assertEqual(preview.headers["content-type"], "image/png")
        self.assertEqual(preview.content, image_bytes)
        invalid_calibration = self.client.post(
            f"{drawing_url}/calibrations",
            json={
                "page_number": 1,
                "point1": {"x": 20, "y": 20},
                "point2": {"x": 20, "y": 20},
                "known_distance": 3,
                "unit": "ft",
            },
        )
        self.assertEqual(invalid_calibration.status_code, 422)

    def test_measurement_requires_calibration_and_drawing_ownership(self):
        project = self.create_project()
        other_project = self.create_project(name="Other project")
        pdf = fitz.open()
        pdf.new_page()
        pdf_bytes = pdf.tobytes()
        pdf.close()
        with patch.dict(os.environ, {"OPENAI_API_KEY": ""}):
            uploaded = self.client.post(
                f"/api/projects/{project['id']}/drawings",
                data={"category": "architectural", "revision_label": "A"},
                files={"file": ("plan.pdf", pdf_bytes, "application/pdf")},
            )
        drawing_id = uploaded.json()["drawing"]["id"]
        drawing_url = f"/api/projects/{project['id']}/drawings/{drawing_id}"
        no_calibration = self.client.post(
            f"{drawing_url}/measurements",
            json={
                "calibration_id": 999,
                "measurement_type": "length",
                "points": [{"x": 0, "y": 0}, {"x": 20, "y": 0}],
            },
        )
        self.assertEqual(no_calibration.status_code, 404)
        self.assertEqual(
            self.client.get(
                f"/api/projects/{other_project['id']}/drawings/{drawing_id}/measurements"
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(f"{drawing_url}/pages/2").status_code,
            404,
        )

    def test_drawing_upload_requires_a_revision_label(self):
        project = self.create_project()
        response = self.client.post(
            f"/api/projects/{project['id']}/drawings",
            data={"category": "architectural"},
            files={"file": ("plan.png", b"sample drawing bytes", "image/png")},
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.client.get(f"/api/projects/{project['id']}/drawings").json(), [])

    def test_drawing_download_rejects_files_outside_managed_uploads(self):
        project = self.create_project()
        outside_file = Path(self.temp_dir.name) / "outside.pdf"
        outside_file.write_bytes(b"must not be served")
        with Session(self.test_engine) as session:
            drawing = main.DrawingDocument(
                project_id=project["id"],
                filename="outside.pdf",
                category="architectural",
                revision_label="A",
                stored_as=str(outside_file),
            )
            session.add(drawing)
            session.commit()

        listing = self.client.get(f"/api/projects/{project['id']}/drawings").json()
        self.assertEqual(self.client.get(listing[0]["download_url"]).status_code, 404)
        self.assertTrue(outside_file.is_file())

    def test_drawing_upload_removes_file_when_metadata_commit_fails(self):
        project = self.create_project()
        with patch.dict(os.environ, {"OPENAI_API_KEY": ""}):
            with patch.object(Session, "commit", side_effect=SQLAlchemyError("simulated commit failure")):
                response = self.client.post(
                    f"/api/projects/{project['id']}/drawings",
                    data={"category": "architectural", "revision_label": "A"},
                    files={"file": ("plan.png", b"sample drawing bytes", "image/png")},
                )
        self.assertEqual(response.status_code, 500)
        self.assertEqual(list(main.UPLOADS_DIR.glob(f"p{project['id']}_*")), [])
        self.assertEqual(self.client.get(f"/api/projects/{project['id']}/drawings").json(), [])

    def test_project_delete_removes_managed_upload_and_project_data(self):
        project = self.create_project()
        with patch.dict(os.environ, {"OPENAI_API_KEY": ""}):
            upload = self.client.post(
                f"/api/projects/{project['id']}/drawings",
                data={"category": "architectural", "revision_label": "A"},
                files={"file": ("plan.png", b"sample drawing bytes", "image/png")},
            )
        self.assertEqual(upload.status_code, 200, upload.text)
        details = self.client.get(f"/api/projects/{project['id']}").json()
        stored_file = Path(details["drawings"][0]["stored_as"])
        self.assertTrue(stored_file.is_file())

        deleted = self.client.delete(f"/api/projects/{project['id']}")
        self.assertEqual(deleted.status_code, 200, deleted.text)
        self.assertEqual(deleted.json()["status"], "deleted")
        self.assertEqual(deleted.json()["uploads_removed"], 1)
        self.assertEqual(deleted.json()["cleanup_pending"], [])
        self.assertFalse(stored_file.exists())
        self.assertEqual(self.client.get("/api/projects").json(), [])
        self.assertEqual(self.client.get("/api/dashboard").json()["project_counts"]["total"], 0)

    def test_project_delete_preserves_upload_paths_outside_managed_directory(self):
        project = self.create_project()
        outside_file = Path(self.temp_dir.name) / "not-managed.png"
        outside_file.write_bytes(b"keep this file")
        with Session(self.test_engine) as session:
            record = session.get(Project, project["id"])
            record.drawings = [{"filename": "outside.png", "stored_as": str(outside_file)}]
            session.add(record)
            session.commit()

        deleted = self.client.delete(f"/api/projects/{project['id']}")
        self.assertEqual(deleted.status_code, 200, deleted.text)
        self.assertEqual(deleted.json()["uploads_preserved"], 1)
        self.assertTrue(outside_file.is_file())

    def test_project_delete_restores_upload_when_database_commit_fails(self):
        project = self.create_project()
        with patch.dict(os.environ, {"OPENAI_API_KEY": ""}):
            upload = self.client.post(
                f"/api/projects/{project['id']}/drawings",
                data={"category": "architectural", "revision_label": "A"},
                files={"file": ("plan.png", b"sample drawing bytes", "image/png")},
            )
        self.assertEqual(upload.status_code, 200, upload.text)
        details = self.client.get(f"/api/projects/{project['id']}").json()
        stored_file = Path(details["drawings"][0]["stored_as"])

        with patch.object(Session, "commit", side_effect=SQLAlchemyError("simulated commit failure")):
            deleted = self.client.delete(f"/api/projects/{project['id']}")

        self.assertEqual(deleted.status_code, 500)
        self.assertIn("staged uploads were restored", deleted.json()["detail"])
        self.assertTrue(stored_file.is_file())
        self.assertEqual(self.client.get(f"/api/projects/{project['id']}").status_code, 200)

    def test_existing_excel_export_still_contains_expected_sheets(self):
        project = self.create_project()
        calculated = self.client.post(
            f"/api/projects/{project['id']}/takeoff",
            json={"footings": [{"id": "F1", "count": 1, "length_ft": 2, "width_ft": 2, "thickness_ft": 1}]},
        )
        self.assertEqual(calculated.status_code, 200, calculated.text)

        response = self.client.get(f"/api/projects/{project['id']}/excel")
        self.assertEqual(response.status_code, 200)
        dashboard = self.client.get("/api/dashboard").json()
        self.assertFalse(dashboard["estimated_cost"]["available"])
        workbook = load_workbook(BytesIO(response.content), read_only=True)
        self.assertIn("Summary", workbook.sheetnames)
        self.assertIn("Concrete", workbook.sheetnames)
        self.assertIn("Steel", workbook.sheetnames)
        self.assertIn("BOQ", workbook.sheetnames)

    def test_additive_migration_keeps_legacy_project_data(self):
        legacy_path = Path(self.temp_dir.name) / "legacy.db"
        connection = sqlite3.connect(legacy_path)
        connection.execute(
            """
            CREATE TABLE project (
                id INTEGER PRIMARY KEY,
                name VARCHAR NOT NULL,
                client VARCHAR NOT NULL DEFAULT '',
                location VARCHAR NOT NULL DEFAULT '',
                floors INTEGER NOT NULL DEFAULT 0,
                created_at DATETIME NOT NULL,
                drawings JSON NOT NULL,
                takeoff_input JSON NOT NULL,
                results JSON NOT NULL
            )
            """
        )
        connection.execute(
            "INSERT INTO project VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP, ?, ?, ?)",
            (7, "Legacy House", "Old Client", "Pune", 2, "[]", '{"footings":[]}', '{"totals":{}}'),
        )
        connection.commit()
        connection.close()

        legacy_engine = create_engine(f"sqlite:///{legacy_path}")
        try:
            SQLModel.metadata.create_all(legacy_engine)
            main.ensure_project_schema(legacy_engine)
            self.assertTrue(inspect(legacy_engine).has_table("drawingdocument"))
            with Session(legacy_engine) as session:
                project = session.get(Project, 7)
                self.assertIsNotNone(project)
                self.assertEqual(project.name, "Legacy House")
                self.assertEqual(project.client, "Old Client")
                self.assertEqual(project.takeoff_input, {"footings": []})
                self.assertEqual(project.status, "pending")
                self.assertEqual(project.project_type, "residential")
                self.assertEqual(project.budget, 0)
        finally:
            legacy_engine.dispose()


if __name__ == "__main__":
    unittest.main()
