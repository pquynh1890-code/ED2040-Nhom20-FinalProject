from __future__ import annotations

from datetime import datetime, timedelta, timezone
import tempfile
import unittest
from pathlib import Path

import dashboard_service
import database
import quest_service
import quiz_service


class DashboardServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_database_path = database.DATABASE_PATH
        database.DATABASE_PATH = Path(self.temp_dir.name) / "eduquest_dashboard.db"
        database.initialize_database()
        self.admin_id = self._create_user(
            "administrator", "admin@example.com", "Admin"
        )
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
            "student", "student@example.com", "Student"
        )
        self.other_student_id = self._create_user(
            "student", "other-student@example.com", "Other Student"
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

    def _create_class(self, teacher_id: int, code: str) -> int:
        return database.create_class(
            teacher_id, code, code, "", "Test subject", "2026-2027"
        )

    def _create_quest(self, teacher_id: int, class_id: int, title: str) -> int:
        return quest_service.create_quest(
            teacher_id,
            title,
            "Dashboard scope test",
            "",
            "",
            "individual",
            "daily",
            "easy",
            "2099-12-31T23:59:59Z",
            0,
            0,
            "",
            [class_id],
        )

    def test_teacher_metrics_are_limited_to_the_teachers_own_classes_and_quests(
        self,
    ) -> None:
        own_class = self._create_class(self.teacher_id, "OWN001")
        other_class_one = self._create_class(self.other_teacher_id, "OTHER01")
        other_class_two = self._create_class(self.other_teacher_id, "OTHER02")
        self._create_quest(self.teacher_id, own_class, "Own quest")
        self._create_quest(self.other_teacher_id, other_class_one, "Other quest 1")
        self._create_quest(self.other_teacher_id, other_class_two, "Other quest 2")

        own_stats = dashboard_service.get_teacher_dashboard_stats(self.teacher_id)
        other_stats = dashboard_service.get_teacher_dashboard_stats(
            self.other_teacher_id
        )

        self.assertEqual(own_stats["class_count"], 1)
        self.assertEqual(own_stats["active_quest_count"], 1)
        self.assertEqual(other_stats["class_count"], 2)
        self.assertEqual(other_stats["active_quest_count"], 2)
        with self.assertRaises(PermissionError):
            dashboard_service.get_teacher_dashboard_stats(self.student_id)

    def test_organizer_metrics_use_only_owned_event_rosters_and_activity(self) -> None:
        event_ids = []
        for organizer_id, title in (
            (self.organizer_id, "Organizer event"),
            (self.other_organizer_id, "Other organizer event"),
        ):
            event_ids.append(
                quest_service.create_event(
                    self.admin_id,
                    title,
                    "Dashboard scope test",
                    organizer_id,
                    True,
                    True,
                    True,
                )
            )
        events = [
            next(
                row
                for row in quest_service.list_events(organizer_id)
                if row["id"] == event_id
            )
            for organizer_id, event_id in zip(
                (self.organizer_id, self.other_organizer_id), event_ids
            )
        ]
        quest_service.join_event(self.student_id, events[0]["join_code"])
        quest_service.join_event(self.other_student_id, events[1]["join_code"])

        now = datetime.now(timezone.utc)
        quiz_id = quiz_service.create_quiz(
            teacher_id=self.other_organizer_id,
            title="Completed event game",
            description="",
            class_ids=[],
            mode="arena",
            delivery_mode="assignment",
            starts_at=(now - timedelta(minutes=1)).isoformat(),
            closes_at=(now + timedelta(days=1)).isoformat(),
            duration_seconds=600,
            question_count=1,
            seconds_per_question=0,
            feedback_mode="immediate",
            xp_reward=0,
            gp_reward=0,
            event_id=event_ids[1],
        )
        quiz_service.add_question(
            self.other_organizer_id,
            quiz_id,
            "Event question",
            "single",
            "A | Correct\nB | Wrong",
            "A",
            "",
            10,
        )
        quiz_service.publish_quiz(self.other_organizer_id, quiz_id)
        attempt_id = quiz_service.start_attempt(self.other_student_id, quiz_id)
        question = quiz_service.get_attempt_view(
            self.other_student_id, attempt_id
        )["question"]
        quiz_service.submit_answer(
            self.other_student_id,
            attempt_id,
            question["id"],
            question["options"]["choices"][0]["id"],
        )

        own_stats = dashboard_service.get_organizer_dashboard_stats(
            self.organizer_id
        )
        other_stats = dashboard_service.get_organizer_dashboard_stats(
            self.other_organizer_id
        )

        self.assertEqual(own_stats["event_count"], 1)
        self.assertEqual(own_stats["registration_count"], 1)
        self.assertEqual(own_stats["participant_count"], 0)
        self.assertEqual(own_stats["completed_participant_count"], 0)
        self.assertEqual(other_stats["event_count"], 1)
        self.assertEqual(other_stats["registration_count"], 1)
        self.assertEqual(other_stats["participant_count"], 1)
        self.assertEqual(other_stats["completed_participant_count"], 1)
        with self.assertRaises(PermissionError):
            dashboard_service.get_organizer_dashboard_stats(self.teacher_id)


if __name__ == "__main__":
    unittest.main()
