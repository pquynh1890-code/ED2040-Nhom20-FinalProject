from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

import database
import achievement_service
import quest_service
import quiz_service


class LearningGameTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_database_path = database.DATABASE_PATH
        database.DATABASE_PATH = Path(self.temp_dir.name) / "eduquest_games.db"
        database.initialize_database()
        self.admin_id = self._create_user(
            "administrator", "games-admin@example.com", "Game Admin"
        )
        self.teacher_id = self._create_user(
            "teacher", "games-teacher@example.com", "Game Teacher"
        )
        self.other_teacher_id = self._create_user(
            "teacher", "games-other@example.com", "Other Teacher"
        )
        self.student_id = self._create_user(
            "student", "games-student@example.com", "Game Student"
        )
        self.outsider_id = self._create_user(
            "student", "games-outsider@example.com", "Outside Student"
        )
        self.class_id = database.create_class(
            self.teacher_id, "Khoa học", "SCI101", "", "Khoa học", "2026-2027"
        )
        join_code = database.get_class(self.class_id, self.teacher_id)["join_code"]
        database.join_class(self.student_id, join_code)

    def tearDown(self) -> None:
        database.DATABASE_PATH = self.original_database_path
        self.temp_dir.cleanup()

    @staticmethod
    def _create_user(role: str, email: str, full_name: str) -> int:
        return database.create_user(email, full_name, "test-password-hash", role)

    def _create_game(
        self,
        game_type: str,
        question_count: int,
        game_difficulty: str = "medium",
        xp_reward: int = 100,
        gp_reward: int = 20,
    ) -> int:
        now = datetime.now(timezone.utc)
        return quiz_service.create_quiz(
            teacher_id=self.teacher_id,
            title=f"Test {game_type}",
            description="Game test",
            class_ids=[self.class_id],
            mode="arena",
            delivery_mode="assignment",
            starts_at=(now - timedelta(minutes=1)).isoformat(),
            closes_at=(now + timedelta(days=1)).isoformat(),
            duration_seconds=600,
            question_count=question_count,
            seconds_per_question=0,
            feedback_mode="immediate",
            xp_reward=xp_reward,
            gp_reward=gp_reward,
            game_type=game_type,
            game_difficulty=game_difficulty,
        )

    def _add_question(
        self,
        quiz_id: int,
        prompt: str,
        question_type: str = "single",
        choices_text: str = "A | Đúng\nB | Sai",
        correct_text: str = "A",
        difficulty: str = "medium",
    ) -> int:
        return quiz_service.add_question(
            self.teacher_id,
            quiz_id,
            prompt,
            question_type,
            choices_text,
            correct_text,
            "Giải thích ngắn.",
            10,
            difficulty,
        )

    def test_memory_match_hides_pair_keys_and_awards_once_after_all_pairs(self) -> None:
        quiz_id = self._create_game("memory_match", question_count=2)
        self._add_question(
            quiz_id,
            "Ghép khái niệm",
            "matching",
            "Mặt trời | Ngôi sao\nTrái đất | Hành tinh",
            "",
        )
        self._add_question(quiz_id, "Nước đóng băng ở nhiệt độ nào?")
        quiz_service.publish_quiz(self.teacher_id, quiz_id)
        attempt_id = quiz_service.start_attempt(self.student_id, quiz_id)

        view = quiz_service.get_memory_game_view(self.student_id, attempt_id)
        self.assertEqual(view["total_pairs"], 3)
        self.assertTrue(all(card["text"] is None for card in view["cards"]))
        self.assertNotIn("answer_payload", str(view))
        with self.assertRaises(PermissionError):
            quiz_service.get_memory_game_view(self.outsider_id, attempt_id)

        with closing(database.get_connection()) as connection:
            board = json.loads(
                connection.execute(
                    "SELECT board_json FROM memory_match_states WHERE attempt_id = ?",
                    (attempt_id,),
                ).fetchone()["board_json"]
            )
        cards_by_pair: dict[str, list[str]] = {}
        for card in board["cards"]:
            cards_by_pair.setdefault(card["pair_id"], []).append(card["id"])
        for card_ids in cards_by_pair.values():
            quiz_service.flip_memory_card(self.student_id, attempt_id, card_ids[0])
            view = quiz_service.flip_memory_card(
                self.student_id, attempt_id, card_ids[1]
            )

        result = quiz_service.get_attempt_result(self.student_id, attempt_id)
        self.assertEqual(view["status"], "submitted")
        self.assertEqual(result["correct_count"], 2)
        self.assertEqual(result["memory_moves"], 3)
        self.assertEqual(result["xp_awarded"], 100)
        self.assertEqual(result["gp_awarded"], 20)
        achievement_keys = {
            row["achievement_key"]
            for row in achievement_service.list_player_achievements(
                self.student_id
            )
        }
        self.assertTrue(
            {"game_first", "perfect_score"} <= achievement_keys
        )
        self.assertEqual(
            quest_service.get_player_profile(self.student_id),
            {"total_xp": 100, "total_gp": 20, "level": 2},
        )
        with closing(database.get_connection()) as connection:
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM quiz_reward_transactions WHERE attempt_id = ?",
                    (attempt_id,),
                ).fetchone()[0],
                1,
            )
        self.assertEqual(
            quest_service.list_reward_transactions(self.student_id)[0][
                "reward_type"
            ],
            "Memory Match",
        )

    def test_memory_match_counts_misses_without_recording_false_answers(self) -> None:
        quiz_id = self._create_game("memory_match", question_count=2)
        self._add_question(quiz_id, "First pair")
        self._add_question(quiz_id, "Second pair")
        quiz_service.publish_quiz(self.teacher_id, quiz_id)
        attempt_id = quiz_service.start_attempt(self.student_id, quiz_id)
        with closing(database.get_connection()) as connection:
            board = json.loads(
                connection.execute(
                    "SELECT board_json FROM memory_match_states WHERE attempt_id = ?",
                    (attempt_id,),
                ).fetchone()["board_json"]
            )
        pair_ids = list(board["pairs"])
        first_card = next(
            card["id"]
            for card in board["cards"]
            if card["pair_id"] == pair_ids[0]
        )
        mismatched_card = next(
            card["id"]
            for card in board["cards"]
            if card["pair_id"] == pair_ids[1]
        )

        quiz_service.flip_memory_card(self.student_id, attempt_id, first_card)
        view = quiz_service.flip_memory_card(
            self.student_id, attempt_id, mismatched_card
        )

        self.assertEqual(view["moves"], 1)
        self.assertEqual(view["last_outcome"], "miss")
        self.assertEqual(sum(card["is_flipped"] for card in view["cards"]), 2)
        with closing(database.get_connection()) as connection:
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM quiz_answers WHERE attempt_id = ?",
                    (attempt_id,),
                ).fetchone()[0],
                0,
            )

    def test_dungeon_correct_answers_damage_monster_and_clear_with_badge(self) -> None:
        quiz_id = self._create_game("dungeon_challenge", question_count=2)
        for index in range(2):
            self._add_question(quiz_id, f"Dungeon question {index}")
        quiz_service.publish_quiz(self.teacher_id, quiz_id)
        attempt_id = quiz_service.start_attempt(self.student_id, quiz_id)

        first_view = quiz_service.get_attempt_view(self.student_id, attempt_id)
        self.assertEqual(first_view["player_health"], 3)
        self.assertEqual(first_view["monster_health"], 2)
        for _ in range(2):
            current = quiz_service.get_attempt_view(self.student_id, attempt_id)
            question_id = int(current["question"]["id"])
            with closing(database.get_connection()) as connection:
                row = connection.execute(
                    "SELECT answer_key_json FROM quiz_questions WHERE id = ?",
                    (question_id,),
                ).fetchone()
            answer = json.loads(row["answer_key_json"])
            response = quiz_service.submit_answer(
                self.student_id,
                attempt_id,
                int(current["question"]["id"]),
                answer,
            )
            self.assertTrue(response["is_correct"])

        result = quiz_service.get_attempt_result(self.student_id, attempt_id)
        self.assertTrue(result["dungeon_won"])
        self.assertEqual(result["monster_health"], 0)
        self.assertEqual(result["player_health"], 3)
        self.assertIn("dungeon_cleared", result["badges"])
        self.assertEqual(result["xp_awarded"], 100)
        self.assertEqual(result["gp_awarded"], 20)
        achievement_keys = {
            row["achievement_key"]
            for row in achievement_service.list_player_achievements(
                self.student_id
            )
        }
        self.assertIn("dungeon_cleared", achievement_keys)

    def test_dungeon_ends_at_zero_health_and_does_not_reward_twice(self) -> None:
        quiz_id = self._create_game(
            "dungeon_challenge", question_count=4, xp_reward=100, gp_reward=20
        )
        for index in range(4):
            self._add_question(quiz_id, f"Dungeon question {index}")
        quiz_service.publish_quiz(self.teacher_id, quiz_id)
        attempt_id = quiz_service.start_attempt(self.student_id, quiz_id)

        final_response: dict[str, object] = {}
        for _ in range(3):
            view = quiz_service.get_attempt_view(self.student_id, attempt_id)
            question = view["question"]
            options = question["options"]["choices"]
            with closing(database.get_connection()) as connection:
                row = connection.execute(
                    "SELECT answer_key_json FROM quiz_questions WHERE id = ?",
                    (question["id"],),
                ).fetchone()
            correct_answer = json.loads(row["answer_key_json"])
            wrong_answer = next(
                choice["id"] for choice in options
                if choice["id"] != correct_answer
            )
            final_response = quiz_service.submit_answer(
                self.student_id,
                attempt_id,
                int(question["id"]),
                wrong_answer,
            )

        self.assertTrue(final_response["finished"])
        result = quiz_service.get_attempt_result(self.student_id, attempt_id)
        self.assertTrue(result["dungeon_failed"])
        self.assertEqual(result["player_health"], 0)
        self.assertEqual(result["correct_count"], 0)
        self.assertEqual(result["xp_awarded"], 0)
        self.assertEqual(result["gp_awarded"], 0)
        with closing(database.get_connection()) as connection:
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM quiz_reward_transactions WHERE attempt_id = ?",
                    (attempt_id,),
                ).fetchone()[0],
                1,
            )

    def test_game_difficulty_is_enforced_at_publish_and_permission_checks(self) -> None:
        quiz_id = self._create_game(
            "dungeon_challenge", question_count=2, game_difficulty="easy"
        )
        self._add_question(
            quiz_id, "Easy question", difficulty="easy"
        )
        self._add_question(
            quiz_id, "Medium question", difficulty="medium"
        )
        with self.assertRaisesRegex(ValueError, "at least 2 questions"):
            quiz_service.publish_quiz(self.teacher_id, quiz_id)
        with self.assertRaises(PermissionError):
            quiz_service.list_teacher_results(self.other_teacher_id, quiz_id)

    def test_existing_quiz_migration_defaults_to_quiz_battle_and_is_repeatable(self) -> None:
        quiz_id = self._create_game("quiz_battle", question_count=1)
        self._add_question(quiz_id, "Existing mode question")
        database.initialize_database()
        with closing(database.get_connection()) as connection:
            row = connection.execute(
                "SELECT game_type, game_difficulty FROM quizzes WHERE id = ?",
                (quiz_id,),
            ).fetchone()
        self.assertEqual(row["game_type"], "quiz_battle")
        self.assertEqual(row["game_difficulty"], "medium")
        self.assertEqual(
            len(quiz_service.list_teacher_questions(self.teacher_id, quiz_id)), 1
        )


if __name__ == "__main__":
    unittest.main()
