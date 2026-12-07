from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import database
import quiz_bulk_import
import quiz_service
import quest_service
from pages.modules import quiz_battle


class QuizBattleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_database_path = database.DATABASE_PATH
        database.DATABASE_PATH = Path(self.temp_dir.name) / "eduquest_quiz.db"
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
        self.student_id = self._create_user(
            "student", "student@example.com", "Student One"
        )
        self.teammate_id = self._create_user(
            "student", "teammate@example.com", "Student Two"
        )
        self.outsider_id = self._create_user(
            "student", "outsider@example.com", "Student Outside"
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

    def _create_quiz(self, **overrides: object) -> int:
        now = datetime.now(timezone.utc)
        values: dict[str, object] = {
            "teacher_id": self.teacher_id,
            "title": "Đấu trường Sinh học",
            "description": "Kiểm tra kiến thức",
            "class_ids": [self.class_id],
            "mode": "arena",
            "delivery_mode": "assignment",
            "starts_at": (now - timedelta(minutes=1)).isoformat(),
            "closes_at": (now + timedelta(days=2)).isoformat(),
            "duration_seconds": 600,
            "question_count": 1,
            "seconds_per_question": 30,
            "feedback_mode": "immediate",
            "xp_reward": 100,
            "gp_reward": 20,
            "max_attempts": 1,
        }
        values.update(overrides)
        return quiz_service.create_quiz(**values)

    def _add_question(
        self,
        quiz_id: int,
        question_type: str = "single",
        choices_text: str = "A | Đáp án A\nB | Đáp án B",
        correct_text: str = "A",
        points: int = 10,
    ) -> int:
        return quiz_service.add_question(
            self.teacher_id,
            quiz_id,
            f"Câu hỏi {question_type}",
            question_type,
            choices_text,
            correct_text,
            "Giải thích đáp án.",
            points,
        )

    def test_paused_student_fragment_does_not_require_question_fields(self) -> None:
        paused_view = {
            "title": "Paused Quiz Battle",
            "status": "active",
            "is_paused": True,
        }
        with (
            patch.object(
                quiz_battle.quiz_service,
                "get_attempt_view",
                return_value=paused_view,
            ),
            patch.object(quiz_battle.st, "subheader"),
            patch.object(quiz_battle.st, "warning"),
        ):
            quiz_battle._render_active_attempt(self.student_id, 999)

    def test_quiz_types_keep_answer_keys_private_and_award_once(self) -> None:
        quiz_id = self._create_quiz(question_count=4)
        self._add_question(quiz_id, "single")
        self._add_question(
            quiz_id,
            "multiple",
            "A | Một\nB | Hai\nC | Ba",
            "A,C",
        )
        self._add_question(
            quiz_id,
            "true_false",
            "",
            "true",
        )
        self._add_question(
            quiz_id,
            "matching",
            "Mặt trời | Ngôi sao\nTrái đất | Hành tinh",
            "",
        )
        quiz_service.publish_quiz(self.teacher_id, quiz_id)
        attempt_id = quiz_service.start_attempt(self.student_id, quiz_id)

        for _ in range(4):
            view = quiz_service.get_attempt_view(self.student_id, attempt_id)
            question = view["question"]
            self.assertNotIn("answer_key", question)
            self.assertNotIn("answer_key_json", question)
            with closing(database.get_connection()) as connection:
                row = connection.execute(
                    "SELECT answer_key_json FROM quiz_questions WHERE id = ?",
                    (question["id"],),
                ).fetchone()
            answer_key = json.loads(row["answer_key_json"])
            response = quiz_service.submit_answer(
                self.student_id, attempt_id, question["id"], answer_key
            )
            self.assertTrue(response["is_correct"])

        duplicate = quiz_service.submit_answer(
            self.student_id,
            attempt_id,
            question["id"],
            answer_key,
        )
        self.assertTrue(duplicate["duplicate"])
        result = quiz_service.get_attempt_result(self.student_id, attempt_id)
        self.assertEqual(result["correct_count"], 4)
        self.assertEqual(result["accuracy_rate"], 1.0)
        self.assertIsNotNone(result["average_response_ms"])
        self.assertEqual(result["xp_awarded"], 100)
        self.assertEqual(result["gp_awarded"], 20)
        self.assertTrue(result["badges"])
        self.assertEqual(
            quest_service.get_player_profile(self.student_id),
            {"total_xp": 100, "total_gp": 20, "level": 2},
        )
        self.assertEqual(
            quiz_service.list_teacher_question_stats(self.teacher_id, quiz_id)[0][
                "answer_count"
            ],
            1,
        )
        rewards = quest_service.list_reward_transactions(self.student_id)
        self.assertEqual(len(rewards), 1)
        self.assertEqual(rewards[0]["reward_type"], "Quiz Battle")
        self.assertEqual(rewards[0]["reward_title"], "Đấu trường Sinh học")
        admin_rewards = quest_service.list_admin_reward_transactions(self.admin_id)
        self.assertEqual(len(admin_rewards), 1)
        self.assertEqual(admin_rewards[0]["reward_type"], "Quiz Battle")
        with closing(database.get_connection()) as connection:
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM quiz_reward_transactions WHERE attempt_id = ?",
                    (attempt_id,),
                ).fetchone()[0],
                1,
            )

    def test_teacher_and_student_permissions_are_checked_in_service(self) -> None:
        quiz_id = self._create_quiz()
        question_id = self._add_question(quiz_id)
        quiz_service.publish_quiz(self.teacher_id, quiz_id)

        with self.assertRaises(PermissionError):
            quiz_service.add_question(
                self.other_teacher_id,
                quiz_id,
                "Unauthorized",
                "single",
                "A | One\nB | Two",
                "A",
                "",
                1,
            )
        with self.assertRaises(PermissionError):
            quiz_service.list_teacher_results(self.other_teacher_id, quiz_id)
        quiz = quiz_service.list_teacher_quizzes(self.teacher_id)[0]
        with self.assertRaises(PermissionError):
            quiz_service.find_quiz_by_code(
                self.outsider_id, str(quiz["join_code"])
            )
        with self.assertRaises(PermissionError):
            quiz_service.start_attempt(self.outsider_id, quiz_id)
        self.assertIsNotNone(question_id)

    def test_legacy_team_and_boss_quizzes_remain_compatible(self) -> None:
        team_quiz_id = self._create_quiz(
            title="Team Battle",
            mode="team",
            team_assignment="random",
            team_count=2,
        )
        self._add_question(team_quiz_id)
        quiz_service.publish_quiz(self.teacher_id, team_quiz_id)
        for student_id in (self.student_id, self.teammate_id):
            attempt_id = quiz_service.start_attempt(student_id, team_quiz_id)
            view = quiz_service.get_attempt_view(student_id, attempt_id)
            answer = view["question"]["options"]["choices"][0]["id"]
            quiz_service.submit_answer(
                student_id, attempt_id, view["question"]["id"], answer
            )
        team_board = quiz_service.list_leaderboard(
            self.teacher_id, team_quiz_id
        )
        self.assertEqual(len(team_board), 2)
        self.assertEqual(sum(row["completed_attempts"] for row in team_board), 2)

        boss_quiz_id = self._create_quiz(
            title="Boss Challenge",
            mode="boss",
            boss_health=1,
            question_count=1,
        )
        self._add_question(boss_quiz_id)
        quiz_service.publish_quiz(self.teacher_id, boss_quiz_id)
        attempt_id = quiz_service.start_attempt(self.student_id, boss_quiz_id)
        view = quiz_service.get_attempt_view(self.student_id, attempt_id)
        answer = view["question"]["options"]["choices"][0]["id"]
        quiz_service.submit_answer(
            self.student_id, attempt_id, view["question"]["id"], answer
        )
        result = quiz_service.get_attempt_result(self.student_id, attempt_id)
        self.assertTrue(result["boss_defeated"])
        self.assertIn("boss_slayer", result["badges"])

    def test_legacy_team_leaderboard_includes_active_attempt_answers(self) -> None:
        quiz_id = self._create_quiz(
            title="Live Team Battle",
            mode="team",
            team_assignment="random",
            team_count=2,
            question_count=2,
        )
        self._add_question(quiz_id)
        self._add_question(quiz_id)
        quiz_service.publish_quiz(self.teacher_id, quiz_id)
        attempt_id = quiz_service.start_attempt(self.student_id, quiz_id)
        question = quiz_service.get_attempt_view(
            self.student_id, attempt_id
        )["question"]
        with closing(database.get_connection()) as connection:
            answer = json.loads(
                connection.execute(
                    "SELECT answer_key_json FROM quiz_questions WHERE id = ?",
                    (question["id"],),
                ).fetchone()["answer_key_json"]
            )
        quiz_service.submit_answer(
            self.student_id, attempt_id, question["id"], answer
        )

        board = quiz_service.list_leaderboard(self.student_id, quiz_id)
        active_team = next(row for row in board if row["score"] > 0)
        self.assertEqual(active_team["completed_attempts"], 0)
        self.assertGreater(active_team["score"], 0)

    def test_timeout_finalizes_attempt_without_duplicate_reward(self) -> None:
        quiz_id = self._create_quiz()
        self._add_question(quiz_id)
        quiz_service.publish_quiz(self.teacher_id, quiz_id)
        attempt_id = quiz_service.start_attempt(self.student_id, quiz_id)
        with closing(database.get_connection()) as connection:
            with connection:
                connection.execute(
                    """
                    UPDATE quiz_attempts
                    SET deadline_at = '2000-01-01T00:00:00Z'
                    WHERE id = ?
                    """,
                    (attempt_id,),
                )
        view = quiz_service.get_attempt_view(self.student_id, attempt_id)
        self.assertEqual(view["status"], "expired")
        self.assertEqual(
            quiz_service.get_attempt_result(self.student_id, attempt_id)[
                "xp_awarded"
            ],
            0,
        )
        with closing(database.get_connection()) as connection:
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM quiz_reward_transactions WHERE attempt_id = ?",
                    (attempt_id,),
                ).fetchone()[0],
                1,
            )

    def test_student_can_replay_within_configured_attempt_limit(self) -> None:
        quiz_id = self._create_quiz(max_attempts=2)
        self._add_question(quiz_id)
        quiz_service.publish_quiz(self.teacher_id, quiz_id)
        first_attempt = quiz_service.start_attempt(self.student_id, quiz_id)
        question = quiz_service.get_attempt_view(
            self.student_id, first_attempt
        )["question"]
        quiz_service.submit_answer(
            self.student_id,
            first_attempt,
            question["id"],
            question["options"]["choices"][0]["id"],
        )
        second_attempt = quiz_service.start_attempt(self.student_id, quiz_id)
        self.assertNotEqual(first_attempt, second_attempt)
        self.assertEqual(
            quiz_service.get_active_attempt(self.student_id, quiz_id),
            second_attempt,
        )

    def test_legacy_random_team_count_cannot_exceed_class_roster(self) -> None:
        quiz_id = self._create_quiz(
            mode="team",
            team_assignment="random",
            team_count=3,
        )
        self._add_question(quiz_id)
        with self.assertRaisesRegex(ValueError, "team count"):
            quiz_service.publish_quiz(self.teacher_id, quiz_id)
        self.assertEqual(
            quiz_service.list_teacher_quizzes(self.teacher_id)[0]["status"],
            "draft",
        )
        with closing(database.get_connection()) as connection:
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM quiz_teams WHERE quiz_id = ?",
                    (quiz_id,),
                ).fetchone()[0],
                0,
            )

    def test_quiz_schema_migration_is_repeatable_and_keeps_existing_records(self) -> None:
        quiz_id = self._create_quiz()
        self._add_question(quiz_id)
        database.initialize_database()
        self.assertEqual(len(quiz_service.list_teacher_quizzes(self.teacher_id)), 1)
        self.assertEqual(
            len(quiz_service.list_teacher_questions(self.teacher_id, quiz_id)), 1
        )

    def test_bulk_parser_accepts_twenty_questions_and_all_supported_types(self) -> None:
        blocks = []
        for number in range(1, 21):
            kind = number % 4
            if kind == 0:
                body = (
                    "LOẠI: Nối cặp\nNỐI CẶP:\n"
                    "- Khái niệm | Định nghĩa\n- Ví dụ | Minh họa\n"
                )
            elif kind == 1:
                body = (
                    "LOẠI: Đúng/Sai\nA. Đúng\nB. Sai\n"
                    "ĐÁP ÁN: A\n"
                )
            elif kind == 2:
                body = (
                    "LOẠI: Trắc nghiệm nhiều đáp án\n"
                    "A. Một\nB. Hai\nC. Ba\nĐÁP ÁN: A,C\n"
                )
            else:
                body = "A. Một\nB. Hai\nĐÁP ÁN: B\n"
            blocks.append(
                f"CÂU {number}: Nội dung câu hỏi số {number}?\n"
                f"{body}GIẢI THÍCH: Giải thích câu {number}.\n"
                "ĐIỂM: 10\nĐỘ KHÓ: Dễ"
            )

        parsed = quiz_bulk_import.parse_bulk_questions("\n\n".join(blocks))

        self.assertEqual(len(parsed), 20)
        self.assertTrue(all(not question["errors"] for question in parsed))
        self.assertEqual(
            {question["question_type"] for question in parsed},
            {"single", "multiple", "true_false", "matching"},
        )
        self.assertEqual(parsed[0]["difficulty"], "easy")
        sample_path = Path(__file__).parents[1] / "assets" / "quiz_battle_bulk_template.txt"
        sample_questions = quiz_bulk_import.parse_bulk_questions(
            sample_path.read_text(encoding="utf-8")
        )
        self.assertEqual(len(sample_questions), 4)
        self.assertTrue(all(not question["errors"] for question in sample_questions))

        true_false = quiz_bulk_import.parse_bulk_questions(
            "CÂU 1: Phát biểu đúng.\nLOẠI: Đúng/Sai\n"
            "A. Đúng\nB. Sai\nĐÁP ÁN: Đúng"
        )[0]
        self.assertFalse(true_false["errors"])
        self.assertEqual(true_false["correct_text"], "true")

    def test_bulk_parser_reports_missing_answers_invalid_keys_and_duplicate_numbers(self) -> None:
        parsed = quiz_bulk_import.parse_bulk_questions(
            "CÂU 1: Chọn một đáp án.\nA. Một\nB. Hai\nĐÁP ÁN: C\n\n"
            "CÂU 1: Chọn thêm một đáp án.\nA. Một\nB. Hai"
        )

        self.assertEqual(len(parsed), 2)
        self.assertTrue(any("listed choices" in error for error in parsed[0]["errors"]))
        self.assertTrue(any("Correct answer" in error for error in parsed[1]["errors"]))
        self.assertTrue(
            all(
                any("bị trùng" in error for error in question["errors"])
                for question in parsed
            )
        )
        too_many = "\n".join(
            f"CÂU {number}: Câu hỏi {number}" for number in range(1, 102)
        )
        with self.assertRaisesRegex(ValueError, "100 câu hỏi"):
            quiz_bulk_import.parse_bulk_questions(too_many)

    def test_bulk_question_errors_check_each_rows_own_number(self) -> None:
        rows = quiz_bulk_import.parse_bulk_questions(
            "CÂU 1: First question\nA. One\nB. Two\nĐÁP ÁN: A\n\n"
            "CÂU 2: Second question\nA. One\nB. Two\nĐÁP ÁN: B"
        )
        errors = quiz_battle._bulk_question_errors(rows)
        self.assertEqual(errors, [[], []])

        rows[1]["question_number"] = 1
        duplicate_errors = quiz_battle._bulk_question_errors(rows)
        self.assertTrue(all(any("bị trùng" in error for error in row) for row in duplicate_errors))

    def test_bulk_save_is_atomic_idempotent_and_teacher_owned(self) -> None:
        quiz_id = self._create_quiz()
        existing_question = self._add_question(quiz_id)
        questions = [
            {
                "prompt": f"Bulk question {number}",
                "question_type": "single",
                "choices_text": "A | One\nB | Two",
                "correct_text": "A",
                "explanation": "",
                "points": 10,
                "difficulty": "easy",
            }
            for number in range(20)
        ]

        first_ids = quiz_service.add_questions(
            self.teacher_id, quiz_id, questions, "bulk-batch-20"
        )
        repeated_ids = quiz_service.add_questions(
            self.teacher_id, quiz_id, questions, "bulk-batch-20"
        )

        self.assertEqual(first_ids, repeated_ids)
        self.assertEqual(len(quiz_service.list_teacher_questions(self.teacher_id, quiz_id)), 21)
        with self.assertRaises(PermissionError):
            quiz_service.add_questions(
                self.other_teacher_id, quiz_id, questions, "other-teacher-batch"
            )
        with self.assertRaisesRegex(ValueError, "already used"):
            quiz_service.add_questions(
                self.teacher_id,
                quiz_id,
                [{**questions[0], "prompt": "Changed question"}],
                "bulk-batch-20",
            )
        with self.assertRaises(ValueError):
            quiz_service.add_questions(
                self.teacher_id,
                quiz_id,
                [questions[0], {**questions[1], "correct_text": "Z"}],
                "invalid-batch",
            )
        self.assertEqual(len(quiz_service.list_teacher_questions(self.teacher_id, quiz_id)), 21)
        self.assertIn(
            existing_question,
            [int(row["id"]) for row in quiz_service.list_teacher_questions(self.teacher_id, quiz_id)],
        )


if __name__ == "__main__":
    unittest.main()
