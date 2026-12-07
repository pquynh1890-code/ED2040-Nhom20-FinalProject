import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
import auth_service
import database


class AuthenticationServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_database_path = database.DATABASE_PATH
        database.DATABASE_PATH = Path(self.temp_dir.name) / "eduquest_test.db"
        database.initialize_database()

    def tearDown(self) -> None:
        database.DATABASE_PATH = self.original_database_path
        self.temp_dir.cleanup()

    def _create_admin(self, email: str = "admin@example.com") -> int:
        administrator_id = database.create_first_administrator(
            "TestAdmin", email, "test-password-hash"
        )
        if administrator_id is None:
            raise RuntimeError("The test administrator could not be created.")
        return administrator_id

    def test_student_registration_hashes_password_and_authenticates(self) -> None:
        user_id = auth_service.register_public_account(
            "student",
            "Student@Example.com",
            "a-secure-password",
            "a-secure-password",
            {
                "full_name": "Nguyễn An",
                "student_number": "SV001",
                "faculty": "Khoa Công nghệ",
            },
        )

        user = database.get_user_by_email("student@example.com")
        self.assertIsNotNone(user)
        self.assertEqual(user["id"], user_id)
        self.assertEqual(user["role"], "student")
        self.assertEqual(user["approval_status"], "approved")
        self.assertEqual(user["student_number"], "SV001")
        self.assertTrue(user["is_active"])
        self.assertNotEqual(user["password_hash"], "a-secure-password")
        self.assertIsNotNone(
            auth_service.authenticate_user("STUDENT@example.com", "a-secure-password")
        )
        self.assertIsNone(
            auth_service.authenticate_user("student@example.com", "incorrect-password")
        )

    def test_public_registration_rejects_short_passwords(self) -> None:
        with self.assertRaises(ValueError):
            auth_service.register_public_account(
                "student",
                "student@example.com",
                "short",
                "short",
                {
                    "full_name": "Student",
                    "student_number": "SV001",
                    "faculty": "Khoa Công nghệ",
                },
            )
        self.assertEqual(database.count_users(), 0)

    def test_public_registration_rejects_password_mismatch_and_admin_role(self) -> None:
        with self.assertRaisesRegex(ValueError, "xác nhận"):
            auth_service.register_public_account(
                "student",
                "student@example.com",
                "a-secure-password",
                "a-different-password",
                {
                    "full_name": "Student",
                    "student_number": "SV001",
                    "faculty": "Khoa Công nghệ",
                },
            )
        with self.assertRaises(ValueError):
            auth_service.register_public_account(
                "administrator",
                "admin@example.com",
                "a-secure-password",
                "a-secure-password",
                {"full_name": "Admin"},
            )
        with self.assertRaises(ValueError):
            database.create_registration_request(
                "admin@example.com",
                "Admin",
                "not-a-public-password-hash",
                "administrator",
                {},
            )
        self.assertEqual(database.count_users(), 0)

    def test_teacher_and_organizer_requests_are_pending_until_approved(self) -> None:
        profiles = {
            "teacher": {
                "full_name": "Nguyễn Giáo",
                "teacher_number": "GV001",
                "faculty": "Khoa Toán",
            },
            "activity_organizer": {
                "organization_name": "Edu Events",
                "representative_name": "Trần Đại diện",
                "phone_number": "+84901234567",
            },
        }
        account_ids = {}
        for index, (role, profile) in enumerate(profiles.items()):
            account_id = auth_service.register_public_account(
                role,
                f"{role}{index}@example.com",
                "a-secure-password",
                "a-secure-password",
                profile,
            )
            account_ids[role] = account_id
            email = f"{role}{index}@example.com"
            account = database.get_user_by_email(email)
            self.assertEqual(account["approval_status"], "pending")
            self.assertFalse(account["is_active"])
            self.assertIsNone(auth_service.get_current_user(account_id))
            self.assertEqual(
                auth_service.authenticate_user_with_status(
                    email,
                    "a-secure-password",
                ),
                (None, "pending"),
            )

        administrator_id = self._create_admin()
        with self.assertRaises(PermissionError):
            database.review_registration_request(
                account_ids["teacher"],
                "approve",
                account_ids["teacher"],
            )
        with self.assertRaises(ValueError):
            database.update_user_access(
                administrator_id, account_ids["teacher"], "teacher", True
            )

        database.review_registration_request(
            account_ids["teacher"],
            "approve",
            administrator_id,
        )
        approved = database.get_user_by_email("teacher0@example.com")
        self.assertEqual(approved["role"], "teacher")
        self.assertEqual(approved["approval_status"], "approved")
        self.assertIsNotNone(auth_service.authenticate_user("teacher0@example.com", "a-secure-password"))
        self.assertEqual(
            database.get_user_by_email(
                "activity_organizer1@example.com"
            )["approval_status"],
            "pending",
        )

    def test_rejected_request_cannot_authenticate_or_be_approved_again(self) -> None:
        organizer_id = auth_service.register_public_account(
            "activity_organizer",
            "organizer@example.com",
            "a-secure-password",
            "a-secure-password",
            {
                "organization_name": "Edu Events",
                "representative_name": "Trần Đại diện",
                "phone_number": "0901234567",
            },
        )
        administrator_id = self._create_admin()

        database.review_registration_request(organizer_id, "reject", administrator_id)

        rejected = database.get_user_by_email("organizer@example.com")
        self.assertEqual(rejected["approval_status"], "rejected")
        self.assertFalse(rejected["is_active"])
        self.assertEqual(
            auth_service.authenticate_user_with_status(
                "organizer@example.com",
                "a-secure-password",
            ),
            (None, "rejected"),
        )
        with self.assertRaises(LookupError):
            database.review_registration_request(organizer_id, "approve", administrator_id)

    def test_database_migration_preserves_existing_accounts_as_approved(self) -> None:
        password_hash = auth_service.hash_password("a-secure-password")
        with closing(database.get_connection()) as connection:
            with connection:
                connection.execute("DROP TABLE users")
                connection.execute(
                    """
                    CREATE TABLE users (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        email TEXT NOT NULL UNIQUE,
                        full_name TEXT NOT NULL,
                        password_hash TEXT NOT NULL,
                        role TEXT NOT NULL CHECK (
                            role IN (
                                'administrator', 'teacher',
                                'activity_organizer', 'student'
                            )
                        ),
                        is_active INTEGER NOT NULL DEFAULT 1
                            CHECK (is_active IN (0, 1)),
                        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
                connection.execute(
                    """
                    INSERT INTO users (email, full_name, password_hash, role)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        "existing@example.com",
                        "Existing Student",
                        password_hash,
                        "student",
                    ),
                )

        database.initialize_database()

        existing = database.get_user_by_email("existing@example.com")
        self.assertEqual(existing["approval_status"], "approved")
        self.assertTrue(existing["is_active"])
        self.assertIsNotNone(
            auth_service.authenticate_user("existing@example.com", "a-secure-password")
        )

    def test_deactivated_account_cannot_authenticate_or_resume_session(self) -> None:
        user_id = auth_service.register_public_account(
            "student",
            "student@example.com",
            "a-secure-password",
            "a-secure-password",
            {
                "full_name": "Student",
                "student_number": "SV001",
                "faculty": "Khoa Công nghệ",
            },
        )
        administrator_id = self._create_admin()
        database.update_user_access(administrator_id, user_id, "student", False)

        self.assertIsNone(
            auth_service.authenticate_user("student@example.com", "a-secure-password")
        )
        self.assertIsNone(auth_service.get_current_user(user_id))

    def test_all_four_roles_are_supported_in_sqlite(self) -> None:
        administrator_id = self._create_admin()
        for index, role in enumerate(
            role for role in database.USER_ROLES if role != "administrator"
        ):
            database.create_user(
                administrator_id,
                f"user{index}@example.com",
                f"User {index}",
                auth_service.hash_password("a-secure-password"),
                role,
            )

        self.assertEqual(
            {user["role"] for user in database.list_users()},
            set(database.USER_ROLES),
        )

    def test_last_active_administrator_cannot_be_removed(self) -> None:
        admin_id = self._create_admin()

        with self.assertRaises(ValueError):
            database.update_user_access(admin_id, admin_id, "teacher", False)

        self.assertEqual(
            database.get_user_by_email("admin@example.com")["role"],
            "administrator",
        )
        self.assertEqual(database.count_users(role="administrator", active_only=True), 1)

    def test_an_administrator_can_be_demoted_if_another_is_active(self) -> None:
        first_admin_id = self._create_admin("admin0@example.com")
        second_admin_id = database.create_user(
            first_admin_id,
            "admin1@example.com",
            "Admin 1",
            auth_service.hash_password("a-secure-password"),
            "administrator",
        )

        database.update_user_access(
            second_admin_id, first_admin_id, "teacher", False
        )

        self.assertEqual(database.count_users(role="administrator", active_only=True), 1)

    def test_account_management_writes_require_admin_and_rejections_are_atomic(self) -> None:
        administrator_id = self._create_admin()
        actors = {
            role: database.create_user(
                administrator_id,
                f"{role}@example.com",
                role.title(),
                "test-password-hash",
                role,
            )
            for role in ("teacher", "student", "activity_organizer")
        }
        target_id = database.create_user(
            administrator_id,
            "target@example.com",
            "Target",
            "test-password-hash",
            "teacher",
        )

        for role, actor_id in actors.items():
            count_before = database.count_users()
            with self.assertRaises(PermissionError):
                database.create_user(
                    actor_id,
                    f"unauthorized-{role}@example.com",
                    "Unauthorized",
                    "test-password-hash",
                    "student",
                )
            self.assertEqual(database.count_users(), count_before)

            target_before = database.get_user_by_email("target@example.com")
            with self.assertRaises(PermissionError):
                database.update_user_access(
                    actor_id, target_id, "administrator", False
                )
            target_after = database.get_user_by_email("target@example.com")
            self.assertEqual(target_after["role"], target_before["role"])
            self.assertEqual(target_after["is_active"], target_before["is_active"])

        managed_id = database.create_user(
            administrator_id,
            "managed@example.com",
            "Managed",
            "test-password-hash",
            "teacher",
        )
        database.update_user_access(
            administrator_id, managed_id, "student", False
        )
        managed = database.get_user_by_email("managed@example.com")
        self.assertEqual(managed["role"], "student")
        self.assertFalse(managed["is_active"])

    def test_first_administrator_is_hashed_and_can_log_in_only_once(self) -> None:
        user_id = auth_service.create_first_administrator(
            "QuestAdmin",
            "first-admin@example.com",
            "a-secure-password",
        )
        self.assertIsNotNone(user_id)
        admin = database.get_user_by_email("first-admin@example.com")
        self.assertEqual(admin["username"], "QuestAdmin")
        self.assertEqual(admin["full_name"], "QuestAdmin")
        self.assertEqual(admin["role"], "administrator")
        self.assertNotEqual(admin["password_hash"], "a-secure-password")
        self.assertEqual(
            auth_service.create_first_administrator(
                "SecondAdmin",
                "second-admin@example.com",
                "another-secure-password",
            ),
            None,
        )
        self.assertEqual(database.count_users(role="administrator"), 1)
        self.assertTrue(
            auth_service.authenticate_user(
                "first-admin@example.com",
                "a-secure-password",
            )
        )
        self.assertIsNone(
            auth_service.authenticate_user(
                "first-admin@example.com",
                "incorrect-password",
            )
        )

    def test_administrator_username_is_validated_and_unique(self) -> None:
        with self.assertRaises(ValueError):
            auth_service.create_first_administrator(
                "x",
                "short-name@example.com",
                "a-secure-password",
            )
        auth_service.register_public_account(
            "student",
            "student@example.com",
            "a-secure-password",
            "a-secure-password",
            {
                "full_name": "Student",
                "student_number": "SV001",
                "faculty": "Khoa Công nghệ",
            },
        )
        with closing(database.get_connection()) as connection:
            with connection:
                connection.execute(
                    "UPDATE users SET username = ? WHERE email = ?",
                    ("FirstAdmin", "student@example.com"),
                )
        with self.assertRaises(sqlite3.IntegrityError):
            auth_service.create_first_administrator(
                "firstadmin",
                "admin@example.com",
                "a-secure-password",
            )

    def test_duplicate_email_is_rejected(self) -> None:
        profile = {
            "full_name": "Student",
            "student_number": "SV001",
            "faculty": "Khoa Công nghệ",
        }
        auth_service.register_public_account(
            "student",
            "same@example.com",
            "a-secure-password",
            "a-secure-password",
            profile,
        )
        with self.assertRaises(sqlite3.IntegrityError):
            auth_service.register_public_account(
                "student",
                "SAME@example.com",
                "a-secure-password",
                "a-secure-password",
                profile,
            )


if __name__ == "__main__":
    unittest.main()
