from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from io import BytesIO
import tempfile
import unittest
import zipfile
from pathlib import Path

from PIL import Image
from pypdf import PdfWriter
from streamlit.testing.v1 import AppTest

import auth_service
import database
import knowledge_ai_service
import knowledge_service
import quest_service


_OFFICE_FIXTURES = {
    ".docx": (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "word/document.xml",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml",
    ),
    ".pptx": (
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "ppt/presentation.xml",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml",
    ),
    ".xlsx": (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "xl/workbook.xml",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml",
    ),
}


class KnowledgeStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_database_path = database.DATABASE_PATH
        database.DATABASE_PATH = Path(self.temp_dir.name) / "eduquest_knowledge.db"
        database.initialize_database()
        self.admin_id = self._create_user(
            "administrator", "admin@example.com", "Administrator"
        )
        self.teacher_id = self._create_user(
            "teacher", "teacher@example.com", "Teacher One"
        )
        self.other_teacher_id = self._create_user(
            "teacher", "other-teacher@example.com", "Teacher Two"
        )
        self.organizer_id = self._create_user(
            "activity_organizer", "organizer@example.com", "Organizer"
        )
        self.student_id = self._create_user(
            "student", "student@example.com", "Student One"
        )
        self.outsider_id = self._create_user(
            "student", "outsider@example.com", "Student Two"
        )
        self.class_id = database.create_class(
            self.teacher_id, "Sinh học", "BIO101", "", "Sinh học", "2026-2027"
        )
        other_class_id = database.create_class(
            self.other_teacher_id,
            "Vật lý",
            "PHY101",
            "",
            "Vật lý",
            "2026-2027",
        )
        self.other_class_id = other_class_id
        join_code = database.get_class(self.class_id, self.teacher_id)["join_code"]
        database.join_class(self.student_id, join_code)
        knowledge_ai_service.configure_provider(None)

    def tearDown(self) -> None:
        knowledge_ai_service.configure_provider(None)
        database.DATABASE_PATH = self.original_database_path
        self.temp_dir.cleanup()

    def _create_user(self, role: str, email: str, full_name: str) -> int:
        if not hasattr(self, "_admin_actor_id"):
            administrator_id = database.create_first_administrator(
                full_name, email, "test-password-hash"
            )
            if administrator_id is None:
                raise RuntimeError("The test administrator could not be created.")
            self._admin_actor_id = administrator_id
            return administrator_id
        return database.create_user(
            self._admin_actor_id, email, full_name, "test-password-hash", role
        )

    @staticmethod
    def _png_bytes() -> bytes:
        output = BytesIO()
        Image.new("RGB", (4, 4), (32, 96, 160)).save(output, format="PNG")
        return output.getvalue()

    @staticmethod
    def _pdf_bytes() -> bytes:
        writer = PdfWriter()
        writer.add_blank_page(width=200, height=200)
        output = BytesIO()
        writer.write(output)
        return output.getvalue()

    @staticmethod
    def _office_bytes(extension: str) -> bytes:
        _, part_name, content_type = _OFFICE_FIXTURES[extension]
        content_types = (
            f'<Types><Override PartName="/{part_name}" '
            f'ContentType="{content_type}"/></Types>'
        )
        output = BytesIO()
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("[Content_Types].xml", content_types)
            archive.writestr(part_name, b"<document/>")
        return output.getvalue()

    def _create_resource(self, actor_id: int | None = None, **overrides: object) -> int:
        values: dict[str, object] = {
            "title": "Bài học Sinh học",
            "description": "Nội dung ôn tập",
            "subject": "Sinh học tế bào",
            "resource_type": "document",
            "file_name": "Tài liệu học tập.png",
            "mime_type": "image/png",
            "file_data": self._png_bytes(),
            "access_type": "free",
            "required_xp": 0,
            "gp_cost": 0,
            "class_id": self.class_id,
            "status": "published",
        }
        values.update(overrides)
        return knowledge_service.create_resource(
            self.teacher_id if actor_id is None else actor_id, **values
        )

    def _set_profile(self, user_id: int, xp: int, gp: int) -> None:
        with database._write_connection() as connection:
            connection.execute(
                """
                INSERT INTO player_profiles (user_id, total_xp, total_gp, level)
                VALUES (?, ?, ?, 1)
                """,
                (user_id, xp, gp),
            )

    def test_create_update_search_and_hide_material(self) -> None:
        resource_id = self._create_resource(status="draft")
        self.assertEqual(knowledge_service.list_resources(self.student_id), [])
        self.assertEqual(
            len(knowledge_service.list_resources(self.teacher_id, search="Bài học")),
            1,
        )
        knowledge_service.update_resource(
            self.teacher_id,
            resource_id,
            "Bài học tế bào",
            "Tài liệu đã cập nhật",
            "Sinh học",
            "reference",
            "free",
            0,
            0,
            self.class_id,
            "published",
        )
        visible = knowledge_service.list_resources(
            self.student_id,
            search="tế bào",
            subject="Sinh",
            resource_type="reference",
            uploader="Teacher One",
            access_type="free",
        )
        self.assertEqual([int(row["id"]) for row in visible], [resource_id])
        self.assertEqual(visible[0]["uploader_name"], "Teacher One")
        knowledge_service.set_resource_status(self.teacher_id, resource_id, "hidden")
        self.assertEqual(knowledge_service.list_resources(self.student_id), [])

    def test_roles_and_class_scope_are_enforced_in_service(self) -> None:
        resource_id = self._create_resource(self.other_teacher_id, class_id=self.other_class_id)
        with closing(database.get_connection()) as connection:
            before_count = connection.execute(
                "SELECT COUNT(*) FROM knowledge_resources"
            ).fetchone()[0]

        with self.assertRaises(PermissionError):
            self._create_resource(self.student_id)
        with self.assertRaises(PermissionError):
            self._create_resource(self.organizer_id)
        with self.assertRaises(PermissionError):
            self._create_resource(self.teacher_id, class_id=self.other_class_id)
        with self.assertRaises(PermissionError):
            knowledge_service.set_resource_status(
                self.student_id, resource_id, "published"
            )
        with self.assertRaises(PermissionError):
            knowledge_service.update_resource(
                self.teacher_id,
                resource_id,
                "Unauthorized",
                "",
                "",
                "document",
                "free",
                0,
                0,
                None,
                "published",
            )
        with self.assertRaises(PermissionError):
            knowledge_service.list_resources(self.organizer_id)
        with self.assertRaises(PermissionError):
            knowledge_service.get_resource_access_status(
                self.outsider_id, resource_id
            )
        self.assertNotIn(
            resource_id,
            {
                int(row["id"])
                for row in knowledge_service.list_resources(self.outsider_id)
            },
        )
        with closing(database.get_connection()) as connection:
            after_count = connection.execute(
                "SELECT COUNT(*) FROM knowledge_resources"
            ).fetchone()[0]
        self.assertEqual(before_count, after_count)

        self.assertEqual(
            [int(row["id"]) for row in knowledge_service.list_resources(self.admin_id)],
            [resource_id],
        )
        knowledge_service.set_resource_status(self.admin_id, resource_id, "hidden")

    def test_supported_files_are_checked_by_extension_mime_and_content(self) -> None:
        files = [
            ("Tài liệu mẫu.pdf", "application/pdf", self._pdf_bytes()),
            *[
                (f"Lesson{extension}", fixture[0], self._office_bytes(extension))
                for extension, fixture in _OFFICE_FIXTURES.items()
            ],
            ("Ảnh mẫu.png", "image/png", self._png_bytes()),
        ]
        created_ids = []
        for file_name, mime_type, file_data in files:
            created_ids.append(
                self._create_resource(
                    file_name=file_name,
                    mime_type=mime_type,
                    file_data=file_data,
                    class_id=None,
                )
            )
        self.assertEqual(len(created_ids), len(files))
        for resource_id, (file_name, mime_type, file_data) in zip(
            created_ids, files
        ):
            payload = knowledge_service.get_resource_download(
                self.teacher_id, resource_id
            )
            self.assertEqual(payload["file_name"], file_name)
            self.assertEqual(payload["mime_type"], mime_type)
            self.assertEqual(payload["data"], file_data)

        invalid_files = [
            ("../escape.png", "image/png", self._png_bytes()),
            ("..\\escape.png", "image/png", self._png_bytes()),
            ("unsafe.pdf", "image/png", self._pdf_bytes()),
            ("fake.pdf", "application/pdf", b"%PDF-not-a-readable-document"),
            ("empty.png", "image/png", b""),
            ("unsupported.exe", "application/octet-stream", b"MZ"),
            (
                "oversized.pdf",
                "application/pdf",
                b"x" * (knowledge_service.MAX_RESOURCE_BYTES + 1),
            ),
        ]
        for file_name, mime_type, file_data in invalid_files:
            with self.subTest(file_name=file_name), self.assertRaises(ValueError):
                self._create_resource(
                    file_name=file_name,
                    mime_type=mime_type,
                    file_data=file_data,
                )

    def test_free_and_xp_unlocks_are_authorized_and_do_not_spend_xp(self) -> None:
        free_resource_id = self._create_resource()
        with self.assertRaises(PermissionError):
            knowledge_service.get_resource_download(
                self.student_id, free_resource_id
            )
        free_unlock = knowledge_service.unlock_resource(
            self.student_id, free_resource_id
        )
        self.assertEqual(
            knowledge_service.unlock_resource(self.student_id, free_resource_id),
            free_unlock,
        )
        free_status = knowledge_service.get_resource_access_status(
            self.student_id, free_resource_id
        )
        self.assertTrue(free_status["is_unlocked"])
        self.assertEqual(free_status["unlock"]["unlock_method"], "free")

        self._set_profile(self.student_id, xp=100, gp=12)
        xp_resource_id = self._create_resource(
            title="Học liệu XP",
            access_type="xp",
            required_xp=100,
            gp_cost=0,
        )
        xp_unlock = knowledge_service.unlock_resource(
            self.student_id, xp_resource_id
        )
        self.assertEqual(
            knowledge_service.unlock_resource(self.student_id, xp_resource_id),
            xp_unlock,
        )
        self.assertEqual(
            quest_service.get_player_profile(self.student_id),
            {"total_xp": 100, "total_gp": 12, "level": 1},
        )
        insufficient_xp_id = self._create_resource(
            title="Học liệu chưa đủ XP",
            access_type="xp",
            required_xp=101,
            gp_cost=0,
        )
        self.assertFalse(
            knowledge_service.get_resource_access_status(
                self.student_id, insufficient_xp_id
            )["can_unlock"]
        )
        with self.assertRaises(PermissionError):
            knowledge_service.unlock_resource(
                self.student_id, insufficient_xp_id
            )
        self.assertEqual(
            knowledge_service.get_resource_download(
                self.student_id, xp_resource_id
            )["data"],
            self._png_bytes(),
        )

    def test_gp_unlock_debits_once_and_is_separate_from_rpg_store(self) -> None:
        self._set_profile(self.student_id, xp=200, gp=100)
        rpg_item_id = quest_service.create_store_item(
            self.admin_id, "Mũ tân thủ", "Vật phẩm cửa hàng RPG", 10
        )
        quest_service.purchase_store_item(self.student_id, rpg_item_id)
        resource_id = self._create_resource(
            title="Học liệu GP", access_type="gp", required_xp=0, gp_cost=30
        )
        first_unlock = knowledge_service.unlock_resource(
            self.student_id, resource_id
        )
        second_unlock = knowledge_service.unlock_resource(
            self.student_id, resource_id
        )
        self.assertEqual(first_unlock, second_unlock)
        self.assertEqual(
            quest_service.get_player_profile(self.student_id)["total_gp"], 60
        )
        self.assertEqual(
            len(knowledge_service.list_student_resource_unlocks(self.student_id)),
            1,
        )
        insufficient_gp_id = self._create_resource(
            title="Học liệu quá đắt", access_type="gp", required_xp=0, gp_cost=80
        )
        with self.assertRaises(PermissionError):
            knowledge_service.unlock_resource(self.student_id, insufficient_gp_id)
        self.assertEqual(
            quest_service.get_player_profile(self.student_id)["total_gp"], 60
        )
        with closing(database.get_connection()) as connection:
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM store_purchases WHERE user_id = ?",
                    (self.student_id,),
                ).fetchone()[0],
                1,
            )
            self.assertEqual(
                connection.execute(
                    "SELECT quantity FROM store_inventory WHERE user_id = ? AND item_id = ?",
                    (self.student_id, rpg_item_id),
                ).fetchone()[0],
                1,
            )
            self.assertEqual(
                connection.execute(
                    """
                    SELECT gp_paid FROM knowledge_resource_unlocks
                    WHERE resource_id = ? AND student_id = ?
                    """,
                    (resource_id, self.student_id),
                ).fetchone()[0],
                30,
            )

    def test_concurrent_unlock_charges_gp_once(self) -> None:
        self._set_profile(self.student_id, xp=0, gp=50)
        resource_id = self._create_resource(
            title="Học liệu giao dịch", access_type="gp", required_xp=0, gp_cost=35
        )
        with ThreadPoolExecutor(max_workers=2) as executor:
            unlock_ids = list(
                executor.map(
                    lambda _: knowledge_service.unlock_resource(
                        self.student_id, resource_id
                    ),
                    range(2),
                )
            )
        self.assertEqual(unlock_ids[0], unlock_ids[1])
        self.assertEqual(
            quest_service.get_player_profile(self.student_id)["total_gp"], 15
        )
        self.assertEqual(
            len(knowledge_service.list_student_resource_unlocks(self.student_id)),
            1,
        )

    def test_download_logging_and_hidden_resources_require_current_access(self) -> None:
        resource_id = self._create_resource()
        knowledge_service.unlock_resource(self.student_id, resource_id)
        payload = knowledge_service.get_resource_download(
            self.student_id, resource_id
        )
        self.assertEqual(payload["file_name"], "Tài liệu học tập.png")
        self.assertEqual(payload["mime_type"], "image/png")
        knowledge_service.record_resource_download(self.student_id, resource_id)
        self.assertEqual(
            knowledge_service.get_resource_stats(self.admin_id)["download_count"], 1
        )
        knowledge_service.set_resource_status(self.teacher_id, resource_id, "hidden")
        with self.assertRaises(LookupError):
            knowledge_service.get_resource_download(self.student_id, resource_id)
        with self.assertRaises(PermissionError):
            knowledge_service.delete_resource(self.teacher_id, resource_id)
        with self.assertRaises(ValueError):
            knowledge_service.delete_resource(self.admin_id, resource_id)
        with self.assertRaises(PermissionError):
            knowledge_service.get_resource_stats(self.teacher_id)
        deletable_id = self._create_resource(
            title="Học liệu chưa phát sinh lịch sử", status="draft"
        )
        knowledge_service.delete_resource(self.admin_id, deletable_id)
        with closing(database.get_connection()) as connection:
            self.assertIsNone(
                connection.execute(
                    "SELECT id FROM knowledge_resources WHERE id = ?",
                    (deletable_id,),
                ).fetchone()
            )

    def test_schema_initialization_is_idempotent_and_preserves_rpg_data(self) -> None:
        resource_id = self._create_resource()
        item_id = quest_service.create_store_item(
            self.admin_id, "Mặt dây chuyền", "Vật phẩm giữ nguyên", 5
        )
        with database._write_connection() as connection:
            knowledge_service.initialize_schema(connection)
            knowledge_service.initialize_schema(connection)
        with closing(database.get_connection()) as connection:
            integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
            foreign_key_errors = connection.execute(
                "PRAGMA foreign_key_check"
            ).fetchall()
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM knowledge_resources WHERE id = ?",
                    (resource_id,),
                ).fetchone()[0],
                1,
            )
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM store_items WHERE id = ?", (item_id,)
                ).fetchone()[0],
                1,
            )
        self.assertEqual(integrity, "ok")
        self.assertEqual(foreign_key_errors, [])

    def test_knowledge_page_renders_for_all_roles(self) -> None:
        self._create_resource()
        script = "from pages.modules.knowledge_store import render\nrender()\n"
        for user_id in (
            self.admin_id,
            self.teacher_id,
            self.organizer_id,
            self.student_id,
        ):
            with self.subTest(user_id=user_id):
                app = AppTest.from_string(script)
                app.session_state[auth_service.SESSION_USER_ID_KEY] = user_id
                app.run()
                self.assertEqual(len(app.exception), 0)

    def test_student_download_button_records_download_after_click(self) -> None:
        resource_id = self._create_resource()
        knowledge_service.unlock_resource(self.student_id, resource_id)
        app = AppTest.from_string(
            "from pages.modules.knowledge_store import render\nrender()\n"
        )
        app.session_state[auth_service.SESSION_USER_ID_KEY] = self.student_id
        app.run()
        self.assertFalse(app.exception, app.exception)

        app.button(
            key=f"knowledge_unlock_{self.student_id}_{resource_id}"
        ).click().run()
        self.assertFalse(app.exception, app.exception)
        download_buttons = app.get("download_button")
        self.assertEqual(len(download_buttons), 1)
        self.assertEqual(
            knowledge_service.get_resource_stats(self.admin_id)["download_count"], 0
        )

        download_buttons[0].click().run()
        self.assertFalse(app.exception, app.exception)
        self.assertEqual(
            knowledge_service.get_resource_stats(self.admin_id)["download_count"], 1
        )

    def test_ai_remains_explicitly_unconfigured_and_makes_no_fallback_claim(self) -> None:
        status = knowledge_ai_service.get_ai_status()
        self.assertFalse(status["configured"])
        self.assertIn("không được gửi", str(status["message"]))
        with self.assertRaises(knowledge_ai_service.AIProviderNotConfigured):
            knowledge_ai_service.summarize_material(b"private", "application/pdf")
        with self.assertRaises(knowledge_ai_service.AIProviderNotConfigured):
            knowledge_ai_service.suggest_questions(b"private", "application/pdf")


if __name__ == "__main__":
    unittest.main()
