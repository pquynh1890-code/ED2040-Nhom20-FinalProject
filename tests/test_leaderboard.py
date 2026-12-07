from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

import database
import leaderboard_service
import quest_service


class LeaderboardTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_database_path = database.DATABASE_PATH
        database.DATABASE_PATH = Path(self.temp_dir.name) / "eduquest_leaderboard.db"
        database.initialize_database()
        self.admin_id = self._create_user(
            "administrator", "leader-admin@example.com", "Leader Admin"
        )
        self.teacher_id = self._create_user(
            "teacher", "leader-teacher@example.com", "Leader Teacher"
        )
        self.other_teacher_id = self._create_user(
            "teacher", "leader-other-teacher@example.com", "Other Teacher"
        )
        self.organizer_id = self._create_user(
            "activity_organizer", "leader-organizer@example.com", "Leader Organizer"
        )
        self.other_organizer_id = self._create_user(
            "activity_organizer",
            "leader-other-organizer@example.com",
            "Other Organizer",
        )
        self.student_id = self._create_user(
            "student", "leader-student@example.com", "Student Alpha"
        )
        self.other_student_id = self._create_user(
            "student", "leader-other-student@example.com", "Student Beta"
        )
        self.outsider_id = self._create_user(
            "student", "leader-outsider@example.com", "Student Outside"
        )
        self.class_id = database.create_class(
            self.teacher_id, "Toán học", "MATH101", "", "Toán", "2026-2027"
        )
        self.other_class_id = database.create_class(
            self.other_teacher_id, "Vật lý", "PHY101", "", "Vật lý", "2026-2027"
        )
        self._join_class(self.student_id, self.class_id)
        self._join_class(self.other_student_id, self.class_id)
        self._join_class(self.outsider_id, self.other_class_id)
        self.event_id = self._create_event(
            self.organizer_id, "Tuần lễ tri thức", self.student_id
        )
        self.other_event_id = self._create_event(
            self.other_organizer_id, "Sự kiện riêng", self.outsider_id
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

    @staticmethod
    def _join_class(student_id: int, class_id: int) -> None:
        with closing(database.get_connection()) as connection:
            code = connection.execute(
                "SELECT join_code FROM classes WHERE id = ?", (class_id,)
            ).fetchone()["join_code"]
        database.join_class(student_id, code)

    def _create_event(self, organizer_id: int, title: str, student_id: int) -> int:
        with closing(database.get_connection()) as connection, connection:
            cursor = connection.execute(
                """
                INSERT INTO events (title, join_code, organizer_id)
                VALUES (?, ?, ?)
                """,
                (title, f"EV{organizer_id:06d}", organizer_id),
            )
            event_id = int(cursor.lastrowid)
            connection.execute(
                "INSERT INTO event_members (event_id, user_id) VALUES (?, ?)",
                (event_id, student_id),
            )
        return event_id

    def _set_profile(self, student_id: int, xp: int, gp: int, level: int = 1) -> None:
        with closing(database.get_connection()) as connection, connection:
            connection.execute(
                """
                INSERT INTO player_profiles (user_id, total_xp, total_gp, level)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    total_xp = excluded.total_xp,
                    total_gp = excluded.total_gp,
                    level = excluded.level
                """,
                (student_id, xp, gp, level),
            )

    def _add_reward(
        self,
        student_id: int,
        xp: int,
        gp: int,
        created_at: str,
        *,
        class_id: int | None = None,
        event_id: int | None = None,
    ) -> int:
        with closing(database.get_connection()) as connection, connection:
            cursor = connection.execute(
                """
                INSERT INTO quests (
                    title, creator_id, event_id, is_active
                ) VALUES (?, ?, ?, 1)
                """,
                ("Test quest", self.teacher_id, event_id),
            )
            quest_id = int(cursor.lastrowid)
            if class_id is not None:
                connection.execute(
                    "INSERT INTO quest_classes (quest_id, class_id) VALUES (?, ?)",
                    (quest_id, class_id),
                )
            submission = connection.execute(
                """
                INSERT INTO quest_submissions (quest_id, student_id, status)
                VALUES (?, ?, 'completed')
                """,
                (quest_id, student_id),
            )
            submission_id = int(submission.lastrowid)
            connection.execute(
                """
                INSERT INTO reward_transactions (
                    submission_id, user_id, xp_amount, gp_amount, granted_by,
                    created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    submission_id,
                    student_id,
                    xp,
                    gp,
                    self.teacher_id,
                    created_at,
                ),
            )
            return quest_id

    def _add_game_attempt(
        self,
        student_id: int,
        score: int,
        finished_at: str,
        class_id: int,
        xp: int = 0,
        gp: int = 0,
    ) -> int:
        with closing(database.get_connection()) as connection, connection:
            quiz = connection.execute(
                """
                INSERT INTO quizzes (
                    teacher_id, title, mode, delivery_mode, starts_at, closes_at,
                    duration_seconds, question_count, join_code
                ) VALUES (?, 'Test game', 'arena', 'assignment', ?, ?, 300, 1, ?)
                """,
                (
                    self.teacher_id,
                    "2026-01-01T00:00:00+00:00",
                    "2027-01-01T00:00:00+00:00",
                    f"QZ{student_id:06d}{score:03d}",
                ),
            )
            quiz_id = int(quiz.lastrowid)
            connection.execute(
                "INSERT INTO quiz_classes (quiz_id, class_id) VALUES (?, ?)",
                (quiz_id, class_id),
            )
            attempt = connection.execute(
                """
                INSERT INTO quiz_attempts (
                    quiz_id, user_id, status, started_at, deadline_at,
                    question_started_at, question_deadline_at, score, max_score,
                    finished_at
                ) VALUES (?, ?, 'submitted', ?, ?, ?, ?, ?, 100, ?)
                """,
                (
                    quiz_id,
                    student_id,
                    finished_at,
                    finished_at,
                    finished_at,
                    finished_at,
                    score,
                    finished_at,
                ),
            )
            attempt_id = int(attempt.lastrowid)
            if xp or gp:
                connection.execute(
                    """
                    INSERT INTO quiz_reward_transactions (
                        attempt_id, user_id, xp_amount, gp_amount, granted_by,
                        created_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        attempt_id,
                        student_id,
                        xp,
                        gp,
                        self.teacher_id,
                        finished_at,
                    ),
                )
            return attempt_id

    def test_global_and_class_leaderboards_use_existing_profile_balances(self) -> None:
        self._set_profile(self.student_id, 900, 80, 10)
        self._set_profile(self.other_student_id, 1200, 40, 13)

        global_board = leaderboard_service.get_leaderboard(
            self.admin_id, metric="xp", scope="global", period="all"
        )
        self.assertEqual(global_board["rows"][0]["user_id"], self.other_student_id)
        self.assertEqual(global_board["rows"][1]["current_xp"], 900)

        class_board = leaderboard_service.get_leaderboard(
            self.teacher_id,
            metric="gp",
            scope="class",
            class_id=self.class_id,
            period="all",
        )
        self.assertEqual(
            {row["user_id"] for row in class_board["rows"]},
            {self.student_id, self.other_student_id},
        )
        with self.assertRaises(PermissionError):
            leaderboard_service.get_leaderboard(
                self.teacher_id,
                scope="class",
                class_id=self.other_class_id,
            )

        self._set_profile(self.student_id, 1400, 80, 15)
        updated_board = leaderboard_service.get_leaderboard(
            self.admin_id, metric="xp", scope="global", period="all"
        )
        self.assertEqual(updated_board["rows"][0]["user_id"], self.student_id)

    def test_week_and_month_windows_rank_real_rewards_and_game_scores(self) -> None:
        today = date.today()
        timestamp = datetime.combine(today, time(hour=12), timezone.utc).isoformat()
        self._set_profile(self.student_id, 1000, 100, 10)
        self._set_profile(self.other_student_id, 1500, 100, 15)
        self._add_reward(
            self.student_id, 100, 20, timestamp, class_id=self.class_id
        )
        self._add_reward(
            self.other_student_id, 50, 20, timestamp, class_id=self.class_id
        )
        self._add_game_attempt(
            self.student_id, 80, timestamp, self.class_id, xp=30, gp=5
        )
        self._add_game_attempt(
            self.other_student_id, 100, timestamp, self.class_id, xp=10, gp=2
        )

        weekly = leaderboard_service.get_leaderboard(
            self.teacher_id,
            metric="xp",
            period="week",
            scope="class",
            class_id=self.class_id,
        )
        monthly = leaderboard_service.get_leaderboard(
            self.teacher_id,
            metric="games",
            period="month",
            scope="class",
            class_id=self.class_id,
        )
        self.assertEqual(weekly["rows"][0]["user_id"], self.student_id)
        self.assertEqual(weekly["rows"][0]["score"], 130)
        self.assertEqual(monthly["rows"][0]["user_id"], self.other_student_id)
        self.assertEqual(monthly["rows"][0]["game_score"], 100)

    def test_monthly_gp_net_and_achievement_counts_exclude_prior_period_activity(self) -> None:
        today = date.today()
        this_month = datetime.combine(today, time(hour=12), timezone.utc).isoformat()
        previous_month_day = today.replace(day=1) - timedelta(days=1)
        previous_month = datetime.combine(
            previous_month_day, time(hour=12), timezone.utc
        ).isoformat()
        self._set_profile(self.student_id, 700, 100, 8)
        self._set_profile(self.other_student_id, 900, 200, 10)
        self._add_reward(
            self.student_id, 50, 20, this_month, class_id=self.class_id
        )
        self._add_reward(
            self.other_student_id, 500, 300, previous_month, class_id=self.class_id
        )
        with closing(database.get_connection()) as connection, connection:
            connection.execute(
                """
                INSERT INTO player_achievements (user_id, achievement_key)
                VALUES (?, 'quest_first')
                """,
                (self.student_id,),
            )
        item_id = quest_service.create_store_item(
            self.admin_id, "Monthly leaderboard test item", "", 10
        )
        quest_service.purchase_store_item(self.student_id, item_id)

        monthly_gp = leaderboard_service.get_leaderboard(
            self.teacher_id,
            metric="gp",
            period="month",
            scope="class",
            class_id=self.class_id,
        )
        monthly_badges = leaderboard_service.get_leaderboard(
            self.teacher_id,
            metric="achievements",
            period="month",
            scope="class",
            class_id=self.class_id,
        )
        self.assertEqual(monthly_gp["rows"][0]["user_id"], self.student_id)
        self.assertEqual(monthly_gp["rows"][0]["score"], 10)
        self.assertEqual(monthly_badges["rows"][0]["user_id"], self.student_id)
        self.assertEqual(monthly_badges["rows"][0]["score"], 1)

    def test_event_organizer_is_limited_to_event_contributions(self) -> None:
        self._set_profile(self.student_id, 2500, 600, 25)
        event_date = datetime.now(timezone.utc).isoformat()
        self._add_reward(
            self.student_id,
            75,
            15,
            event_date,
            event_id=self.event_id,
        )
        board = leaderboard_service.get_leaderboard(
            self.organizer_id,
            metric="xp",
            period="all",
            scope="event",
            event_id=self.event_id,
        )
        self.assertEqual(board["rows"][0]["score"], 75)
        self.assertIsNone(board["rows"][0]["current_xp"])
        self.assertIsNone(board["rows"][0]["level"])
        profile = leaderboard_service.get_student_profile(
            self.organizer_id,
            self.student_id,
            scope="event",
            event_id=self.event_id,
        )
        self.assertEqual(profile["event_xp_earned"], 75)
        self.assertNotIn("total_xp", profile)
        with self.assertRaises(PermissionError):
            leaderboard_service.get_leaderboard(
                self.organizer_id,
                scope="event",
                event_id=self.other_event_id,
            )
        with self.assertRaises(PermissionError):
            leaderboard_service.get_leaderboard(
                self.teacher_id,
                scope="event",
                event_id=self.event_id,
            )

    def test_rank_improvement_is_notified_once_and_history_persists(self) -> None:
        self._set_profile(self.student_id, 400, 10)
        self._set_profile(self.other_student_id, 800, 10)
        baseline = leaderboard_service.get_leaderboard(
            self.student_id, metric="xp", scope="global", period="all"
        )
        self.assertIsNone(baseline["rank_change"])
        self._set_profile(self.student_id, 900, 10)
        improved = leaderboard_service.get_leaderboard(
            self.student_id, metric="xp", scope="global", period="all"
        )
        self.assertEqual(
            improved["rank_change"], {"previous_rank": 2, "rank": 1}
        )
        repeated = leaderboard_service.get_leaderboard(
            self.student_id, metric="xp", scope="global", period="all"
        )
        self.assertIsNone(repeated["rank_change"])
        self.assertEqual([entry["rank"] for entry in repeated["rank_history"]], [1, 2])

        database.initialize_database()
        persisted = leaderboard_service.get_leaderboard(
            self.student_id, metric="xp", scope="global", period="all"
        )
        self.assertEqual([entry["rank"] for entry in persisted["rank_history"]], [1, 2])

    def test_completed_period_awards_are_idempotent_and_never_change_wallets(self) -> None:
        self._set_profile(self.student_id, 300, 200)
        self._set_profile(self.other_student_id, 200, 150)
        current_monday = date.today() - timedelta(days=date.today().weekday())
        last_week = current_monday - timedelta(days=7)
        award_date = datetime.combine(
            last_week + timedelta(days=1), time(hour=12), timezone.utc
        ).isoformat()
        self._add_reward(
            self.student_id, 120, 25, award_date, class_id=self.class_id
        )
        self._add_reward(
            self.other_student_id, 80, 20, award_date, class_id=self.class_id
        )

        first = leaderboard_service.get_leaderboard(
            self.teacher_id,
            metric="xp",
            period="week",
            scope="class",
            class_id=self.class_id,
        )
        second = leaderboard_service.get_leaderboard(
            self.teacher_id,
            metric="xp",
            period="week",
            scope="class",
            class_id=self.class_id,
        )
        self.assertEqual(len(first["awards"]), 2)
        self.assertEqual(len(second["awards"]), 2)
        self.assertEqual(
            first["awards"][0]["title"],
            "Quán quân tuần",
        )
        self.assertEqual(
            quest_service.get_player_profile(self.student_id)["total_gp"], 200
        )
        self.assertEqual(
            quest_service.get_player_profile(self.other_student_id)["total_gp"], 150
        )
        with closing(database.get_connection()) as connection:
            count = connection.execute(
                "SELECT COUNT(*) FROM leaderboard_awards"
            ).fetchone()[0]
        self.assertEqual(count, 2)

    def test_roles_cannot_expand_their_scope_or_select_another_students_profile(self) -> None:
        with self.assertRaises(PermissionError):
            leaderboard_service.get_leaderboard(
                self.teacher_id, scope="global"
            )
        with self.assertRaises(PermissionError):
            leaderboard_service.get_leaderboard(
                self.organizer_id, scope="global"
            )
        with self.assertRaises(PermissionError):
            leaderboard_service.get_leaderboard(
                self.student_id,
                scope="class",
                class_id=self.other_class_id,
            )
        with self.assertRaises(PermissionError):
            leaderboard_service.get_leaderboard(
                self.student_id,
                scope="event",
                event_id=self.event_id,
            )
        with self.assertRaises(PermissionError):
            leaderboard_service.get_student_profile(
                self.teacher_id,
                self.outsider_id,
                scope="class",
                class_id=self.class_id,
            )
        with self.assertRaises(ValueError):
            leaderboard_service.get_leaderboard(
                self.organizer_id,
                metric="games",
                scope="event",
                event_id=self.event_id,
            )

    def test_student_leaderboard_page_renders_rankings_and_profile(self) -> None:
        from streamlit.testing.v1 import AppTest

        self._set_profile(self.student_id, 350, 45, 4)
        project_root = str(Path(__file__).resolve().parents[1])
        script = f"""
import sys
sys.path.insert(0, {project_root!r})
import streamlit as st
import auth_service
from pages.modules import leaderboards
st.session_state[auth_service.SESSION_USER_ID_KEY] = {self.student_id}
leaderboards.render()
"""
        app = AppTest.from_string(script).run()
        self.assertFalse(app.exception)
        self.assertTrue(any("Leaderboard" in item.value for item in app.title))
        self.assertTrue(app.dataframe)
        self.assertTrue(any("Hồ sơ thành tích" in item.value for item in app.subheader))

    def test_staff_pages_render_only_their_role_scopes(self) -> None:
        from streamlit.testing.v1 import AppTest

        project_root = str(Path(__file__).resolve().parents[1])
        for user_id, expected_scope in (
            (self.teacher_id, ["Theo lớp"]),
            (self.organizer_id, ["Theo sự kiện"]),
            (
                self.admin_id,
                ["Toàn hệ thống", "Theo lớp", "Theo sự kiện"],
            ),
        ):
            script = f"""
import sys
sys.path.insert(0, {project_root!r})
import streamlit as st
import auth_service
from pages.modules import leaderboards
st.session_state[auth_service.SESSION_USER_ID_KEY] = {user_id}
leaderboards.render()
"""
            app = AppTest.from_string(script).run()
            self.assertFalse(app.exception)
            self.assertEqual(list(app.segmented_control[0].options), expected_scope)
