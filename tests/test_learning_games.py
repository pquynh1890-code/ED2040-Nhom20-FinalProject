from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import math
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import database
import achievement_service
import quest_service
import quiz_service
from pages.modules import games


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
        self.organizer_id = self._create_user(
            "activity_organizer",
            "games-organizer@example.com",
            "Game Organizer",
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

    def test_memory_match_publishes_matching_only_questions_at_the_selected_difficulty(self) -> None:
        quiz_id = self._create_game(
            "memory_match", question_count=2, game_difficulty="hard"
        )
        for index in range(2):
            self._add_question(
                quiz_id,
                f"Matching set {index}",
                "matching",
                "Term A | Definition A\nTerm B | Definition B",
                "",
                difficulty="hard",
            )
        self._add_question(
            quiz_id,
            "Wrong difficulty",
            difficulty="easy",
        )

        preview = quiz_service.get_quiz_publish_preview(self.teacher_id, quiz_id)
        self.assertEqual(preview["saved_question_count"], 3)
        self.assertEqual(preview["eligible_question_count"], 2)
        self.assertEqual(preview["question_type_counts"], {"matching": 2})
        self.assertEqual(preview["memory_pair_count"], 4)
        self.assertTrue(preview["questions_ready"])

        quiz_service.publish_quiz(self.teacher_id, quiz_id)
        attempt_id = quiz_service.start_attempt(self.student_id, quiz_id)
        view = quiz_service.get_memory_game_view(self.student_id, attempt_id)
        self.assertEqual(view["total_pairs"], 4)
        with closing(database.get_connection()) as connection:
            question_ids = [
                row["question_id"]
                for row in connection.execute(
                    "SELECT question_id FROM quiz_attempt_questions WHERE attempt_id = ?",
                    (attempt_id,),
                )
            ]
            self.assertEqual(len(question_ids), 2)
            self.assertTrue(
                all(
                    connection.execute(
                        "SELECT quiz_id, difficulty FROM quiz_questions WHERE id = ?",
                        (question_id,),
                    ).fetchone()["quiz_id"]
                    == quiz_id
                    for question_id in question_ids
                )
            )
            self.assertTrue(
                all(
                    connection.execute(
                        "SELECT difficulty FROM quiz_questions WHERE id = ?",
                        (question_id,),
                    ).fetchone()["difficulty"]
                    == "hard"
                    for question_id in question_ids
                )
            )

    def test_publish_does_not_borrow_questions_from_another_quiz(self) -> None:
        empty_quiz = self._create_game("memory_match", question_count=1)
        another_quiz = self._create_game("memory_match", question_count=1)
        self._add_question(another_quiz, "Belongs to a different quiz")

        with self.assertRaisesRegex(ValueError, "eligible questions"):
            quiz_service.publish_quiz(self.teacher_id, empty_quiz)
        self.assertEqual(
            quiz_service.get_quiz_publish_preview(
                self.teacher_id, empty_quiz
            )["eligible_question_count"],
            0,
        )

    def test_quiz_battle_can_filter_to_a_selected_question_difficulty(self) -> None:
        quiz_id = quiz_service.create_quiz(
            teacher_id=self.teacher_id,
            title="Hard Quiz Battle",
            description="",
            class_ids=[self.class_id],
            mode="arena",
            delivery_mode="assignment",
            starts_at=(datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(),
            closes_at=(datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
            duration_seconds=600,
            question_count=1,
            seconds_per_question=0,
            feedback_mode="immediate",
            xp_reward=0,
            gp_reward=0,
            question_difficulty="hard",
        )
        self._add_question(quiz_id, "Easy item", difficulty="easy")
        hard_question_id = self._add_question(
            quiz_id, "Hard item", difficulty="hard"
        )

        preview = quiz_service.get_quiz_publish_preview(self.teacher_id, quiz_id)
        self.assertEqual(preview["eligible_question_count"], 1)
        self.assertEqual(preview["question_difficulty"], "hard")
        quiz_service.publish_quiz(self.teacher_id, quiz_id)
        attempt_id = quiz_service.start_attempt(self.student_id, quiz_id)
        question = quiz_service.get_attempt_view(
            self.student_id, attempt_id
        )["question"]
        self.assertEqual(question["id"], hard_question_id)

    def test_published_game_pause_freezes_active_attempt_until_resumed(self) -> None:
        quiz_id = self._create_game("quiz_battle", question_count=1)
        question_id = self._add_question(quiz_id, "Pause test")
        quiz_service.publish_quiz(self.teacher_id, quiz_id)
        attempt_id = quiz_service.start_attempt(self.student_id, quiz_id)
        with closing(database.get_connection()) as connection:
            original_deadline = connection.execute(
                "SELECT deadline_at FROM quiz_attempts WHERE id = ?",
                (attempt_id,),
            ).fetchone()["deadline_at"]

        quiz_service.set_quiz_paused(self.teacher_id, quiz_id, True)
        paused_view = quiz_service.get_attempt_view(self.student_id, attempt_id)
        self.assertTrue(paused_view["is_paused"])
        self.assertNotIn("question", paused_view)
        with closing(database.get_connection()) as connection:
            paused_clock = connection.execute(
                """
                SELECT a.deadline_at, a.question_deadline_at, q.paused_at
                FROM quiz_attempts a JOIN quizzes q ON q.id = a.quiz_id
                WHERE a.id = ?
                """,
                (attempt_id,),
            ).fetchone()
        paused_at = datetime.fromisoformat(paused_clock["paused_at"])
        self.assertEqual(
            paused_view["seconds_remaining"],
            max(
                0,
                math.ceil(
                    (
                        datetime.fromisoformat(paused_clock["deadline_at"])
                        - paused_at
                    ).total_seconds()
                ),
            ),
        )
        self.assertEqual(
            paused_view["question_seconds_remaining"],
            max(
                0,
                math.ceil(
                    (
                        datetime.fromisoformat(
                            paused_clock["question_deadline_at"]
                        )
                        - paused_at
                    ).total_seconds()
                ),
            ),
        )
        with self.assertRaisesRegex(ValueError, "paused"):
            quiz_service.submit_answer(
                self.student_id, attempt_id, question_id, "A"
            )
        with self.assertRaisesRegex(ValueError, "not accepting"):
            quiz_service.start_attempt(self.student_id, quiz_id)

        quiz_service.set_quiz_paused(self.teacher_id, quiz_id, False)
        resumed_view = quiz_service.get_attempt_view(self.student_id, attempt_id)
        self.assertFalse(resumed_view["is_paused"])
        self.assertIn("question", resumed_view)
        with closing(database.get_connection()) as connection:
            resumed_deadline = connection.execute(
                "SELECT deadline_at FROM quiz_attempts WHERE id = ?",
                (attempt_id,),
            ).fetchone()["deadline_at"]
        self.assertGreaterEqual(
            datetime.fromisoformat(resumed_deadline),
            datetime.fromisoformat(original_deadline),
        )

    def test_memory_match_pause_preserves_board_and_blocks_flips(self) -> None:
        quiz_id = self._create_game("memory_match", question_count=1)
        self._add_question(
            quiz_id,
            "Matching pair",
            "matching",
            "Term | Definition\nOther term | Other definition",
            "",
        )
        quiz_service.publish_quiz(self.teacher_id, quiz_id)
        attempt_id = quiz_service.start_attempt(self.student_id, quiz_id)
        with closing(database.get_connection()) as connection:
            board = json.loads(
                connection.execute(
                    "SELECT board_json FROM memory_match_states WHERE attempt_id = ?",
                    (attempt_id,),
                ).fetchone()["board_json"]
            )
        card_id = board["cards"][0]["id"]
        quiz_service.flip_memory_card(self.student_id, attempt_id, card_id)
        before_pause = quiz_service.get_memory_game_view(
            self.student_id, attempt_id
        )

        quiz_service.set_quiz_paused(self.teacher_id, quiz_id, True)
        paused_view = quiz_service.get_memory_game_view(
            self.student_id, attempt_id
        )
        self.assertTrue(paused_view["is_paused"])
        self.assertEqual(paused_view["moves"], before_pause["moves"])
        self.assertEqual(paused_view["matched_pairs"], before_pause["matched_pairs"])
        self.assertEqual(paused_view["cards"], before_pause["cards"])
        with self.assertRaisesRegex(ValueError, "paused"):
            quiz_service.flip_memory_card(self.student_id, attempt_id, card_id)

        quiz_service.set_quiz_paused(self.teacher_id, quiz_id, False)
        resumed_view = quiz_service.get_memory_game_view(
            self.student_id, attempt_id
        )
        self.assertFalse(resumed_view["is_paused"])
        self.assertEqual(resumed_view["moves"], before_pause["moves"])
        self.assertEqual(resumed_view["cards"], before_pause["cards"])

    def test_dungeon_pause_hides_question_and_preserves_health_until_resume(self) -> None:
        quiz_id = self._create_game("dungeon_challenge", question_count=2)
        question_id = self._add_question(quiz_id, "Dungeon pause")
        self._add_question(quiz_id, "Second dungeon question")
        quiz_service.publish_quiz(self.teacher_id, quiz_id)
        attempt_id = quiz_service.start_attempt(self.student_id, quiz_id)
        before_pause = quiz_service.get_attempt_view(self.student_id, attempt_id)

        quiz_service.set_quiz_paused(self.teacher_id, quiz_id, True)
        paused_view = quiz_service.get_attempt_view(self.student_id, attempt_id)
        self.assertTrue(paused_view["is_paused"])
        self.assertNotIn("question", paused_view)
        self.assertEqual(paused_view["player_health"], before_pause["player_health"])
        self.assertEqual(paused_view["monster_health"], before_pause["monster_health"])
        with self.assertRaisesRegex(ValueError, "paused"):
            quiz_service.submit_answer(
                self.student_id, attempt_id, question_id, "A"
            )

        quiz_service.set_quiz_paused(self.teacher_id, quiz_id, False)
        resumed_view = quiz_service.get_attempt_view(self.student_id, attempt_id)
        self.assertFalse(resumed_view["is_paused"])
        self.assertIn("question", resumed_view)
        self.assertEqual(resumed_view["player_health"], before_pause["player_health"])
        self.assertEqual(resumed_view["monster_health"], before_pause["monster_health"])

    def test_paused_dungeon_fragment_does_not_require_question_fields(self) -> None:
        paused_view = {
            "title": "Paused Dungeon",
            "status": "active",
            "is_paused": True,
        }
        with (
            patch.object(
                games.quiz_service,
                "get_attempt_view",
                return_value=paused_view,
            ),
            patch.object(games.st, "subheader"),
            patch.object(games.st, "warning"),
        ):
            games._render_active_game(
                self.student_id, 999, "dungeon_challenge"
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
        with self.assertRaisesRegex(ValueError, "at least 2 eligible questions"):
            quiz_service.publish_quiz(self.teacher_id, quiz_id)
        with self.assertRaises(PermissionError):
            quiz_service.list_teacher_results(self.other_teacher_id, quiz_id)

    def test_activity_organizer_can_create_event_game_with_server_side_scope(self) -> None:
        event_id = quest_service.create_event(
            self.admin_id,
            "Sự kiện khoa học",
            "Thử thách theo sự kiện",
            self.organizer_id,
            can_manage_quests=True,
            can_review=True,
            can_grant_rewards=True,
        )
        event = quest_service.list_events(self.organizer_id)[0]
        quest_service.join_event(self.student_id, event["join_code"])
        now = datetime.now(timezone.utc)
        quiz_id = quiz_service.create_quiz(
            teacher_id=self.organizer_id,
            title="Event quiz",
            description="Event game",
            class_ids=[],
            mode="arena",
            delivery_mode="assignment",
            starts_at=(now - timedelta(minutes=1)).isoformat(),
            closes_at=(now + timedelta(days=1)).isoformat(),
            duration_seconds=600,
            question_count=1,
            seconds_per_question=0,
            feedback_mode="immediate",
            xp_reward=50,
            gp_reward=10,
            game_type="quiz_battle",
            event_id=event_id,
        )
        self.assertEqual(
            len(quiz_service.list_teacher_quizzes(self.organizer_id)), 1
        )
        quiz_service.add_question(
            self.organizer_id,
            quiz_id,
            "Event question",
            "single",
            "A | Correct\nB | Wrong",
            "A",
            "",
            10,
        )
        quiz_service.publish_quiz(self.organizer_id, quiz_id)
        student_quiz = next(
            row
            for row in quiz_service.list_student_quizzes(self.student_id)
            if row["id"] == quiz_id
        )
        self.assertEqual(student_quiz["status"], "published")
        attempt_id = quiz_service.start_attempt(self.student_id, quiz_id)
        question = quiz_service.get_attempt_view(
            self.student_id, attempt_id
        )["question"]
        quiz_service.submit_answer(
            self.student_id,
            attempt_id,
            question["id"],
            question["options"]["choices"][0]["id"],
        )
        awarded_xp = quiz_service.get_attempt_result(
            self.student_id, attempt_id
        )["xp_awarded"]
        self.assertGreater(awarded_xp, 0)
        self.assertLessEqual(awarded_xp, 50)
        with self.assertRaises(PermissionError):
            quiz_service.list_teacher_results(self.teacher_id, quiz_id)

    def test_activity_organizer_cannot_create_games_without_event_permissions(self) -> None:
        event_id = quest_service.create_event(
            self.admin_id,
            "Event without rewards",
            "",
            self.organizer_id,
            can_manage_quests=True,
            can_review=True,
            can_grant_rewards=False,
        )
        now = datetime.now(timezone.utc)
        with self.assertRaisesRegex(PermissionError, "does not grant game reward"):
            quiz_service.create_quiz(
                teacher_id=self.organizer_id,
                title="Unpermitted reward",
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
                xp_reward=1,
                gp_reward=0,
                event_id=event_id,
            )

    def test_existing_quiz_migration_defaults_to_quiz_battle_and_is_repeatable(self) -> None:
        quiz_id = self._create_game("quiz_battle", question_count=1)
        self._add_question(quiz_id, "Existing mode question")
        database.initialize_database()
        with closing(database.get_connection()) as connection:
            row = connection.execute(
                """
                SELECT game_type, game_difficulty, question_difficulty,
                       is_paused, paused_at
                FROM quizzes WHERE id = ?
                """,
                (quiz_id,),
            ).fetchone()
        self.assertEqual(row["game_type"], "quiz_battle")
        self.assertEqual(row["game_difficulty"], "medium")
        self.assertEqual(row["question_difficulty"], "all")
        self.assertEqual(row["is_paused"], 0)
        self.assertIsNone(row["paused_at"])
        self.assertEqual(
            len(quiz_service.list_teacher_questions(self.teacher_id, quiz_id)), 1
        )


if __name__ == "__main__":
    unittest.main()
