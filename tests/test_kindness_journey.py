from datetime import datetime, timedelta, timezone
import csv
import sqlite3
import tempfile
import unittest
from contextlib import closing
from io import BytesIO, StringIO
from pathlib import Path
from unittest.mock import patch

from PIL import Image
import streamlit as st

import database
import kindness_service
import quest_service
from streamlit.testing.v1 import AppTest

import auth_service


class KindnessJourneyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_database_path = database.DATABASE_PATH
        database.DATABASE_PATH = Path(self.temp_dir.name) / "kindness_test.db"
        database.initialize_database()
        self.admin_id = database.create_first_administrator(
            "Admin", "admin@example.com", "test-password-hash"
        )
        if self.admin_id is None:
            raise RuntimeError("The test administrator could not be created.")
        self.teacher_id = self._create_user(
            "teacher", "teacher@example.com", "Teacher"
        )
        self.other_teacher_id = self._create_user(
            "teacher", "other-teacher@example.com", "Other Teacher"
        )
        self.organizer_id = self._create_user(
            "activity_organizer", "organizer@example.com", "Organizer"
        )
        self.other_organizer_id = self._create_user(
            "activity_organizer", "other-organizer@example.com", "Other Organizer"
        )
        self.student_id = self._create_user(
            "student", "student@example.com", "Student One"
        )
        self.other_student_id = self._create_user(
            "student", "other-student@example.com", "Student Two"
        )
        self.outsider_id = self._create_user(
            "student", "outsider@example.com", "Outsider"
        )
        self.class_id = database.create_class(
            self.teacher_id, "Community Class", "COMM101", "", "Community", "2026-2027"
        )
        self.other_class_id = database.create_class(
            self.other_teacher_id,
            "Other Class",
            "COMM102",
            "",
            "Community",
            "2026-2027",
        )
        class_code = database.get_class(self.class_id, self.teacher_id)["join_code"]
        database.join_class(self.student_id, class_code)
        database.join_class(self.other_student_id, class_code)
        self.event_id = quest_service.create_event(
            self.admin_id,
            "Community Event",
            "",
            self.organizer_id,
            True,
            True,
            True,
        )
        self.other_event_id = quest_service.create_event(
            self.admin_id,
            "Other Event",
            "",
            self.other_organizer_id,
            True,
            True,
            True,
        )
        self.no_reward_event_id = quest_service.create_event(
            self.admin_id,
            "No Reward Event",
            "",
            self.organizer_id,
            True,
            True,
            False,
        )

    def tearDown(self) -> None:
        database.DATABASE_PATH = self.original_database_path
        self.temp_dir.cleanup()

    def _create_user(self, role: str, email: str, full_name: str) -> int:
        return database.create_user(
            self.admin_id, email, full_name, "test-password-hash", role
        )

    @staticmethod
    def _date_window() -> tuple[str, str]:
        start = datetime.now(timezone.utc) + timedelta(days=2)
        end = start + timedelta(hours=4)
        return (
            start.isoformat(timespec="seconds").replace("+00:00", "Z"),
            end.isoformat(timespec="seconds").replace("+00:00", "Z"),
        )

    def _create_activity(self, actor_id: int, **overrides) -> int:
        starts_at, ends_at = self._date_window()
        values = {
            "actor_id": actor_id,
            "title": "Community clean-up",
            "description": "Take part in a community activity.",
            "category": "environment",
            "starts_at": starts_at,
            "ends_at": ends_at,
            "location": "Campus garden",
            "capacity": None,
            "eligibility": "Open to participants.",
            "xp_reward": 40,
            "gp_reward": 10,
            "requires_certificate": True,
            "class_id": self.class_id,
        }
        values.update(overrides)
        return kindness_service.create_activity(**values)

    @staticmethod
    def _png_bytes() -> bytes:
        buffer = BytesIO()
        Image.new("RGB", (4, 4), (32, 120, 80)).save(buffer, format="PNG")
        return buffer.getvalue()

    def test_registration_attendance_evidence_reward_and_certificate_lifecycle(self) -> None:
        activity_id = self._create_activity(
            self.teacher_id,
            capacity=2,
            title="Dọn dẹp vườn trường và bảo vệ môi trường",
        )
        with database._write_connection() as connection:
            connection.execute(
                "UPDATE users SET full_name = ? WHERE id = ?",
                ("Đỗ Nguyễn Minh Anh", self.student_id),
            )
        kindness_service.set_activity_status(self.teacher_id, activity_id, "published")
        registration_id = kindness_service.register_for_activity(
            self.student_id, activity_id
        )
        with self.assertRaisesRegex(ValueError, "already registered"):
            kindness_service.register_for_activity(self.student_id, activity_id)
        with self.assertRaises(PermissionError):
            kindness_service.register_for_activity(self.outsider_id, activity_id)

        with self.assertRaises(PermissionError):
            kindness_service.review_activity_registration(
                self.other_teacher_id, registration_id, True
            )
        kindness_service.review_activity_registration(
            self.teacher_id, registration_id, True
        )
        kindness_service.mark_activity_attendance(
            self.teacher_id, registration_id, True
        )
        absent_registration_id = kindness_service.register_for_activity(
            self.other_student_id, activity_id
        )
        kindness_service.review_activity_registration(
            self.teacher_id, absent_registration_id, True
        )
        kindness_service.mark_activity_attendance(
            self.teacher_id, absent_registration_id, False
        )
        with self.assertRaisesRegex(ValueError, "attendance"):
            kindness_service.submit_activity_evidence(
                self.other_student_id,
                absent_registration_id,
                "Could not attend.",
                "evidence.png",
                self._png_bytes(),
            )
        with self.assertRaises(ValueError):
            kindness_service.submit_activity_evidence(
                self.student_id,
                registration_id,
                "Not a valid image.",
                "proof.png",
                b"not-a-png",
            )
        kindness_service.submit_activity_evidence(
            self.student_id,
            registration_id,
            "Collected rubbish and sorted recyclables.",
            "evidence.png",
            self._png_bytes(),
        )
        with self.assertRaises(PermissionError):
            kindness_service.review_activity_evidence(
                self.student_id, registration_id, True, "Self-approval attempt."
            )
        with self.assertRaises(PermissionError):
            kindness_service.get_activity_evidence(
                self.other_student_id, registration_id
            )
        evidence = kindness_service.get_activity_evidence(
            self.teacher_id, registration_id
        )
        self.assertEqual(evidence["mime_type"], "image/png")
        self.assertEqual(evidence["data"], self._png_bytes())

        with self.assertRaises(ValueError):
            kindness_service.review_activity_evidence(
                self.teacher_id, registration_id, False, ""
            )
        starts_at, ends_at = self._date_window()
        with self.assertRaisesRegex(ValueError, "cannot change after registration"):
            kindness_service.update_activity(
                self.teacher_id,
                activity_id,
                "Changed reward",
                "Description",
                "environment",
                starts_at,
                ends_at,
                "Campus garden",
                2,
                "",
                50,
                10,
                True,
            )
        rejection = kindness_service.review_activity_evidence(
            self.teacher_id, registration_id, False, "Please add a clearer photo."
        )
        self.assertFalse(rejection["completed"])
        self.assertEqual(
            quest_service.get_player_profile(self.student_id)["total_xp"], 0
        )
        kindness_service.submit_activity_evidence(
            self.student_id,
            registration_id,
            "Added a clearer photo.",
            "evidence.png",
            self._png_bytes(),
        )
        result = kindness_service.review_activity_evidence(
            self.admin_id, registration_id, True, "Evidence checked."
        )
        self.assertEqual(result["xp_awarded"], 40)
        self.assertEqual(result["gp_awarded"], 10)
        self.assertIsNotNone(result["certificate_code"])
        self.assertEqual(
            quest_service.get_player_profile(self.student_id),
            {"total_xp": 40, "total_gp": 10, "level": 1},
        )
        with self.assertRaises(ValueError):
            kindness_service.review_activity_evidence(
                self.admin_id, registration_id, True, "Duplicate attempt."
            )
        self.assertEqual(
            quest_service.get_player_profile(self.student_id)["total_xp"], 40
        )
        starts_at, ends_at = self._date_window()
        with self.assertRaisesRegex(ValueError, "completed participants"):
            kindness_service.update_activity(
                self.teacher_id,
                activity_id,
                "Changed after completion",
                "Description",
                "environment",
                starts_at,
                ends_at,
                "Campus garden",
                2,
                "",
                40,
                10,
                True,
            )

        certificates = kindness_service.list_student_certificates(self.student_id)
        self.assertEqual(len(certificates), 1)
        verified = kindness_service.verify_certificate(result["certificate_code"])
        self.assertEqual(verified["recipient_name"], "Đỗ Nguyễn Minh Anh")
        self.assertEqual(
            verified["activity_title"],
            "Dọn dẹp vườn trường và bảo vệ môi trường",
        )
        self.assertIsNone(kindness_service.verify_certificate("invalid-code"))
        pdf_data = kindness_service.get_certificate_pdf(
            self.student_id, int(certificates[0]["id"])
        )
        self.assertTrue(pdf_data.startswith(b"%PDF"))
        from pypdf import PdfReader

        certificate_pdf = PdfReader(BytesIO(pdf_data), strict=True)
        self.assertEqual(len(certificate_pdf.pages), 1)
        certificate_text = certificate_pdf.pages[0].extract_text()
        self.assertIn("CHỨNG NHẬN HOÀN THÀNH", certificate_text)
        self.assertIn("Đỗ Nguyễn Minh Anh", certificate_text)
        self.assertIn("Dọn dẹp vườn trường và bảo vệ môi trường", certificate_text)
        self.assertIn(result["certificate_code"], certificate_text)
        history_script = (
            "from pages.modules.kindness import _render_student_history\n"
            f"_render_student_history({self.student_id})\n"
        )
        with patch.object(st, "download_button", wraps=st.download_button) as download:
            app = AppTest.from_string(history_script).run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(download.call_count, 1)
        self.assertEqual(download.call_args.args[0], "Tải chứng nhận PDF")
        self.assertEqual(download.call_args.kwargs["data"][:5], b"%PDF-")
        self.assertEqual(
            download.call_args.kwargs["file_name"],
            f"eduquest_certificate_{certificates[0]['id']}.pdf",
        )
        self.assertEqual(download.call_args.kwargs["mime"], "application/pdf")
        self.assertTrue(app.get("download_button")[0].proto.url.endswith(".pdf"))
        with self.assertRaises(PermissionError):
            kindness_service.get_certificate_pdf(
                self.other_student_id, int(certificates[0]["id"])
            )
        with self.assertRaises(PermissionError):
            kindness_service.get_activity_evidence(
                self.other_teacher_id, registration_id
            )

        history = quest_service.list_reward_transactions(self.student_id)
        self.assertEqual(history[0]["reward_type"], "Kindness Journey")
        admin_history = quest_service.list_admin_reward_transactions(self.admin_id)
        self.assertIn(
            "Kindness Journey", {row["reward_type"] for row in admin_history}
        )
        with closing(database.get_connection()) as connection:
            reward_count = connection.execute(
                "SELECT COUNT(*) FROM kindness_reward_transactions WHERE registration_id = ?",
                (registration_id,),
            ).fetchone()[0]
            achievement_keys = {
                row["achievement_key"]
                for row in connection.execute(
                    "SELECT achievement_key FROM player_achievements WHERE user_id = ?",
                    (self.student_id,),
                )
            }
        self.assertEqual(reward_count, 1)
        self.assertIn("kindness_first", achievement_keys)
        with database._write_connection() as connection:
            connection.execute(
                "UPDATE users SET full_name = ? WHERE id = ?",
                ('=HYPERLINK("https://example.invalid","Lê, Minh")', self.student_id),
            )
        csv_export = kindness_service.export_completed_participants_csv(
            self.teacher_id, activity_id
        )
        csv_rows = list(csv.reader(StringIO(csv_export.decode("utf-8-sig"))))
        self.assertEqual(csv_rows[1][0], '\'=HYPERLINK("https://example.invalid","Lê, Minh")')

    def test_teacher_and_organizer_scope_and_role_enforcement(self) -> None:
        teacher_activity_id = self._create_activity(self.teacher_id)
        other_teacher_activity_id = self._create_activity(
            self.other_teacher_id, class_id=self.other_class_id, title="Other class"
        )
        organizer_activity_id = self._create_activity(
            self.organizer_id, event_id=self.event_id, class_id=None
        )
        other_organizer_activity_id = self._create_activity(
            self.other_organizer_id,
            event_id=self.other_event_id,
            class_id=None,
            title="Other event",
        )

        self.assertEqual(
            kindness_service.get_activity_dashboard_stats(self.teacher_id)[
                "activity_count"
            ],
            1,
        )
        self.assertEqual(
            kindness_service.get_activity_dashboard_stats(self.organizer_id)[
                "activity_count"
            ],
            1,
        )
        self.assertEqual(
            kindness_service.get_activity_dashboard_stats(self.admin_id)[
                "activity_count"
            ],
            4,
        )
        self.assertEqual(
            {row["id"] for row in kindness_service.list_managed_activities(self.organizer_id)},
            {organizer_activity_id},
        )
        self.assertEqual(
            {row["id"] for row in kindness_service.list_managed_activities(self.teacher_id)},
            {teacher_activity_id},
        )
        with self.assertRaises(PermissionError):
            kindness_service.update_activity(
                self.other_teacher_id,
                teacher_activity_id,
                "Forbidden",
                "No access",
                "environment",
                *self._date_window(),
                "Somewhere",
                None,
                "",
                0,
                0,
                False,
            )
        with self.assertRaises(PermissionError):
            kindness_service.set_activity_status(
                self.organizer_id, other_organizer_activity_id, "published"
            )
        with self.assertRaises(PermissionError):
            self._create_activity(self.student_id)
        with self.assertRaises(PermissionError):
            self._create_activity(
                self.organizer_id, event_id=self.other_event_id, class_id=None
            )
        with self.assertRaises(PermissionError):
            self._create_activity(
                self.admin_id, event_id=self.event_id, class_id=None
            )

        no_reward_count = kindness_service.get_activity_dashboard_stats(
            self.organizer_id
        )["activity_count"]
        with self.assertRaises(PermissionError):
            self._create_activity(
                self.organizer_id,
                event_id=self.no_reward_event_id,
                class_id=None,
                xp_reward=10,
                gp_reward=0,
            )
        self.assertEqual(
            kindness_service.get_activity_dashboard_stats(self.organizer_id)[
                "activity_count"
            ],
            no_reward_count,
        )

    def test_registration_capacity_pause_resume_and_class_membership(self) -> None:
        activity_id = self._create_activity(self.teacher_id, capacity=1)
        with self.assertRaises(ValueError):
            kindness_service.register_for_activity(self.student_id, activity_id)
        kindness_service.set_activity_status(self.teacher_id, activity_id, "published")
        registration_id = kindness_service.register_for_activity(
            self.student_id, activity_id
        )
        with self.assertRaisesRegex(ValueError, "capacity"):
            kindness_service.register_for_activity(self.other_student_id, activity_id)
        kindness_service.set_activity_status(self.teacher_id, activity_id, "paused")
        with self.assertRaisesRegex(ValueError, "not accepting"):
            kindness_service.register_for_activity(self.other_student_id, activity_id)
        kindness_service.set_activity_status(self.teacher_id, activity_id, "published")
        self.assertEqual(
            kindness_service.list_student_activities(self.student_id)[0][
                "registration_id"
            ],
            registration_id,
        )
        self.assertNotIn(
            activity_id,
            {
                row["id"]
                for row in kindness_service.list_student_activities(self.outsider_id)
            },
        )

    def test_registration_cancellation_releases_capacity_and_blocks_later_changes(self) -> None:
        activity_id = self._create_activity(self.teacher_id, capacity=1)
        kindness_service.set_activity_status(self.teacher_id, activity_id, "published")
        cancelled_id = kindness_service.register_for_activity(
            self.student_id, activity_id
        )
        kindness_service.review_activity_registration(
            self.teacher_id, cancelled_id, True
        )
        kindness_service.cancel_activity_registration(self.student_id, cancelled_id)
        self.assertIsNotNone(
            kindness_service.list_student_activities(self.student_id)[0][
                "cancelled_at"
            ]
        )
        self.assertEqual(
            kindness_service.get_activity_dashboard_stats(self.teacher_id)[
                "registration_count"
            ],
            0,
        )
        with self.assertRaisesRegex(ValueError, "Cancelled registrations"):
            kindness_service.review_activity_registration(
                self.teacher_id, cancelled_id, True
            )
        with self.assertRaisesRegex(ValueError, "cancelled"):
            kindness_service.cancel_activity_registration(self.student_id, cancelled_id)

        reactivated_id = kindness_service.register_for_activity(
            self.student_id, activity_id
        )
        self.assertEqual(reactivated_id, cancelled_id)
        student_activity = kindness_service.list_student_activities(self.student_id)[0]
        self.assertIsNone(student_activity["cancelled_at"])
        self.assertEqual(student_activity["registration_status"], "pending")
        with closing(database.get_connection()) as connection:
            row_count = connection.execute(
                """
                SELECT COUNT(*) FROM kindness_activity_registrations
                WHERE activity_id = ? AND student_id = ?
                """,
                (activity_id, self.student_id),
            ).fetchone()[0]
            events = [
                row["event_type"]
                for row in connection.execute(
                    """
                    SELECT event_type FROM kindness_registration_history
                    WHERE registration_id = ? ORDER BY id
                    """,
                    (reactivated_id,),
                )
            ]
        self.assertEqual(row_count, 1)
        self.assertEqual(events, ["registered", "cancelled", "re_registered"])
        self.assertEqual(
            quest_service.get_player_profile(self.student_id)["total_xp"], 0
        )
        with self.assertRaisesRegex(ValueError, "capacity"):
            kindness_service.register_for_activity(self.other_student_id, activity_id)

        kindness_service.cancel_activity_registration(self.student_id, reactivated_id)
        replacement_id = kindness_service.register_for_activity(
            self.other_student_id, activity_id
        )
        kindness_service.review_activity_registration(
            self.teacher_id, replacement_id, True
        )
        kindness_service.mark_activity_attendance(
            self.teacher_id, replacement_id, True
        )
        with self.assertRaisesRegex(ValueError, "after attendance"):
            kindness_service.cancel_activity_registration(
                self.other_student_id, replacement_id
            )
        with self.assertRaisesRegex(ValueError, "capacity"):
            kindness_service.register_for_activity(self.student_id, activity_id)

    def test_ended_activity_cannot_accept_or_cancel_registrations(self) -> None:
        activity_id = self._create_activity(self.teacher_id)
        kindness_service.set_activity_status(self.teacher_id, activity_id, "published")
        registration_id = kindness_service.register_for_activity(
            self.student_id, activity_id
        )
        kindness_service.cancel_activity_registration(self.student_id, registration_id)
        kindness_service.set_activity_status(self.teacher_id, activity_id, "ended")
        with self.assertRaisesRegex(ValueError, "not accepting"):
            kindness_service.register_for_activity(self.other_student_id, activity_id)

    def test_registration_cannot_be_reactivated_after_start(self) -> None:
        activity_id = self._create_activity(self.teacher_id)
        kindness_service.set_activity_status(self.teacher_id, activity_id, "published")
        registration_id = kindness_service.register_for_activity(
            self.student_id, activity_id
        )
        kindness_service.cancel_activity_registration(self.student_id, registration_id)
        with database._write_connection() as connection:
            connection.execute(
                "UPDATE kindness_activities SET starts_at = ? WHERE id = ?",
                (
                    (datetime.now(timezone.utc) - timedelta(minutes=1))
                    .isoformat(timespec="seconds")
                    .replace("+00:00", "Z"),
                    activity_id,
                ),
            )
        with self.assertRaisesRegex(ValueError, "activity has started"):
            kindness_service.register_for_activity(self.student_id, activity_id)

    def test_registration_history_migration_backfills_idempotently(self) -> None:
        activity_id = self._create_activity(self.teacher_id)
        kindness_service.set_activity_status(self.teacher_id, activity_id, "published")
        registration_id = kindness_service.register_for_activity(
            self.student_id, activity_id
        )
        kindness_service.cancel_activity_registration(self.student_id, registration_id)
        with database._write_connection() as connection:
            connection.execute("DROP TABLE kindness_registration_history")

        database.initialize_database()
        database.initialize_database()
        with closing(database.get_connection()) as connection:
            events = [
                row["event_type"]
                for row in connection.execute(
                    """
                    SELECT event_type FROM kindness_registration_history
                    WHERE registration_id = ? ORDER BY id
                    """,
                    (registration_id,),
                )
            ]
        self.assertEqual(events, ["registered", "cancelled"])

    def test_pdf_evidence_requires_a_parseable_document(self) -> None:
        valid_pdf = BytesIO()
        Image.new("RGB", (4, 4), (32, 120, 80)).save(valid_pdf, format="PDF")
        name, mime_type, data = kindness_service._validate_evidence_file(
            "proof.pdf", valid_pdf.getvalue()
        )
        self.assertEqual((name, mime_type), ("proof.pdf", "application/pdf"))
        self.assertTrue(data.startswith(b"%PDF-"))
        for data in (b"", b"%PDF-1.4\n%%EOF", b"%PDF-" + b"x" * (5 * 1024 * 1024)):
            with self.subTest(data_length=len(data)), self.assertRaises(ValueError):
                kindness_service._validate_evidence_file("proof.pdf", data)

    def test_kindness_ui_renders_for_all_roles_and_student_can_cancel(self) -> None:
        script = (
            "from pages.modules.kindness import render\n"
            "render()\n"
        )
        for actor_id in (
            self.student_id,
            self.teacher_id,
            self.organizer_id,
            self.admin_id,
        ):
            with self.subTest(actor_id=actor_id):
                app = AppTest.from_string(script)
                app.session_state[auth_service.SESSION_USER_ID_KEY] = actor_id
                app.run()
                self.assertEqual(len(app.exception), 0)
                self.assertTrue(
                    any("Kindness Journey" in item.value for item in app.title)
                )

        activity_id = self._create_activity(self.teacher_id)
        kindness_service.set_activity_status(self.teacher_id, activity_id, "published")
        registration_id = kindness_service.register_for_activity(
            self.student_id, activity_id
        )
        app = AppTest.from_string(script)
        app.session_state[auth_service.SESSION_USER_ID_KEY] = self.student_id
        app.run()
        app.button(key=f"kindness_cancel_{registration_id}").click().run()
        self.assertEqual(len(app.exception), 0)
        self.assertIsNotNone(
            kindness_service.list_student_activities(self.student_id)[0][
                "cancelled_at"
            ]
        )
        app.button(key=f"kindness_reregister_{registration_id}").click().run()
        self.assertEqual(len(app.exception), 0)
        self.assertIsNone(
            kindness_service.list_student_activities(self.student_id)[0][
                "cancelled_at"
            ]
        )

        review_activity_id = self._create_activity(self.teacher_id)
        kindness_service.set_activity_status(
            self.teacher_id, review_activity_id, "published"
        )
        review_registration_id = kindness_service.register_for_activity(
            self.student_id, review_activity_id
        )
        app = AppTest.from_string(script)
        app.session_state[auth_service.SESSION_USER_ID_KEY] = self.student_id
        app.run()
        self.assertTrue(
            any("Đăng ký: Chờ duyệt" in item.value for item in app.markdown)
        )
        kindness_service.review_activity_registration(
            self.teacher_id, review_registration_id, True
        )
        kindness_service.mark_activity_attendance(
            self.teacher_id, review_registration_id, True
        )
        app.run()
        self.assertTrue(
            any("Điểm danh: Có mặt" in item.value for item in app.markdown)
        )
        kindness_service.submit_activity_evidence(
            self.student_id,
            review_registration_id,
            "Evidence awaiting review.",
            "proof.png",
            self._png_bytes(),
        )
        kindness_service.review_activity_evidence(
            self.teacher_id, review_registration_id, False, "Please add details."
        )
        app.run()
        self.assertTrue(
            any("Cần bổ sung minh chứng" in item.value for item in app.markdown)
        )
        kindness_service.submit_activity_evidence(
            self.student_id,
            review_registration_id,
            "Updated evidence.",
            "proof.png",
            self._png_bytes(),
        )
        kindness_service.review_activity_evidence(
            self.teacher_id, review_registration_id, True, "Verified."
        )
        app.run()
        self.assertEqual(len(app.exception), 0)
        self.assertTrue(
            any("Đã hoàn thành" in item.value for item in app.markdown)
        )

    def test_activity_can_be_edited_and_status_transitions_are_guarded(self) -> None:
        activity_id = self._create_activity(self.teacher_id)
        starts_at, ends_at = self._date_window()
        kindness_service.update_activity(
            self.teacher_id,
            activity_id,
            "Updated activity",
            "Updated details",
            "volunteering",
            starts_at,
            ends_at,
            "Community hall",
            25,
            "Students only",
            60,
            15,
            False,
        )
        with closing(database.get_connection()) as connection:
            row = connection.execute(
                "SELECT title, category, capacity, xp_reward FROM kindness_activities WHERE id = ?",
                (activity_id,),
            ).fetchone()
        self.assertEqual(row["title"], "Updated activity")
        self.assertEqual(row["category"], "volunteering")
        self.assertEqual(row["capacity"], 25)
        self.assertEqual(row["xp_reward"], 60)

        kindness_service.set_activity_status(self.teacher_id, activity_id, "published")
        kindness_service.set_activity_status(self.teacher_id, activity_id, "paused")
        kindness_service.set_activity_status(self.teacher_id, activity_id, "published")
        kindness_service.set_activity_status(self.teacher_id, activity_id, "ended")
        with self.assertRaisesRegex(ValueError, "cannot move"):
            kindness_service.set_activity_status(
                self.teacher_id, activity_id, "published"
            )
        with self.assertRaisesRegex(ValueError, "cannot be edited"):
            kindness_service.update_activity(
                self.teacher_id,
                activity_id,
                "Forbidden edit",
                "Details",
                "environment",
                starts_at,
                ends_at,
                "Somewhere",
                None,
                "",
                0,
                0,
                False,
            )

    def test_rejected_registration_and_evidence_do_not_award_rewards(self) -> None:
        activity_id = self._create_activity(self.teacher_id)
        kindness_service.set_activity_status(self.teacher_id, activity_id, "published")
        registration_id = kindness_service.register_for_activity(
            self.student_id, activity_id
        )
        with self.assertRaises(ValueError):
            kindness_service.review_activity_registration(
                self.teacher_id, registration_id, False, ""
            )
        kindness_service.review_activity_registration(
            self.teacher_id, registration_id, False, "Criteria were not met."
        )
        self.assertEqual(
            quest_service.get_player_profile(self.student_id)["total_xp"], 0
        )
        with self.assertRaises(ValueError):
            kindness_service.mark_activity_attendance(
                self.teacher_id, registration_id, True
            )

    def test_organizer_review_and_reward_permissions_are_separate(self) -> None:
        activity_id = self._create_activity(
            self.organizer_id, event_id=self.event_id, class_id=None
        )
        kindness_service.set_activity_status(
            self.organizer_id, activity_id, "published"
        )
        registration_id = kindness_service.register_for_activity(
            self.student_id, activity_id
        )
        kindness_service.review_activity_registration(
            self.organizer_id, registration_id, True
        )
        kindness_service.mark_activity_attendance(
            self.organizer_id, registration_id, True
        )
        kindness_service.submit_activity_evidence(
            self.student_id,
            registration_id,
            "Completed the activity.",
            "evidence.png",
            self._png_bytes(),
        )
        quest_service.update_event_permissions(
            self.admin_id,
            self.event_id,
            True,
            True,
            False,
            "open",
        )

        self.assertEqual(
            kindness_service.get_activity_evidence(
                self.organizer_id, registration_id
            )["file_name"],
            "evidence.png",
        )
        with self.assertRaisesRegex(PermissionError, "reward permission"):
            kindness_service.review_activity_evidence(
                self.organizer_id, registration_id, True, "Checked."
            )
        self.assertEqual(
            quest_service.get_player_profile(self.student_id)["total_xp"], 0
        )
        rejected = kindness_service.review_activity_evidence(
            self.organizer_id,
            registration_id,
            False,
            "Please provide a clearer description.",
        )
        self.assertFalse(rejected["completed"])

        starts_at, ends_at = self._date_window()
        kindness_service.update_activity(
            self.organizer_id,
            activity_id,
            "Revised title",
            "Revised description",
            "environment",
            starts_at,
            ends_at,
            "Campus garden",
            None,
            "",
            40,
            10,
            True,
        )
        kindness_service.submit_activity_evidence(
            self.student_id,
            registration_id,
            "Resubmitted evidence.",
            "evidence.png",
            self._png_bytes(),
        )
        result = kindness_service.review_activity_evidence(
            self.admin_id, registration_id, True, "Administrator verified."
        )
        self.assertEqual(result["xp_awarded"], 40)

    def test_evidence_validation_limits_and_idempotent_schema_migration(self) -> None:
        activity_id = self._create_activity(self.teacher_id)
        with self.assertRaises(ValueError):
            kindness_service.submit_activity_evidence(
                self.student_id, 9999, "bad file", "proof.exe", b"no"
            )
        with self.assertRaises(ValueError):
            kindness_service.submit_activity_evidence(
                self.student_id,
                9999,
                "too large",
                "proof.pdf",
                b"%PDF-" + b"x" * (5 * 1024 * 1024),
            )
        database.initialize_database()
        with closing(database.get_connection()) as connection:
            self.assertIsNotNone(
                connection.execute(
                    "SELECT id FROM users WHERE id = ?", (self.student_id,)
                ).fetchone()
            )
            self.assertIsNotNone(
                connection.execute(
                    "SELECT id FROM classes WHERE id = ?", (self.class_id,)
                ).fetchone()
            )
            self.assertIsNotNone(
                connection.execute(
                    "SELECT id FROM kindness_activities WHERE id = ?", (activity_id,)
                ).fetchone()
            )
            self.assertEqual(
                connection.execute("PRAGMA integrity_check").fetchone()[0], "ok"
            )


if __name__ == "__main__":
    unittest.main()
