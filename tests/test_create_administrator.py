import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import auth_service
import create_administrator
import database


class CreateAdministratorScriptTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_database_path = database.DATABASE_PATH
        database.DATABASE_PATH = Path(self.temp_dir.name) / "eduquest_test.db"

    def tearDown(self) -> None:
        database.DATABASE_PATH = self.original_database_path
        self.temp_dir.cleanup()

    def test_script_creates_first_admin_and_accepts_login(self) -> None:
        stdout = io.StringIO()
        with (
            patch("builtins.input", side_effect=["QuestAdmin", "admin@example.com"]),
            patch(
                "create_administrator.getpass.getpass",
                side_effect=["a-secure-password", "a-secure-password"],
            ),
            redirect_stdout(stdout),
        ):
            result = create_administrator.main()

        self.assertEqual(result, 0)
        self.assertIn("Đã tạo Administrator", stdout.getvalue())
        administrator = database.get_user_by_email("admin@example.com")
        self.assertEqual(administrator["username"], "QuestAdmin")
        self.assertNotEqual(administrator["password_hash"], "a-secure-password")
        self.assertIsNotNone(
            auth_service.authenticate_user("admin@example.com", "a-secure-password")
        )

    def test_script_does_not_prompt_or_create_when_admin_exists(self) -> None:
        database.initialize_database()
        database.create_user(
            "existing@example.com",
            "Existing Administrator",
            auth_service.hash_password("a-secure-password"),
            "administrator",
        )
        stdout = io.StringIO()
        with (
            patch("builtins.input") as input_prompt,
            patch("create_administrator.getpass.getpass") as password_prompt,
            redirect_stdout(stdout),
        ):
            result = create_administrator.main()

        self.assertEqual(result, 0)
        input_prompt.assert_not_called()
        password_prompt.assert_not_called()
        self.assertIn("đã có tài khoản Administrator", stdout.getvalue())
        self.assertEqual(database.count_users(role="administrator"), 1)


if __name__ == "__main__":
    unittest.main()
