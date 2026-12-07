import sqlite3
import tempfile
import unittest
from contextlib import closing
from io import BytesIO
from pathlib import Path

from PIL import Image

import achievement_service
import database
import quest_service


class QuestSystemTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_database_path = database.DATABASE_PATH
        database.DATABASE_PATH = Path(self.temp_dir.name) / "eduquest_quests.db"
        database.initialize_database()
        self.admin_id = self._create_user(
            "administrator", "admin@example.com", "Admin"
        )
        self.teacher_id = self._create_user("teacher", "teacher@example.com", "Teacher")
        self.other_teacher_id = self._create_user(
            "teacher", "other@example.com", "Other Teacher"
        )
        self.organizer_id = self._create_user(
            "activity_organizer", "organizer@example.com", "Organizer"
        )
        self.other_organizer_id = self._create_user(
            "activity_organizer", "other-organizer@example.com", "Other Organizer"
        )
        self.student_id = self._create_user("student", "student@example.com", "Student")
        self.teammate_id = self._create_user(
            "student", "teammate@example.com", "Teammate"
        )
        self.outsider_id = self._create_user(
            "student", "outsider@example.com", "Outsider"
        )
        self.class_id = database.create_class(
            self.teacher_id, "Sinh học", "BIO101", "", "Sinh học", "2026-2027"
        )
        join_code = database.get_class(self.class_id, self.teacher_id)["join_code"]
        database.join_class(self.student_id, join_code)
        database.join_class(self.teammate_id, join_code)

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

    def _create_quest(self, **overrides) -> int:
        values = {
            "actor_id": self.teacher_id,
            "title": "Bài tập sinh học",
            "description": "Mô tả nhiệm vụ",
            "instructions": "Hoàn thành nội dung",
            "objectives": "Nêu kết quả",
            "quest_type": "assignment",
            "quest_kind": "weekly",
            "difficulty": "medium",
            "due_at": "2099-12-31T23:59:59Z",
            "xp_reward": 120,
            "gp_reward": 30,
            "attachment_url": "",
            "class_ids": [self.class_id],
        }
        values.update(overrides)
        return quest_service.create_quest(**values)

    def test_teacher_quest_scope_and_student_award_once(self) -> None:
        quest_id = self._create_quest()
        self.assertEqual(
            quest_service.list_student_quests(self.student_id)[0]["display_status"],
            "unaccepted",
        )
        with self.assertRaises(PermissionError):
            self._create_quest(actor_id=self.other_teacher_id)
        with self.assertRaises(PermissionError):
            quest_service.create_quest(
                self.student_id,
                "Unauthorized",
                "Description",
                "",
                "",
                "individual",
                "daily",
                "easy",
                "2099-12-31T23:59:59Z",
                1,
                1,
                "",
                [self.class_id],
            )

        submission_id = quest_service.accept_individual_quest(
            self.student_id, quest_id
        )
        self.assertEqual(
            quest_service.list_student_quests(self.student_id)[0]["display_status"],
            "in_progress",
        )
        with self.assertRaisesRegex(ValueError, "already accepted"):
            quest_service.accept_individual_quest(self.student_id, quest_id)
        quest_service.submit_quest(self.student_id, quest_id, "Câu trả lời")
        self.assertEqual(
            quest_service.list_student_quests(self.student_id)[0]["display_status"],
            "submitted",
        )

        with self.assertRaises(PermissionError):
            quest_service.review_submission(
                self.other_teacher_id, submission_id, True, 90, ""
            )
        with self.assertRaises(PermissionError):
            quest_service.review_submission(
                self.student_id, submission_id, True, 100, "Tự xác nhận."
            )
        awards = quest_service.review_submission(
            self.teacher_id, submission_id, True, 95, "Làm tốt."
        )
        self.assertEqual(len(awards), 1)
        self.assertEqual(awards[0]["xp_amount"], 120)
        self.assertEqual(awards[0]["gp_amount"], 30)
        self.assertEqual(
            quest_service.get_player_profile(self.student_id),
            {"total_xp": 120, "total_gp": 30, "level": 2},
        )
        self.assertEqual(
            quest_service.list_student_quests(self.student_id)[0]["display_status"],
            "completed",
        )
        with self.assertRaisesRegex(ValueError, "Only submitted work"):
            quest_service.review_submission(
                self.teacher_id, submission_id, True, 95, "Lặp lại"
            )
        achievements = achievement_service.list_player_achievements(
            self.student_id
        )
        self.assertIn(
            "quest_first",
            {row["achievement_key"] for row in achievements},
        )
        with database._write_connection() as connection:
            self.assertEqual(
                achievement_service.evaluate_player_achievements(
                    connection, self.student_id
                ),
                [],
            )
        class_summary = achievement_service.list_class_achievement_summary(
            self.teacher_id, self.class_id
        )
        student_summary = next(
            row for row in class_summary if row["student_id"] == self.student_id
        )
        self.assertEqual(len(student_summary["achievements"]), 1)
        with self.assertRaises(PermissionError):
            achievement_service.list_class_achievement_summary(
                self.other_teacher_id, self.class_id
            )
        with closing(database.get_connection()) as connection:
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM reward_transactions WHERE submission_id = ?",
                    (submission_id,),
                ).fetchone()[0],
                1,
            )

    def test_archiving_blocks_new_acceptance_but_preserves_existing_work(self) -> None:
        quest_id = self._create_quest()
        submission_id = quest_service.accept_individual_quest(
            self.student_id, quest_id
        )
        quest_service.set_quest_active(self.admin_id, quest_id, False)
        with self.assertRaises(LookupError):
            quest_service.accept_individual_quest(self.teammate_id, quest_id)
        self.assertEqual(
            quest_service.list_student_quests(self.student_id)[0]["id"], quest_id
        )
        quest_service.submit_quest(self.student_id, quest_id, "Đã làm xong")
        quest_service.review_submission(
            self.teacher_id, submission_id, True, 100, "Hoàn thành."
        )
        self.assertEqual(
            quest_service.get_player_profile(self.student_id)["total_xp"], 120
        )

    def test_unaccepted_and_expired_quests_are_visible_in_progress(self) -> None:
        quest_id = self._create_quest(
            due_at="2000-01-01T23:59:59Z",
            xp_reward=0,
            gp_reward=0,
        )
        student_quest = quest_service.list_student_quests(self.student_id)[0]
        self.assertEqual(student_quest["display_status"], "overdue")
        submissions = quest_service.list_quest_submissions(
            self.teacher_id, quest_id
        )
        self.assertEqual(len(submissions), 2)
        self.assertEqual(
            {submission["status"] for submission in submissions}, {"overdue"}
        )

    def test_rejected_submission_can_be_resubmitted_without_early_reward(self) -> None:
        quest_id = self._create_quest()
        submission_id = quest_service.accept_individual_quest(
            self.student_id, quest_id
        )
        quest_service.submit_quest(self.student_id, quest_id, "Bản đầu")
        quest_service.review_submission(
            self.teacher_id, submission_id, False, 40, "Cần bổ sung."
        )
        self.assertEqual(
            quest_service.get_player_profile(self.student_id)["total_xp"], 0
        )
        quest_service.submit_quest(self.student_id, quest_id, "Bản hoàn chỉnh")
        quest_service.review_submission(
            self.teacher_id, submission_id, True, 90, "Đạt yêu cầu."
        )
        self.assertEqual(
            quest_service.get_player_profile(self.student_id)["total_xp"], 120
        )

    def test_group_submission_rewards_only_current_team_members(self) -> None:
        quest_id = self._create_quest(quest_type="group", quest_kind="team")
        team_id, join_code = quest_service.create_quest_team(
            self.student_id, quest_id, "class", self.class_id, "Nhóm A"
        )
        self.assertGreater(team_id, 0)
        quest_service.join_quest_team(self.teammate_id, quest_id, join_code)
        with self.assertRaises(PermissionError):
            quest_service.join_quest_team(self.outsider_id, quest_id, join_code)
        quest_service.submit_quest(self.teammate_id, quest_id, "Bài làm nhóm")
        submission = quest_service.list_quest_submissions(
            self.teacher_id, quest_id
        )[0]
        self.assertIn("Student", submission["participant_names"])
        self.assertIn("Teammate", submission["participant_names"])
        awards = quest_service.review_submission(
            self.teacher_id, int(submission["id"]), True, 88, "Hoàn thành."
        )
        self.assertEqual({row["user_id"] for row in awards}, {self.student_id, self.teammate_id})
        self.assertEqual(
            quest_service.get_player_profile(self.student_id)["total_gp"], 30
        )
        self.assertEqual(
            quest_service.get_player_profile(self.teammate_id)["total_xp"], 120
        )
        self.assertEqual(
            quest_service.get_player_profile(self.outsider_id)["total_xp"], 0
        )

    def test_event_authorization_and_reward_permission_are_enforced(self) -> None:
        event_id = quest_service.create_event(
            self.admin_id,
            "Ngày hội tri thức",
            "Sự kiện",
            self.organizer_id,
            True,
            True,
            False,
        )
        event = next(
            row
            for row in quest_service.list_events(self.organizer_id)
            if row["id"] == event_id
        )
        with self.assertRaises(PermissionError):
            quest_service.create_quest(
                self.other_organizer_id,
                "Không được phép",
                "Mô tả",
                "",
                "",
                "individual",
                "challenge",
                "medium",
                "2099-12-31T23:59:59Z",
                0,
                0,
                "",
                event_id=event_id,
            )
        with self.assertRaises(PermissionError):
            quest_service.create_quest(
                self.organizer_id,
                "Thưởng chưa cấp quyền",
                "Mô tả",
                "",
                "",
                "individual",
                "challenge",
                "medium",
                "2099-12-31T23:59:59Z",
                10,
                5,
                "",
                event_id=event_id,
            )
        quest_id = quest_service.create_quest(
            self.organizer_id,
            "Nhiệm vụ sự kiện",
            "Mô tả",
            "",
            "",
            "individual",
            "challenge",
            "medium",
            "2099-12-31T23:59:59Z",
            0,
            0,
            "",
            event_id=event_id,
        )
        quest_service.join_event(self.student_id, event["join_code"])
        submission_id = quest_service.accept_individual_quest(
            self.student_id, quest_id
        )
        quest_service.submit_quest(self.student_id, quest_id, "Đã tham gia")
        quest_service.review_submission(
            self.organizer_id, submission_id, True, 100, "Hoàn thành."
        )
        self.assertEqual(
            quest_service.get_player_profile(self.student_id)["total_xp"], 0
        )

    def test_gp_store_purchase_is_authorized_and_atomic(self) -> None:
        quest_id = self._create_quest()
        submission_id = quest_service.accept_individual_quest(
            self.student_id, quest_id
        )
        quest_service.submit_quest(self.student_id, quest_id, "Đã làm xong")
        quest_service.review_submission(
            self.teacher_id, submission_id, True, 100, "Hoàn thành."
        )
        item_id = quest_service.create_store_item(
            self.admin_id, "Vật phẩm thử nghiệm", "Mô tả", 20
        )
        with self.assertRaises(PermissionError):
            quest_service.create_store_item(
                self.teacher_id, "Unauthorized", "", 5
            )
        with self.assertRaises(PermissionError):
            quest_service.purchase_store_item(self.teacher_id, item_id)

        purchase_id = quest_service.purchase_store_item(self.student_id, item_id)
        self.assertGreater(purchase_id, 0)
        self.assertEqual(
            quest_service.get_player_profile(self.student_id)["total_gp"], 10
        )
        with self.assertRaisesRegex(ValueError, "Not enough GP"):
            quest_service.purchase_store_item(self.student_id, item_id)
        purchases = quest_service.list_store_purchases(self.admin_id)
        self.assertEqual(len(purchases), 1)
        self.assertEqual(purchases[0]["cost_gp"], 20)
        self.assertEqual(
            quest_service.list_store_items(self.student_id)[0]["owned_count"], 1
        )

    def test_store_inventory_is_unique_equippable_and_migrates_existing_purchases(self) -> None:
        with closing(database.get_connection()) as connection, connection:
            connection.execute(
                """
                INSERT INTO player_profiles (user_id, total_xp, total_gp, level)
                VALUES (?, 0, 200, 1)
                """,
                (self.student_id,),
            )
        item_id = quest_service.create_store_item(
            self.admin_id,
            "Khung bình minh",
            "Khung hồ sơ phiên bản giới hạn.",
            40,
            category="profile_frame",
            rarity="epic",
            stock_limit=3,
        )
        purchase_id = quest_service.purchase_store_item(self.student_id, item_id)
        self.assertGreater(purchase_id, 0)
        with self.assertRaisesRegex(ValueError, "already own"):
            quest_service.purchase_store_item(self.student_id, item_id)
        self.assertEqual(
            quest_service.get_player_profile(self.student_id)["total_gp"], 160
        )
        quest_service.update_store_item(
            self.admin_id,
            item_id,
            "Khung bình minh phiên bản mới",
            "Khung hồ sơ đã cập nhật.",
            55,
            category="profile_frame",
            rarity="epic",
            stock_limit=3,
        )

        with closing(database.get_connection()) as connection, connection:
            connection.execute(
                "DELETE FROM store_inventory WHERE user_id = ? AND item_id = ?",
                (self.student_id, item_id),
            )
        database.initialize_database()
        inventory = quest_service.list_store_inventory(self.student_id)
        self.assertEqual(inventory[0]["quantity"], 1)
        quest_service.equip_store_item(self.student_id, item_id)
        self.assertEqual(
            quest_service.list_store_inventory(self.student_id)[0]["equipped_slot"],
            "profile_frame",
        )
        with self.assertRaises(PermissionError):
            quest_service.equip_store_item(self.teammate_id, item_id)
        quest_service.update_store_item(
            self.admin_id,
            item_id,
            "Khung bình minh phiên bản mới",
            "Khung hồ sơ đã cập nhật.",
            55,
            category="title",
            rarity="epic",
            stock_limit=3,
        )
        self.assertIsNone(
            quest_service.list_store_inventory(self.student_id)[0][
                "equipped_slot"
            ]
        )
        quest_service.equip_store_item(self.student_id, item_id)
        self.assertTrue(
            quest_service.unequip_store_item(self.student_id, "title")
        )
        with closing(database.get_connection()) as connection:
            purchase = connection.execute(
                """
                SELECT item_name_snapshot, cost_gp
                FROM store_purchases WHERE id = ?
                """,
                (purchase_id,),
            ).fetchone()
        self.assertEqual(purchase["item_name_snapshot"], "Khung bình minh")
        self.assertEqual(purchase["cost_gp"], 40)
        self.assertEqual(
            len(quest_service.list_store_inventory_events(self.student_id)), 4
        )
        with self.assertRaisesRegex(ValueError, "cannot be deleted"):
            quest_service.delete_store_item(self.admin_id, item_id)

    def test_store_metadata_image_stock_and_administrator_crud(self) -> None:
        image_buffer = BytesIO()
        Image.new("RGBA", (16, 16), (90, 60, 200, 180)).save(
            image_buffer, format="PNG"
        )
        item_id = quest_service.create_store_item(
            self.admin_id,
            "Vé thám hiểm",
            "Vé mở quyền truy cập một thử thách đặc biệt.",
            15,
            category="challenge_ticket",
            rarity="rare",
            image_data=image_buffer.getvalue(),
            stock_limit=2,
            is_unique=False,
        )
        item = next(
            row
            for row in quest_service.list_store_items(self.student_id)
            if row["id"] == item_id
        )
        self.assertEqual(item["available_stock"], 2)
        self.assertTrue(bytes(item["image_data"]).startswith(b"\x89PNG"))
        with self.assertRaisesRegex(ValueError, "could not be decoded"):
            quest_service.create_store_item(
                self.admin_id,
                "Ảnh lỗi",
                "",
                5,
                image_data=b"not an image",
            )
        with self.assertRaises(PermissionError):
            quest_service.update_store_item(
                self.teacher_id,
                item_id,
                "Không hợp lệ",
                "",
                10,
                category="title",
                rarity="common",
            )

        quest_service.update_store_item(
            self.admin_id,
            item_id,
            "Vé thám hiểm sửa đổi",
            "Vé đã cập nhật.",
            20,
            category="title",
            rarity="epic",
            remove_image=True,
            stock_limit=5,
            is_unique=True,
            is_active=False,
        )
        updated_item = next(
            row
            for row in quest_service.list_store_items(self.student_id)
            if row["id"] == item_id
        )
        self.assertEqual(updated_item["category"], "title")
        self.assertEqual(updated_item["rarity"], "epic")
        self.assertEqual(updated_item["cost_gp"], 20)
        self.assertIsNone(updated_item["image_data"])
        self.assertFalse(updated_item["is_active"])
        quest_service.delete_store_item(self.admin_id, item_id)
        with self.assertRaises(LookupError):
            quest_service.update_store_item(
                self.admin_id,
                item_id,
                "Missing",
                "",
                1,
                category="badge",
                rarity="common",
            )

    def test_repeatable_item_purchase_request_is_idempotent_and_account_scoped(self) -> None:
        with closing(database.get_connection()) as connection, connection:
            connection.execute(
                """
                INSERT INTO player_profiles (user_id, total_xp, total_gp, level)
                VALUES (?, 0, 40, 1)
                """,
                (self.student_id,),
            )
        item_id = quest_service.create_store_item(
            self.admin_id,
            "Gợi ý trò chơi",
            "Một gợi ý cho lượt chơi.",
            10,
            category="game_hint",
            is_unique=False,
        )
        request_key = "knowledge-store-order-001"
        first_id = quest_service.purchase_store_item(
            self.student_id, item_id, request_key=request_key
        )
        retry_id = quest_service.purchase_store_item(
            self.student_id, item_id, request_key=request_key
        )
        self.assertEqual(retry_id, first_id)
        self.assertEqual(
            quest_service.get_player_profile(self.student_id)["total_gp"], 30
        )
        self.assertEqual(
            quest_service.list_store_inventory(self.student_id)[0]["quantity"], 1
        )
        with self.assertRaises(PermissionError):
            quest_service.purchase_store_item(
                self.teammate_id, item_id, request_key=request_key
            )
        with self.assertRaises(ValueError):
            quest_service.purchase_store_item(
                self.student_id,
                item_id + 1,
                request_key=request_key,
            )
        quest_service.purchase_store_item(
            self.student_id,
            item_id,
            request_key="knowledge-store-order-002",
        )
        self.assertEqual(
            quest_service.list_store_inventory(self.student_id)[0]["quantity"], 2
        )
        self.assertEqual(
            quest_service.get_player_profile(self.student_id)["total_gp"], 20
        )
        limited_item_id = quest_service.create_store_item(
            self.admin_id,
            "Vé giới hạn",
            "Chỉ có một chiếc.",
            5,
            category="challenge_ticket",
            stock_limit=1,
        )
        quest_service.purchase_store_item(
            self.student_id,
            limited_item_id,
            request_key="knowledge-store-order-003",
        )
        with self.assertRaisesRegex(ValueError, "sold out"):
            quest_service.purchase_store_item(
                self.student_id,
                limited_item_id,
                request_key="knowledge-store-order-004",
            )
        limited_item = next(
            row
            for row in quest_service.list_store_items(self.student_id)
            if row["id"] == limited_item_id
        )
        self.assertEqual(limited_item["available_stock"], 0)
        self.assertEqual(
            quest_service.get_player_profile(self.student_id)["total_gp"], 15
        )

    def test_store_schema_migration_preserves_legacy_purchases(self) -> None:
        connection = database.get_connection()
        try:
            connection.execute("PRAGMA foreign_keys = OFF")
            for table in (
                "store_inventory_events",
                "store_loadout",
                "store_inventory",
                "store_purchases",
                "store_items",
            ):
                connection.execute(f"DROP TABLE {table}")
            connection.executescript(
                """
                CREATE TABLE store_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    cost_gp INTEGER NOT NULL CHECK (cost_gp > 0),
                    is_active INTEGER NOT NULL DEFAULT 1
                        CHECK (is_active IN (0, 1)),
                    created_by INTEGER NOT NULL REFERENCES users(id),
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE store_purchases (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    item_id INTEGER NOT NULL REFERENCES store_items(id),
                    user_id INTEGER NOT NULL REFERENCES users(id),
                    cost_gp INTEGER NOT NULL CHECK (cost_gp > 0),
                    purchased_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
            item_cursor = connection.execute(
                """
                INSERT INTO store_items (name, description, cost_gp, created_by)
                VALUES ('Phần thưởng cũ', 'Không được mất', 12, ?)
                """,
                (self.admin_id,),
            )
            item_id = int(item_cursor.lastrowid)
            connection.execute(
                """
                INSERT INTO store_purchases (
                    item_id, user_id, cost_gp, purchased_at
                ) VALUES (?, ?, 12, '2026-01-02T03:04:05Z')
                """,
                (item_id, self.student_id),
            )
            connection.commit()
        finally:
            connection.close()

        database.initialize_database()
        inventory = quest_service.list_store_inventory(self.student_id)
        self.assertEqual(len(inventory), 1)
        self.assertEqual(inventory[0]["name"], "Phần thưởng cũ")
        self.assertEqual(inventory[0]["quantity"], 1)
        history = quest_service.list_store_purchases(self.student_id)
        self.assertEqual(history[0]["item_name"], "Phần thưởng cũ")
        self.assertEqual(history[0]["cost_gp"], 12)
        self.assertEqual(history[0]["purchased_at"], "2026-01-02T03:04:05Z")

    def test_store_purchase_ui_requires_confirmation_and_survives_reload(self) -> None:
        import auth_service
        from streamlit.testing.v1 import AppTest

        with closing(database.get_connection()) as connection, connection:
            connection.execute(
                """
                INSERT INTO player_profiles (user_id, total_xp, total_gp, level)
                VALUES (?, 0, 50, 1)
                """,
                (self.student_id,),
            )
        item_id = quest_service.create_store_item(
            self.admin_id,
            "Khung xác nhận",
            "Phần thưởng kiểm tra giao diện.",
            20,
            category="profile_frame",
        )
        app = AppTest.from_string(
            "from pages.modules import knowledge_store\nknowledge_store.render()"
        )
        app.session_state[auth_service.SESSION_USER_ID_KEY] = self.student_id
        app.run(timeout=30)
        self.assertFalse(app.exception, app.exception)
        self.assertEqual(
            quest_service.get_player_profile(self.student_id)["total_gp"], 50
        )

        app.button(key=f"store_buy_{item_id}").click().run(timeout=30)
        self.assertFalse(app.exception, app.exception)
        self.assertTrue(
            any(
                button.key == f"store_confirm_purchase_{item_id}"
                for button in app.button
            )
        )
        self.assertEqual(
            quest_service.get_player_profile(self.student_id)["total_gp"], 50
        )

        app.button(key=f"store_confirm_purchase_{item_id}").click().run(
            timeout=30
        )
        self.assertFalse(app.exception, app.exception)
        app.run(timeout=30)
        self.assertEqual(
            quest_service.get_player_profile(self.student_id)["total_gp"], 30
        )
        self.assertEqual(len(quest_service.list_store_purchases(self.admin_id)), 1)

    def test_legacy_quest_rows_are_preserved_and_archived_by_migration(self) -> None:
        with closing(database.get_connection()) as connection:
            with connection:
                cursor = connection.execute(
                    "INSERT INTO quests (title, description) VALUES (?, ?)",
                    ("Nhiệm vụ cũ", "Dữ liệu cần giữ"),
                )
                quest_id = int(cursor.lastrowid)
        database.initialize_database()
        with closing(database.get_connection()) as connection:
            row = connection.execute(
                "SELECT title, description, is_active FROM quests WHERE id = ?",
                (quest_id,),
            ).fetchone()
        self.assertEqual(row["title"], "Nhiệm vụ cũ")
        self.assertEqual(row["description"], "Dữ liệu cần giữ")
        self.assertEqual(row["is_active"], 0)


if __name__ == "__main__":
    unittest.main()
