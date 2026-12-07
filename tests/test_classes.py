import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

import database


class ClassManagementTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_database_path = database.DATABASE_PATH
        database.DATABASE_PATH = Path(self.temp_dir.name) / "eduquest_classes.db"
        database.initialize_database()
        self.administrator_id = self._create_user(
            "administrator",
            "admin@example.com",
            "Administrator",
        )
        self.teacher_id = self._create_user("teacher", "teacher@example.com", "Ms. Teacher")
        self.other_teacher_id = self._create_user(
            "teacher",
            "other@example.com",
            "Mr. Other",
        )
        self.student_id = self._create_user("student", "student@example.com", "Student One")
        self.other_student_id = self._create_user(
            "student",
            "second@example.com",
            "Student Two",
        )

    def tearDown(self) -> None:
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

    def _create_class(
        self,
        teacher_id: int | None = None,
        class_code: str = "BIO101",
        name: str = "Sinh học đại cương",
    ) -> int:
        return database.create_class(
            teacher_id or self.teacher_id,
            name,
            class_code,
            "Lớp học thử nghiệm",
            "Sinh học",
            "2026-2027",
        )

    def test_only_active_approved_teachers_can_create_classes(self) -> None:
        class_id = self._create_class()
        classroom = database.get_class(class_id, self.teacher_id)

        self.assertEqual(classroom["teacher_id"], self.teacher_id)
        self.assertEqual(classroom["class_code"], "BIO101")
        self.assertEqual(classroom["subject"], "Sinh học")
        self.assertEqual(classroom["school_year"], "2026-2027")
        self.assertEqual(classroom["status"], "open")
        self.assertEqual(len(classroom["join_code"]), 8)
        self.assertTrue(classroom["join_code"].isalnum())
        with self.assertRaises(PermissionError):
            self._create_class(self.student_id, "STUDENT1")

    def test_join_code_is_unique_and_class_code_is_unique(self) -> None:
        first_id = self._create_class(class_code="BIO101")
        second_id = self._create_class(
            teacher_id=self.other_teacher_id,
            class_code="BIO102",
            name="Sinh học nâng cao",
        )

        first = database.get_class(first_id, self.teacher_id)
        second = database.get_class(second_id, self.other_teacher_id)
        self.assertNotEqual(first["join_code"], second["join_code"])
        with self.assertRaises(sqlite3.IntegrityError):
            self._create_class(
                teacher_id=self.other_teacher_id,
                class_code="bio101",
                name="Lớp trùng mã",
            )

    def test_teacher_cannot_view_or_change_another_teachers_class(self) -> None:
        class_id = self._create_class()

        with self.assertRaises(PermissionError):
            database.get_class(class_id, self.other_teacher_id)
        with self.assertRaises(PermissionError):
            database.update_class(
                class_id,
                self.other_teacher_id,
                "Changed name",
                "BIO101",
                "",
                "Sinh học",
                "2026-2027",
            )
        self.assertEqual(
            [row["id"] for row in database.list_teacher_classes(self.teacher_id)],
            [class_id],
        )
        self.assertEqual(database.list_teacher_classes(self.other_teacher_id), [])

    def test_student_join_duplicate_members_and_leave_open_class(self) -> None:
        class_id = self._create_class()
        join_code = database.get_class(class_id, self.teacher_id)["join_code"]

        with self.assertRaises(LookupError):
            database.join_class(self.student_id, "INVALID1")
        self.assertEqual(database.join_class(self.student_id, join_code), class_id)
        with self.assertRaisesRegex(ValueError, "already joined"):
            database.join_class(self.student_id, join_code)
        database.join_class(self.other_student_id, join_code)

        student_classes = database.list_student_classes(self.student_id)
        self.assertEqual(len(student_classes), 1)
        self.assertEqual(student_classes[0]["student_count"], 2)
        self.assertEqual(
            {row["id"] for row in database.list_class_members(class_id, self.student_id)},
            {self.student_id, self.other_student_id},
        )
        database.leave_class(class_id, self.student_id)
        self.assertEqual(database.list_student_classes(self.student_id), [])
        self.assertEqual(database.get_class(class_id, self.teacher_id)["student_count"], 1)

    def test_closed_class_rejects_join_and_student_cannot_leave(self) -> None:
        class_id = self._create_class()
        join_code = database.get_class(class_id, self.teacher_id)["join_code"]
        database.join_class(self.student_id, join_code)
        database.set_class_status(class_id, self.teacher_id, "closed")

        with self.assertRaisesRegex(ValueError, "closed"):
            database.join_class(self.other_student_id, join_code)
        with self.assertRaisesRegex(ValueError, "open class"):
            database.leave_class(class_id, self.student_id)

    def test_admin_search_and_class_management_are_system_wide(self) -> None:
        class_id = self._create_class()
        rows_by_code = database.search_all_classes(
            self.administrator_id,
            "BIO101",
        )
        rows_by_teacher = database.search_all_classes(
            self.administrator_id,
            "Ms. Teacher",
        )

        self.assertEqual([row["id"] for row in rows_by_code], [class_id])
        self.assertEqual([row["id"] for row in rows_by_teacher], [class_id])
        self.assertEqual(
            database.search_all_classes(self.administrator_id, status="closed"),
            [],
        )
        database.update_class(
            class_id,
            self.administrator_id,
            "Sinh học cơ bản",
            "BIO101A",
            "Đã cập nhật",
            "Sinh học",
            "2026-2027",
        )
        self.assertEqual(
            database.get_class(class_id, self.administrator_id)["name"],
            "Sinh học cơ bản",
        )
        with self.assertRaises(PermissionError):
            database.search_all_classes(self.teacher_id)

    def test_class_deletion_requires_closed_and_no_members(self) -> None:
        class_id = self._create_class()
        join_code = database.get_class(class_id, self.teacher_id)["join_code"]
        database.join_class(self.student_id, join_code)

        with self.assertRaisesRegex(ValueError, "Close the class"):
            database.delete_class(class_id, self.teacher_id)
        database.set_class_status(class_id, self.teacher_id, "closed")
        with self.assertRaisesRegex(ValueError, "Remove all students"):
            database.delete_class(class_id, self.teacher_id)
        with self.assertRaises(PermissionError):
            database.delete_class(class_id, self.other_teacher_id)

        database.remove_class_member(class_id, self.teacher_id, self.student_id)
        database.delete_class(class_id, self.teacher_id)
        with self.assertRaises(LookupError):
            database.get_class(class_id, self.administrator_id)

    def test_legacy_class_rows_are_preserved_without_fake_owners(self) -> None:
        with closing(database.get_connection()) as connection:
            with connection:
                connection.execute("DROP TABLE class_members")
                connection.execute("DROP TABLE classes")
                connection.execute(
                    """
                    CREATE TABLE classes (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        name TEXT NOT NULL,
                        subject TEXT NOT NULL DEFAULT '',
                        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
                connection.execute(
                    "INSERT INTO classes (name, subject) VALUES (?, ?)",
                    ("Lớp cũ", "Vật lý"),
                )

        database.initialize_database()

        legacy = database.search_all_classes(self.administrator_id)
        self.assertEqual(len(legacy), 1)
        self.assertEqual(legacy[0]["name"], "Lớp cũ")
        self.assertEqual(legacy[0]["teacher_id"], None)
        self.assertEqual(legacy[0]["status"], "closed")
        self.assertEqual(legacy[0]["student_count"], 0)
        with self.assertRaises(PermissionError):
            database.get_class(legacy[0]["id"], self.student_id)
        with self.assertRaisesRegex(ValueError, "Assign an active teacher"):
            database.set_class_status(legacy[0]["id"], self.administrator_id, "open")

        with self.assertRaises(PermissionError):
            database.assign_class_owner(
                legacy[0]["id"],
                self.teacher_id,
                self.other_teacher_id,
            )
        database.assign_class_owner(
            legacy[0]["id"],
            self.administrator_id,
            self.teacher_id,
        )
        self.assertEqual(
            database.get_class(legacy[0]["id"], self.teacher_id)["teacher_id"],
            self.teacher_id,
        )


if __name__ == "__main__":
    unittest.main()
