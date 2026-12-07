from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
import secrets
import sqlite3
from typing import Any

import database


_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_MODES = {"arena", "team", "boss"}
_GAME_TYPES = {"quiz_battle", "memory_match", "dungeon_challenge"}
_GAME_DIFFICULTIES = {"easy", "medium", "hard"}
_DELIVERY_MODES = {"live", "assignment"}
_FEEDBACK_MODES = {"immediate", "after_quiz", "none"}
_QUESTION_TYPES = {"single", "multiple", "true_false", "matching"}
_FINAL_ATTEMPT_STATUSES = {"submitted", "expired"}


def initialize_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS quizzes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            teacher_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            title TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            mode TEXT NOT NULL CHECK (mode IN ('arena', 'team', 'boss')),
            delivery_mode TEXT NOT NULL CHECK (delivery_mode IN ('live', 'assignment')),
            team_assignment TEXT NOT NULL DEFAULT 'none'
                CHECK (team_assignment IN ('none', 'random', 'manual')),
            team_count INTEGER NOT NULL DEFAULT 2 CHECK (team_count BETWEEN 2 AND 8),
            feedback_mode TEXT NOT NULL DEFAULT 'immediate'
                CHECK (feedback_mode IN ('immediate', 'after_quiz', 'none')),
            starts_at TEXT NOT NULL,
            closes_at TEXT NOT NULL,
            duration_seconds INTEGER NOT NULL CHECK (duration_seconds BETWEEN 30 AND 14400),
            seconds_per_question INTEGER NOT NULL DEFAULT 0
                CHECK (seconds_per_question BETWEEN 0 AND 600),
            question_count INTEGER NOT NULL CHECK (question_count BETWEEN 1 AND 100),
            max_attempts INTEGER NOT NULL DEFAULT 1 CHECK (max_attempts BETWEEN 1 AND 10),
            xp_reward INTEGER NOT NULL DEFAULT 0 CHECK (xp_reward BETWEEN 0 AND 10000),
            gp_reward INTEGER NOT NULL DEFAULT 0 CHECK (gp_reward BETWEEN 0 AND 10000),
            boss_health INTEGER NOT NULL DEFAULT 0 CHECK (boss_health >= 0),
            boss_current_health INTEGER NOT NULL DEFAULT 0 CHECK (boss_current_health >= 0),
            boss_defeated_by INTEGER REFERENCES users(id) ON DELETE RESTRICT,
            join_code TEXT NOT NULL UNIQUE,
            status TEXT NOT NULL DEFAULT 'draft'
                CHECK (status IN ('draft', 'published', 'closed', 'moderated')),
            is_paused INTEGER NOT NULL DEFAULT 0 CHECK (is_paused IN (0, 1)),
            paused_at TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS memory_match_states (
            attempt_id INTEGER PRIMARY KEY
                REFERENCES quiz_attempts(id) ON DELETE RESTRICT,
            board_json TEXT NOT NULL,
            matched_card_ids_json TEXT NOT NULL DEFAULT '[]',
            flipped_card_ids_json TEXT NOT NULL DEFAULT '[]',
            moves INTEGER NOT NULL DEFAULT 0 CHECK (moves >= 0),
            last_outcome TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_quizzes_teacher_status
            ON quizzes(teacher_id, status, created_at DESC);
        CREATE TABLE IF NOT EXISTS quiz_classes (
            quiz_id INTEGER NOT NULL REFERENCES quizzes(id) ON DELETE RESTRICT,
            class_id INTEGER NOT NULL REFERENCES classes(id) ON DELETE RESTRICT,
            PRIMARY KEY (quiz_id, class_id)
        );
        CREATE INDEX IF NOT EXISTS idx_quiz_classes_class
            ON quiz_classes(class_id, quiz_id);
        CREATE TABLE IF NOT EXISTS quiz_events (
            quiz_id INTEGER NOT NULL REFERENCES quizzes(id) ON DELETE RESTRICT,
            event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE RESTRICT,
            PRIMARY KEY (quiz_id, event_id)
        );
        CREATE INDEX IF NOT EXISTS idx_quiz_events_event
            ON quiz_events(event_id, quiz_id);
        CREATE TABLE IF NOT EXISTS quiz_questions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            quiz_id INTEGER NOT NULL REFERENCES quizzes(id) ON DELETE RESTRICT,
            position INTEGER NOT NULL,
            prompt TEXT NOT NULL,
            question_type TEXT NOT NULL
                CHECK (question_type IN ('single', 'multiple', 'true_false', 'matching')),
            options_json TEXT NOT NULL,
            answer_key_json TEXT NOT NULL,
            explanation TEXT NOT NULL DEFAULT '',
            points INTEGER NOT NULL CHECK (points BETWEEN 1 AND 1000),
            difficulty TEXT NOT NULL DEFAULT 'medium'
                CHECK (difficulty IN ('easy', 'medium', 'hard')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (quiz_id, position)
        );
        CREATE INDEX IF NOT EXISTS idx_quiz_questions_quiz
            ON quiz_questions(quiz_id, position);
        CREATE TABLE IF NOT EXISTS quiz_question_import_batches (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            quiz_id INTEGER NOT NULL REFERENCES quizzes(id) ON DELETE RESTRICT,
            batch_token TEXT NOT NULL,
            payload_hash TEXT NOT NULL,
            first_position INTEGER NOT NULL,
            question_count INTEGER NOT NULL CHECK (question_count > 0),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (quiz_id, batch_token)
        );
        CREATE TABLE IF NOT EXISTS quiz_teams (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            quiz_id INTEGER NOT NULL REFERENCES quizzes(id) ON DELETE RESTRICT,
            name TEXT NOT NULL,
            score INTEGER NOT NULL DEFAULT 0 CHECK (score >= 0),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (quiz_id, name)
        );
        CREATE TABLE IF NOT EXISTS quiz_team_members (
            quiz_id INTEGER NOT NULL,
            team_id INTEGER NOT NULL REFERENCES quiz_teams(id) ON DELETE RESTRICT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            PRIMARY KEY (team_id, user_id),
            UNIQUE (quiz_id, user_id),
            FOREIGN KEY (quiz_id) REFERENCES quizzes(id) ON DELETE RESTRICT
        );
        CREATE INDEX IF NOT EXISTS idx_quiz_team_members_user
            ON quiz_team_members(user_id, quiz_id);
        CREATE TABLE IF NOT EXISTS quiz_attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            quiz_id INTEGER NOT NULL REFERENCES quizzes(id) ON DELETE RESTRICT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            team_id INTEGER REFERENCES quiz_teams(id) ON DELETE RESTRICT,
            status TEXT NOT NULL DEFAULT 'active'
                CHECK (status IN ('active', 'submitted', 'expired')),
            started_at TEXT NOT NULL,
            deadline_at TEXT NOT NULL,
            question_started_at TEXT NOT NULL,
            question_deadline_at TEXT NOT NULL,
            score INTEGER NOT NULL DEFAULT 0 CHECK (score >= 0),
            max_score INTEGER NOT NULL CHECK (max_score >= 0),
            correct_count INTEGER NOT NULL DEFAULT 0 CHECK (correct_count >= 0),
            finished_at TEXT,
            elapsed_ms INTEGER,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE UNIQUE INDEX IF NOT EXISTS idx_quiz_one_active_attempt
            ON quiz_attempts(quiz_id, user_id) WHERE status = 'active';
        CREATE INDEX IF NOT EXISTS idx_quiz_attempts_result
            ON quiz_attempts(quiz_id, status, score DESC, elapsed_ms);
        CREATE TABLE IF NOT EXISTS quiz_attempt_questions (
            attempt_id INTEGER NOT NULL REFERENCES quiz_attempts(id) ON DELETE RESTRICT,
            question_id INTEGER NOT NULL REFERENCES quiz_questions(id) ON DELETE RESTRICT,
            position INTEGER NOT NULL,
            points INTEGER NOT NULL CHECK (points BETWEEN 1 AND 1000),
            PRIMARY KEY (attempt_id, question_id),
            UNIQUE (attempt_id, position)
        );
        CREATE TABLE IF NOT EXISTS quiz_answers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            attempt_id INTEGER NOT NULL REFERENCES quiz_attempts(id) ON DELETE RESTRICT,
            question_id INTEGER NOT NULL REFERENCES quiz_questions(id) ON DELETE RESTRICT,
            answer_json TEXT NOT NULL,
            is_correct INTEGER NOT NULL CHECK (is_correct IN (0, 1)),
            points_awarded INTEGER NOT NULL CHECK (points_awarded >= 0),
            response_ms INTEGER NOT NULL CHECK (response_ms >= 0),
            answered_at TEXT NOT NULL,
            UNIQUE (attempt_id, question_id)
        );
        CREATE INDEX IF NOT EXISTS idx_quiz_answers_attempt
            ON quiz_answers(attempt_id, answered_at);
        CREATE TABLE IF NOT EXISTS quiz_reward_transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            attempt_id INTEGER NOT NULL UNIQUE
                REFERENCES quiz_attempts(id) ON DELETE RESTRICT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            xp_amount INTEGER NOT NULL CHECK (xp_amount >= 0),
            gp_amount INTEGER NOT NULL CHECK (gp_amount >= 0),
            granted_by INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_quiz_rewards_user
            ON quiz_reward_transactions(user_id, created_at DESC);
        CREATE TABLE IF NOT EXISTS quiz_badges (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            attempt_id INTEGER NOT NULL REFERENCES quiz_attempts(id) ON DELETE RESTRICT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            badge_key TEXT NOT NULL,
            earned_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (attempt_id, user_id, badge_key)
        );
        CREATE TABLE IF NOT EXISTS quiz_content_reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            quiz_id INTEGER NOT NULL REFERENCES quizzes(id) ON DELETE RESTRICT,
            question_id INTEGER REFERENCES quiz_questions(id) ON DELETE RESTRICT,
            reporter_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            reason TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'open'
                CHECK (status IN ('open', 'reviewed', 'dismissed', 'moderated')),
            review_note TEXT NOT NULL DEFAULT '',
            reviewed_by INTEGER REFERENCES users(id) ON DELETE RESTRICT,
            reviewed_at TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (quiz_id, question_id, reporter_id)
        );
        CREATE INDEX IF NOT EXISTS idx_quiz_reports_status
            ON quiz_content_reports(status, created_at DESC);
        """
    )
    question_columns = {
        row["name"]
        for row in connection.execute("PRAGMA table_info(quiz_questions)")
    }
    if "difficulty" not in question_columns:
        connection.execute(
            """
            ALTER TABLE quiz_questions ADD COLUMN difficulty TEXT NOT NULL
            DEFAULT 'medium' CHECK (difficulty IN ('easy', 'medium', 'hard'))
            """
        )
    quiz_columns = {
        row["name"] for row in connection.execute("PRAGMA table_info(quizzes)")
    }
    if "game_type" not in quiz_columns:
        connection.execute(
            """
            ALTER TABLE quizzes ADD COLUMN game_type TEXT NOT NULL
            DEFAULT 'quiz_battle'
            CHECK (game_type IN ('quiz_battle', 'memory_match', 'dungeon_challenge'))
            """
        )
    if "game_difficulty" not in quiz_columns:
        connection.execute(
            """
            ALTER TABLE quizzes ADD COLUMN game_difficulty TEXT NOT NULL
            DEFAULT 'medium' CHECK (game_difficulty IN ('easy', 'medium', 'hard'))
            """
        )
    if "question_difficulty" not in quiz_columns:
        connection.execute(
            """
            ALTER TABLE quizzes ADD COLUMN question_difficulty TEXT NOT NULL
            DEFAULT 'all' CHECK (
                question_difficulty IN ('all', 'easy', 'medium', 'hard')
            )
            """
        )
    if "is_paused" not in quiz_columns:
        connection.execute(
            """
            ALTER TABLE quizzes ADD COLUMN is_paused INTEGER NOT NULL DEFAULT 0
                CHECK (is_paused IN (0, 1))
            """
        )
    if "paused_at" not in quiz_columns:
        connection.execute("ALTER TABLE quizzes ADD COLUMN paused_at TEXT")
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_quizzes_game_type_status "
        "ON quizzes(game_type, status, created_at DESC)"
    )


def _require_account(
    connection: sqlite3.Connection,
    user_id: int,
    roles: tuple[str, ...],
) -> sqlite3.Row:
    return database._require_account(connection, user_id, roles)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _parse_utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _normalise_datetime(value: str, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} is required.")
    try:
        parsed = _parse_utc(value.strip())
    except ValueError as error:
        raise ValueError(f"{label} is invalid.") from error
    return parsed.isoformat(timespec="seconds").replace("+00:00", "Z")


def _text(value: str, label: str, max_length: int, required: bool = False) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be text.")
    result = value.strip()
    if required and not result:
        raise ValueError(f"{label} is required.")
    if len(result) > max_length:
        raise ValueError(f"{label} must be {max_length} characters or fewer.")
    return result


def _new_code() -> str:
    return "".join(secrets.choice(_CODE_ALPHABET) for _ in range(8))


def _unique_code(connection: sqlite3.Connection) -> str:
    for _ in range(16):
        value = _new_code()
        if connection.execute(
            "SELECT 1 FROM quizzes WHERE join_code = ?", (value,)
        ).fetchone() is None:
            return value
    raise RuntimeError("Unable to generate a unique quiz room code.")


def _quiz_for_teacher(
    connection: sqlite3.Connection, teacher_id: int, quiz_id: int
) -> sqlite3.Row:
    actor = _require_account(
        connection, teacher_id, ("teacher", "activity_organizer")
    )
    quiz = connection.execute(
        "SELECT * FROM quizzes WHERE id = ? AND teacher_id = ?",
        (quiz_id, teacher_id),
    ).fetchone()
    if quiz is None:
        raise PermissionError("You can only manage games that you created.")
    if actor["role"] == "activity_organizer":
        event = connection.execute(
            """
            SELECT e.can_manage_quests
            FROM quiz_events qe JOIN events e ON e.id = qe.event_id
            WHERE qe.quiz_id = ? AND e.organizer_id = ?
            """,
            (quiz_id, teacher_id),
        ).fetchone()
        if event is None or not event["can_manage_quests"]:
            raise PermissionError(
                "You are not authorized to manage games for this event."
            )
    return quiz


def _quiz_roster(connection: sqlite3.Connection, quiz_id: int) -> list[sqlite3.Row]:
    return connection.execute(
        """
        SELECT DISTINCT u.id, u.full_name, u.email
        FROM users u
        WHERE u.id IN (
            SELECT cm.user_id
            FROM quiz_classes qc
            JOIN class_members cm ON cm.class_id = qc.class_id
            WHERE qc.quiz_id = ?
            UNION
            SELECT em.user_id
            FROM quiz_events qe
            JOIN event_members em ON em.event_id = qe.event_id
            WHERE qe.quiz_id = ?
        )
          AND u.role = 'student'
          AND u.is_active = 1 AND u.approval_status = 'approved'
        ORDER BY u.full_name COLLATE NOCASE, u.id
        """,
        (quiz_id, quiz_id),
    ).fetchall()


def _eligible_question_rows(
    connection: sqlite3.Connection, quiz: sqlite3.Row
) -> list[sqlite3.Row]:
    if (
        quiz["game_type"] == "quiz_battle"
        and quiz["question_difficulty"] == "all"
    ):
        return connection.execute(
            """
            SELECT id, position, question_type, options_json, difficulty, points
            FROM quiz_questions
            WHERE quiz_id = ?
            ORDER BY position
            """,
            (quiz["id"],),
        ).fetchall()
    difficulty = (
        quiz["question_difficulty"]
        if quiz["game_type"] == "quiz_battle"
        else quiz["game_difficulty"]
    )
    return connection.execute(
        """
        SELECT id, position, question_type, options_json, difficulty, points
        FROM quiz_questions
        WHERE quiz_id = ? AND difficulty = ?
        ORDER BY position
        """,
        (quiz["id"], difficulty),
    ).fetchall()


def create_quiz(
    teacher_id: int,
    title: str,
    description: str,
    class_ids: list[int] | tuple[int, ...],
    mode: str,
    delivery_mode: str,
    starts_at: str,
    closes_at: str,
    duration_seconds: int,
    question_count: int,
    seconds_per_question: int,
    feedback_mode: str,
    xp_reward: int,
    gp_reward: int,
    max_attempts: int = 1,
    team_assignment: str = "none",
    team_count: int = 2,
    boss_health: int = 0,
    game_type: str = "quiz_battle",
    game_difficulty: str = "medium",
    event_id: int | None = None,
    question_difficulty: str = "all",
) -> int:
    title = _text(title, "Quiz title", 120, required=True)
    description = _text(description, "Description", 3000)
    if mode not in _MODES:
        raise ValueError("Select a valid Quiz Battle mode.")
    if not isinstance(game_type, str) or game_type not in _GAME_TYPES:
        raise ValueError("Select a valid learning game.")
    if not isinstance(game_difficulty, str) or game_difficulty not in _GAME_DIFFICULTIES:
        raise ValueError("Select a valid game difficulty.")
    if question_difficulty not in {"all", *_GAME_DIFFICULTIES}:
        raise ValueError("Select a valid question difficulty.")
    if game_type != "quiz_battle" and mode != "arena":
        raise ValueError("Memory Match and Dungeon Challenge use individual play.")
    if delivery_mode not in _DELIVERY_MODES:
        raise ValueError("Select a valid delivery mode.")
    if feedback_mode not in _FEEDBACK_MODES:
        raise ValueError("Select a valid feedback mode.")
    if mode == "team":
        if team_assignment not in {"random", "manual"}:
            raise ValueError("Choose random or teacher-assigned teams.")
    else:
        team_assignment = "none"
    limits = (
        ("duration", duration_seconds, 30, 14400),
        ("question count", question_count, 1, 100),
        ("per-question time", seconds_per_question, 0, 600),
        ("XP reward", xp_reward, 0, 10000),
        ("GP reward", gp_reward, 0, 10000),
        ("attempt limit", max_attempts, 1, 10),
        ("team count", team_count, 2, 8),
        ("Boss health", boss_health, 0, 100000),
    )
    for label, value, minimum, maximum in limits:
        if not isinstance(value, int) or isinstance(value, bool):
            raise ValueError(f"{label.capitalize()} must be an integer.")
        if not minimum <= value <= maximum:
            raise ValueError(f"{label.capitalize()} must be between {minimum} and {maximum}.")
    if mode == "boss" and boss_health < 1:
        raise ValueError("Boss Challenge health must be at least 1.")
    if mode != "boss":
        boss_health = 0
    if game_type != "quiz_battle" and seconds_per_question != 0:
        raise ValueError("Learning games use one overall timer, not a per-question timer.")
    starts = _normalise_datetime(starts_at, "Opening time")
    closes = _normalise_datetime(closes_at, "Closing time")
    if _parse_utc(closes) <= _parse_utc(starts):
        raise ValueError("Closing time must be after opening time.")
    if event_id is not None and (
        not isinstance(event_id, int) or isinstance(event_id, bool)
    ):
        raise ValueError("Choose a valid event.")
    if not class_ids and event_id is None:
        raise ValueError("Choose at least one class or event.")
    if class_ids and event_id is not None:
        raise ValueError("A game must target either classes or one event.")
    unique_class_ids = list(dict.fromkeys(class_ids))
    if any(
        not isinstance(class_id, int) or isinstance(class_id, bool)
        for class_id in unique_class_ids
    ):
        raise ValueError("Choose valid classes.")

    with database._write_connection() as connection:
        actor = _require_account(
            connection, teacher_id, ("teacher", "activity_organizer")
        )
        if actor["role"] == "teacher":
            if event_id is not None or not unique_class_ids:
                raise ValueError("Choose at least one class owned by you.")
            placeholders = ", ".join("?" for _ in unique_class_ids)
            owned_classes = connection.execute(
                f"""
                SELECT id, status FROM classes
                WHERE teacher_id = ? AND id IN ({placeholders})
                """,
                (teacher_id, *unique_class_ids),
            ).fetchall()
            if len(owned_classes) != len(unique_class_ids):
                raise PermissionError("Teachers can only assign quizzes to their own classes.")
            if any(row["status"] != "open" for row in owned_classes):
                raise ValueError("Quizzes can only target open classes.")
        else:
            if event_id is None or unique_class_ids:
                raise ValueError("Choose one event assigned to your organizer account.")
            event = connection.execute(
                """
                SELECT can_manage_quests, can_grant_rewards, status
                FROM events WHERE id = ? AND organizer_id = ?
                """,
                (event_id, teacher_id),
            ).fetchone()
            if event is None or not event["can_manage_quests"]:
                raise PermissionError(
                    "You are not authorized to create games for this event."
                )
            if event["status"] != "open":
                raise ValueError("This event is closed.")
            if (xp_reward or gp_reward) and not event["can_grant_rewards"]:
                raise PermissionError(
                    "This event does not grant game reward permissions."
                )
        cursor = connection.execute(
            """
            INSERT INTO quizzes (
                teacher_id, title, description, mode, delivery_mode,
                team_assignment, team_count, feedback_mode, starts_at, closes_at,
                duration_seconds, seconds_per_question, question_count,
                max_attempts, xp_reward, gp_reward, boss_health,
                boss_current_health, join_code, game_type, game_difficulty,
                question_difficulty
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                teacher_id,
                title,
                description,
                mode,
                delivery_mode,
                team_assignment,
                team_count,
                feedback_mode,
                starts,
                closes,
                duration_seconds,
                seconds_per_question,
                question_count,
                max_attempts,
                xp_reward,
                gp_reward,
                boss_health,
                boss_health,
                _unique_code(connection),
                game_type,
                game_difficulty,
                question_difficulty,
            ),
        )
        quiz_id = int(cursor.lastrowid)
        connection.executemany(
            "INSERT INTO quiz_classes (quiz_id, class_id) VALUES (?, ?)",
            [(quiz_id, class_id) for class_id in unique_class_ids],
        )
        if event_id is not None:
            connection.execute(
                "INSERT INTO quiz_events (quiz_id, event_id) VALUES (?, ?)",
                (quiz_id, event_id),
            )
        return quiz_id


def list_teacher_classes(teacher_id: int) -> list[sqlite3.Row]:
    return database.list_teacher_classes(teacher_id)


def list_teacher_quizzes(teacher_id: int) -> list[sqlite3.Row]:
    with database.closing(database.get_connection()) as connection:
        _require_account(
            connection, teacher_id, ("teacher", "activity_organizer")
        )
        return connection.execute(
            """
            SELECT q.*,
                   (SELECT GROUP_CONCAT(target_name, ', ')
                    FROM (
                        SELECT c.name AS target_name
                        FROM quiz_classes qc
                        JOIN classes c ON c.id = qc.class_id
                        WHERE qc.quiz_id = q.id
                        UNION ALL
                        SELECT e.title AS target_name
                        FROM quiz_events qe
                        JOIN events e ON e.id = qe.event_id
                        WHERE qe.quiz_id = q.id
                    )) AS class_names,
                   (SELECT COUNT(*) FROM quiz_questions qq
                    WHERE qq.quiz_id = q.id) AS saved_question_count,
                   (SELECT COUNT(*) FROM quiz_attempts a
                    WHERE a.quiz_id = q.id AND a.status != 'active') AS attempt_count
            FROM quizzes q WHERE q.teacher_id = ?
            ORDER BY q.created_at DESC, q.id DESC
            """,
            (teacher_id,),
        ).fetchall()


def list_quiz_students(teacher_id: int, quiz_id: int) -> list[sqlite3.Row]:
    with database.closing(database.get_connection()) as connection:
        _quiz_for_teacher(connection, teacher_id, quiz_id)
        return _quiz_roster(connection, quiz_id)


def assign_manual_teams(
    teacher_id: int, quiz_id: int, teams: list[dict[str, Any]]
) -> None:
    if not isinstance(teams, list) or len(teams) < 2:
        raise ValueError("Create at least two teams.")
    with database._write_connection() as connection:
        quiz = _quiz_for_teacher(connection, teacher_id, quiz_id)
        if quiz["status"] != "draft" or quiz["mode"] != "team":
            raise ValueError("Manual teams can only be set for a draft Team Battle.")
        if quiz["team_assignment"] != "manual":
            raise ValueError("This quiz uses automatic team assignment.")
        if len(teams) != quiz["team_count"]:
            raise ValueError("Create exactly the configured number of teams.")
        roster = {int(row["id"]) for row in _quiz_roster(connection, quiz_id)}
        seen_members: set[int] = set()
        normalized: list[tuple[str, list[int]]] = []
        seen_names: set[str] = set()
        for team in teams:
            name = _text(team.get("name"), "Team name", 80, required=True)
            normalized_name = name.casefold()
            if normalized_name in seen_names:
                raise ValueError("Team names must be unique.")
            seen_names.add(normalized_name)
            member_ids = team.get("member_ids")
            if not isinstance(member_ids, list) or not member_ids:
                raise ValueError("Each team must have at least one student.")
            if any(
                not isinstance(member_id, int) or isinstance(member_id, bool)
                for member_id in member_ids
            ):
                raise ValueError("Choose valid students for each team.")
            for member_id in member_ids:
                if member_id not in roster:
                    raise PermissionError("Only students in the assigned classes can join teams.")
                if member_id in seen_members:
                    raise ValueError("A student can only be assigned to one team.")
                seen_members.add(member_id)
            normalized.append((name, member_ids))
        if seen_members != roster:
            raise ValueError("Assign every active student in the quiz classes to a team.")
        connection.execute("DELETE FROM quiz_team_members WHERE quiz_id = ?", (quiz_id,))
        connection.execute("DELETE FROM quiz_teams WHERE quiz_id = ?", (quiz_id,))
        for name, member_ids in normalized:
            cursor = connection.execute(
                "INSERT INTO quiz_teams (quiz_id, name) VALUES (?, ?)",
                (quiz_id, name),
            )
            team_id = int(cursor.lastrowid)
            connection.executemany(
                """
                INSERT INTO quiz_team_members (quiz_id, team_id, user_id)
                VALUES (?, ?, ?)
                """,
                [(quiz_id, team_id, member_id) for member_id in member_ids],
            )


def add_question(
    teacher_id: int,
    quiz_id: int,
    prompt: str,
    question_type: str,
    choices_text: str,
    correct_text: str,
    explanation: str,
    points: int,
    difficulty: str = "medium",
) -> int:
    question = validate_question_data(
        prompt,
        question_type,
        choices_text,
        correct_text,
        explanation,
        points,
        difficulty,
    )
    with database._write_connection() as connection:
        quiz = _quiz_for_teacher(connection, teacher_id, quiz_id)
        if quiz["status"] != "draft":
            raise ValueError("Questions cannot be changed after the quiz is published.")
        position = int(
            connection.execute(
                "SELECT COALESCE(MAX(position), 0) + 1 FROM quiz_questions WHERE quiz_id = ?",
                (quiz_id,),
            ).fetchone()[0]
        )
        return _insert_question(connection, quiz_id, position, question)


def validate_question_data(
    prompt: str,
    question_type: str,
    choices_text: str,
    correct_text: str,
    explanation: str,
    points: int,
    difficulty: str = "medium",
) -> dict[str, Any]:
    prompt = _text(prompt, "Question", 2000, required=True)
    choices_text = _text(choices_text, "Choices", 5000)
    correct_text = _text(correct_text, "Correct answer", 1000)
    explanation = _text(explanation, "Explanation", 2000)
    if not isinstance(question_type, str) or question_type not in _QUESTION_TYPES:
        raise ValueError("Select a valid question type.")
    if not isinstance(points, int) or isinstance(points, bool) or not 1 <= points <= 1000:
        raise ValueError("Points must be between 1 and 1000.")
    difficulty_aliases = {
        "easy": "easy",
        "dễ": "easy",
        "medium": "medium",
        "trung bình": "medium",
        "hard": "hard",
        "khó": "hard",
    }
    if not isinstance(difficulty, str) or difficulty.casefold().strip() not in difficulty_aliases:
        raise ValueError("Difficulty must be easy, medium, or hard.")
    difficulty = difficulty_aliases[difficulty.casefold().strip()]

    options: dict[str, Any]
    answer_key: Any
    if question_type in {"single", "multiple"}:
        option_rows = []
        for line in choices_text.splitlines():
            if not line.strip():
                continue
            key, separator, label = line.partition("|")
            key = key.strip().upper()
            label = label.strip()
            if not separator or not key or not label:
                raise ValueError("Choices must use one `key | text` entry per line.")
            option_rows.append({"id": key, "text": label})
        option_ids = [row["id"] for row in option_rows]
        if not 2 <= len(option_rows) <= 8 or len(set(option_ids)) != len(option_ids):
            raise ValueError("Add 2–8 choices with unique keys.")
        correct_ids = [part.strip().upper() for part in correct_text.split(",") if part.strip()]
        if not correct_ids or any(key not in option_ids for key in correct_ids):
            raise ValueError("Correct answer keys must match the listed choices.")
        if question_type == "single" and len(correct_ids) != 1:
            raise ValueError("Single-answer questions must have exactly one correct choice.")
        if len(set(correct_ids)) != len(correct_ids):
            raise ValueError("Correct answer keys cannot repeat.")
        options = {"choices": option_rows}
        answer_key = correct_ids[0] if question_type == "single" else sorted(correct_ids)
    elif question_type == "true_false":
        value = correct_text.casefold()
        if value not in {"true", "false", "đúng", "sai"}:
            raise ValueError("For True/False, enter true or false as the answer.")
        options = {
            "choices": [
                {"id": "true", "text": "Đúng"},
                {"id": "false", "text": "Sai"},
            ]
        }
        answer_key = "true" if value in {"true", "đúng"} else "false"
    else:
        pairs = []
        for line in choices_text.splitlines():
            if not line.strip():
                continue
            left, separator, right = line.partition("|")
            left, right = left.strip(), right.strip()
            if not separator or not left or not right:
                raise ValueError("Matching pairs must use one `left | right` entry per line.")
            pairs.append((left, right))
        if not 2 <= len(pairs) <= 8:
            raise ValueError("Add 2–8 matching pairs.")
        if len({left.casefold() for left, _ in pairs}) != len(pairs):
            raise ValueError("Matching prompts must be unique.")
        if len({right.casefold() for _, right in pairs}) != len(pairs):
            raise ValueError("Matching answers must be unique.")
        left_items = [{"id": f"L{index}", "text": left} for index, (left, _) in enumerate(pairs, 1)]
        right_items = [{"id": f"R{index}", "text": right} for index, (_, right) in enumerate(pairs, 1)]
        options = {"left": left_items, "right": right_items}
        answer_key = {
            f"L{index}": f"R{index}" for index in range(1, len(pairs) + 1)
        }

    return {
        "prompt": prompt,
        "question_type": question_type,
        "options": options,
        "answer_key": answer_key,
        "explanation": explanation,
        "points": points,
        "difficulty": difficulty,
    }


def _insert_question(
    connection: sqlite3.Connection,
    quiz_id: int,
    position: int,
    question: dict[str, Any],
) -> int:
    cursor = connection.execute(
        """
        INSERT INTO quiz_questions (
            quiz_id, position, prompt, question_type, options_json,
            answer_key_json, explanation, points, difficulty
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            quiz_id,
            position,
            question["prompt"],
            question["question_type"],
            json.dumps(question["options"], ensure_ascii=False),
            json.dumps(question["answer_key"], ensure_ascii=False),
            question["explanation"],
            question["points"],
            question["difficulty"],
        ),
    )
    return int(cursor.lastrowid)


def add_questions(
    teacher_id: int,
    quiz_id: int,
    questions: list[dict[str, Any]],
    batch_token: str,
) -> list[int]:
    if not isinstance(questions, list) or not 1 <= len(questions) <= 100:
        raise ValueError("Import between 1 and 100 questions at a time.")
    if any(not isinstance(question, dict) for question in questions):
        raise ValueError("Each imported question must be a question record.")
    if not isinstance(batch_token, str) or not batch_token.strip() or len(batch_token) > 100:
        raise ValueError("A valid import batch token is required.")

    normalized = [
        validate_question_data(
            question.get("prompt"),
            question.get("question_type"),
            question.get("choices_text", ""),
            question.get("correct_text", ""),
            question.get("explanation", ""),
            question.get("points"),
            question.get("difficulty", "medium"),
        )
        for question in questions
    ]
    payload_hash = hashlib.sha256(
        json.dumps(normalized, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()

    with database._write_connection() as connection:
        quiz = _quiz_for_teacher(connection, teacher_id, quiz_id)
        if quiz["status"] != "draft":
            raise ValueError("Questions cannot be changed after the quiz is published.")

        prior_batch = connection.execute(
            """
            SELECT payload_hash, first_position, question_count
            FROM quiz_question_import_batches
            WHERE quiz_id = ? AND batch_token = ?
            """,
            (quiz_id, batch_token.strip()),
        ).fetchone()
        if prior_batch is not None:
            if prior_batch["payload_hash"] != payload_hash:
                raise ValueError("This import batch token was already used for different questions.")
            rows = connection.execute(
                """
                SELECT id FROM quiz_questions
                WHERE quiz_id = ? AND position >= ? AND position < ?
                ORDER BY position
                """,
                (
                    quiz_id,
                    prior_batch["first_position"],
                    prior_batch["first_position"] + prior_batch["question_count"],
                ),
            ).fetchall()
            if len(rows) != prior_batch["question_count"]:
                raise RuntimeError("The saved import batch is incomplete.")
            return [int(row["id"]) for row in rows]

        first_position = int(
            connection.execute(
                "SELECT COALESCE(MAX(position), 0) + 1 FROM quiz_questions WHERE quiz_id = ?",
                (quiz_id,),
            ).fetchone()[0]
        )
        connection.execute(
            """
            INSERT INTO quiz_question_import_batches (
                quiz_id, batch_token, payload_hash, first_position, question_count
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (quiz_id, batch_token.strip(), payload_hash, first_position, len(normalized)),
        )
        return [
            _insert_question(connection, quiz_id, first_position + index, question)
            for index, question in enumerate(normalized)
        ]


def list_teacher_questions(teacher_id: int, quiz_id: int) -> list[sqlite3.Row]:
    with database.closing(database.get_connection()) as connection:
        _quiz_for_teacher(connection, teacher_id, quiz_id)
        return connection.execute(
            "SELECT * FROM quiz_questions WHERE quiz_id = ? ORDER BY position",
            (quiz_id,),
        ).fetchall()


def get_quiz_publish_preview(teacher_id: int, quiz_id: int) -> dict[str, Any]:
    with database.closing(database.get_connection()) as connection:
        quiz = _quiz_for_teacher(connection, teacher_id, quiz_id)
        eligible = _eligible_question_rows(connection, quiz)
        selected = eligible[: int(quiz["question_count"])]
        question_type_counts: dict[str, int] = {}
        pair_count = 0
        for row in selected:
            question_type = str(row["question_type"])
            question_type_counts[question_type] = (
                question_type_counts.get(question_type, 0) + 1
            )
            if question_type == "matching":
                pair_count += len(json.loads(row["options_json"]).get("left", []))
            else:
                pair_count += 1
        saved_count = int(
            connection.execute(
                "SELECT COUNT(*) FROM quiz_questions WHERE quiz_id = ?",
                (quiz_id,),
            ).fetchone()[0]
        )
        return {
            "game_type": quiz["game_type"],
            "game_difficulty": quiz["game_difficulty"],
            "question_difficulty": quiz["question_difficulty"],
            "saved_question_count": saved_count,
            "eligible_question_count": len(eligible),
            "required_question_count": int(quiz["question_count"]),
            "selected_question_count": len(selected),
            "question_type_counts": question_type_counts,
            "memory_pair_count": pair_count,
            "questions_ready": len(eligible) >= int(quiz["question_count"])
            and (quiz["game_type"] != "memory_match" or pair_count <= 30),
        }


def _make_random_teams(
    connection: sqlite3.Connection, quiz: sqlite3.Row, quiz_id: int
) -> None:
    roster = [int(row["id"]) for row in _quiz_roster(connection, quiz_id)]
    if len(roster) < 2:
        raise ValueError("Team Battle needs at least two active students.")
    team_count = int(quiz["team_count"])
    if team_count > len(roster):
        raise ValueError("The configured team count cannot exceed the active student roster.")
    secrets.SystemRandom().shuffle(roster)
    team_ids: list[int] = []
    for index in range(team_count):
        cursor = connection.execute(
            "INSERT INTO quiz_teams (quiz_id, name) VALUES (?, ?)",
            (quiz_id, f"Đội {index + 1}"),
        )
        team_ids.append(int(cursor.lastrowid))
    connection.executemany(
        """
        INSERT INTO quiz_team_members (quiz_id, team_id, user_id)
        VALUES (?, ?, ?)
        """,
        [
            (quiz_id, team_ids[index % team_count], user_id)
            for index, user_id in enumerate(roster)
        ],
    )


def publish_quiz(teacher_id: int, quiz_id: int) -> None:
    with database._write_connection() as connection:
        quiz = _quiz_for_teacher(connection, teacher_id, quiz_id)
        if quiz["status"] != "draft":
            raise ValueError("Only draft quizzes can be published.")
        event = connection.execute(
            """
            SELECT e.status, e.can_manage_quests, e.can_grant_rewards
            FROM quiz_events qe JOIN events e ON e.id = qe.event_id
            WHERE qe.quiz_id = ?
            """,
            (quiz_id,),
        ).fetchone()
        if event is not None:
            if event["status"] != "open":
                raise ValueError("This event is closed.")
            if not event["can_manage_quests"]:
                raise PermissionError(
                    "This event no longer allows its organizer to manage games."
                )
            if (quiz["xp_reward"] or quiz["gp_reward"]) and not event["can_grant_rewards"]:
                raise PermissionError(
                    "This event no longer allows game rewards."
                )
        eligible = _eligible_question_rows(connection, quiz)
        question_count = len(eligible)
        if question_count < quiz["question_count"]:
            raise ValueError(
                f"Add at least {quiz['question_count']} eligible questions "
                "for this game and difficulty before publishing."
            )
        if quiz["game_type"] == "memory_match":
            pair_count = sum(
                len(json.loads(row["options_json"]).get("left", []))
                if row["question_type"] == "matching"
                else 1
                for row in eligible[: int(quiz["question_count"])]
            )
            if pair_count > 30:
                raise ValueError(
                    "Memory Match supports at most 30 pairs per game. "
                    "Reduce the question count or use fewer pairs in matching questions."
                )
        if _parse_utc(quiz["closes_at"]) <= datetime.now(timezone.utc):
            raise ValueError("The closing time has already passed.")
        roster = _quiz_roster(connection, quiz_id)
        if not roster:
            raise ValueError("At least one active student must be in the assigned classes.")
        if quiz["mode"] == "team":
            if quiz["team_assignment"] == "random":
                if int(quiz["team_count"]) > len(roster):
                    raise ValueError(
                        "The configured team count cannot exceed the active student roster."
                    )
                _make_random_teams(connection, quiz, quiz_id)
            else:
                team_total = connection.execute(
                    "SELECT COUNT(*) FROM quiz_teams WHERE quiz_id = ?",
                    (quiz_id,),
                ).fetchone()[0]
                member_total = connection.execute(
                    "SELECT COUNT(*) FROM quiz_team_members WHERE quiz_id = ?",
                    (quiz_id,),
                ).fetchone()[0]
                if team_total < 2 or member_total != len(roster):
                    raise ValueError("Assign every student to a team before publishing.")
        connection.execute(
            "UPDATE quizzes SET status = 'published', updated_at = ? WHERE id = ?",
            (_now(), quiz_id),
        )


def set_quiz_status(teacher_id: int, quiz_id: int, status: str) -> None:
    if status not in {"published", "closed"}:
        raise ValueError("Choose a valid quiz status.")
    with database._write_connection() as connection:
        quiz = _quiz_for_teacher(connection, teacher_id, quiz_id)
        if quiz["status"] == "moderated":
            raise ValueError("A moderated quiz can only be changed by an Administrator.")
        if status == "published" and quiz["status"] != "published":
            raise ValueError("Use the publish workflow to publish a draft quiz.")
        connection.execute(
            """
            UPDATE quizzes
            SET status = ?, is_paused = 0, paused_at = NULL, updated_at = ?
            WHERE id = ?
            """,
            (status, _now(), quiz_id),
        )
        if status == "closed":
            _expire_active_attempts(connection, quiz_id)


def set_quiz_paused(teacher_id: int, quiz_id: int, paused: bool) -> None:
    if not isinstance(paused, bool):
        raise ValueError("Choose whether the game should be paused.")
    with database._write_connection() as connection:
        quiz = _quiz_for_teacher(connection, teacher_id, quiz_id)
        if quiz["status"] != "published":
            raise ValueError("Only a published game can be paused or resumed.")
        if bool(quiz["is_paused"]) == paused:
            return
        now = datetime.now(timezone.utc)
        if paused:
            connection.execute(
                """
                UPDATE quizzes
                SET is_paused = 1, paused_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (now.isoformat(), now.isoformat(), quiz_id),
            )
            return

        paused_at = _parse_utc(quiz["paused_at"])
        pause_duration = now - paused_at
        active_attempts = connection.execute(
            """
            SELECT id, deadline_at, question_deadline_at
            FROM quiz_attempts
            WHERE quiz_id = ? AND status = 'active'
            """,
            (quiz_id,),
        ).fetchall()
        for attempt in active_attempts:
            connection.execute(
                """
                UPDATE quiz_attempts
                SET deadline_at = ?, question_deadline_at = ?
                WHERE id = ?
                """,
                (
                    (_parse_utc(attempt["deadline_at"]) + pause_duration).isoformat(),
                    (
                        _parse_utc(attempt["question_deadline_at"])
                        + pause_duration
                    ).isoformat(),
                    attempt["id"],
                ),
            )
        connection.execute(
            """
            UPDATE quizzes
            SET is_paused = 0, paused_at = NULL, updated_at = ?
            WHERE id = ?
            """,
            (now.isoformat(), quiz_id),
        )


def _quiz_member(
    connection: sqlite3.Connection, student_id: int, quiz_id: int
) -> sqlite3.Row:
    _require_account(connection, student_id, ("student",))
    quiz = connection.execute(
        """
        SELECT q.* FROM quizzes q
        WHERE q.id = ?
          AND (
              EXISTS (
                  SELECT 1 FROM quiz_classes qc
                  JOIN class_members cm ON cm.class_id = qc.class_id
                  WHERE qc.quiz_id = q.id AND cm.user_id = ?
              )
              OR EXISTS (
                  SELECT 1 FROM quiz_events qe
                  JOIN event_members em ON em.event_id = qe.event_id
                  WHERE qe.quiz_id = q.id AND em.user_id = ?
              )
          )
        """,
        (quiz_id, student_id, student_id),
    ).fetchone()
    if quiz is None:
        raise PermissionError("This quiz is not assigned to one of your classes.")
    return quiz


def _quiz_card(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "title": row["title"],
        "description": row["description"],
        "game_type": row["game_type"],
        "game_difficulty": row["game_difficulty"],
        "question_difficulty": row["question_difficulty"],
        "mode": row["mode"],
        "delivery_mode": row["delivery_mode"],
        "starts_at": row["starts_at"],
        "closes_at": row["closes_at"],
        "duration_seconds": int(row["duration_seconds"]),
        "seconds_per_question": int(row["seconds_per_question"]),
        "question_count": int(row["question_count"]),
        "max_attempts": int(row["max_attempts"]),
        "xp_reward": int(row["xp_reward"]),
        "gp_reward": int(row["gp_reward"]),
        "boss_health": int(row["boss_health"]),
        "boss_current_health": int(row["boss_current_health"]),
        "join_code": row["join_code"],
        "status": row["status"],
        "is_paused": bool(row["is_paused"]),
        "teacher_id": int(row["teacher_id"]),
        "attempt_id": row["attempt_id"] if "attempt_id" in row.keys() else None,
        "attempt_count": int(row["attempt_count"]) if "attempt_count" in row.keys() else 0,
    }


def list_student_quizzes(student_id: int) -> list[dict[str, Any]]:
    with database.closing(database.get_connection()) as connection:
        _require_account(connection, student_id, ("student",))
        rows = connection.execute(
            """
            SELECT q.*,
                   (SELECT a.id FROM quiz_attempts a
                    WHERE a.quiz_id = q.id AND a.user_id = ? AND a.status = 'active'
                    LIMIT 1) AS attempt_id,
                   (SELECT COUNT(*) FROM quiz_attempts a
                    WHERE a.quiz_id = q.id AND a.user_id = ?) AS attempt_count
            FROM quizzes q
            WHERE q.status IN ('published', 'closed')
              AND (
                  EXISTS (
                      SELECT 1 FROM quiz_classes qc
                      JOIN class_members cm ON cm.class_id = qc.class_id
                      WHERE qc.quiz_id = q.id AND cm.user_id = ?
                  )
                  OR EXISTS (
                      SELECT 1 FROM quiz_events qe
                      JOIN event_members em ON em.event_id = qe.event_id
                      WHERE qe.quiz_id = q.id AND em.user_id = ?
                  )
              )
            ORDER BY q.starts_at DESC, q.created_at DESC
            """,
            (student_id, student_id, student_id, student_id),
        ).fetchall()
        return [_quiz_card(row) for row in rows]


def find_quiz_by_code(student_id: int, join_code: str) -> dict[str, Any]:
    if not isinstance(join_code, str) or not join_code.strip():
        raise ValueError("Enter a room code.")
    with database.closing(database.get_connection()) as connection:
        _require_account(connection, student_id, ("student",))
        row = connection.execute(
            """
            SELECT q.*,
                   (SELECT a.id FROM quiz_attempts a
                    WHERE a.quiz_id = q.id AND a.user_id = ? AND a.status = 'active'
                    LIMIT 1) AS attempt_id,
                   (SELECT COUNT(*) FROM quiz_attempts a
                    WHERE a.quiz_id = q.id AND a.user_id = ?) AS attempt_count
            FROM quizzes q WHERE q.join_code = ? COLLATE NOCASE
            """,
            (student_id, student_id, join_code.strip()),
        ).fetchone()
        if row is None:
            raise LookupError("No Quiz Battle matches that room code.")
        quiz = _quiz_member(connection, student_id, int(row["id"]))
        if quiz["game_type"] != "quiz_battle":
            raise ValueError("This code belongs to a game in Game Center.")
        if quiz["status"] not in {"published", "closed"}:
            raise ValueError("This Quiz Battle is not available.")
        return _quiz_card(row)


def _question_max_score(points: int) -> int:
    return points + round(points * 0.5)


def _attempt_question_ids(
    connection: sqlite3.Connection, attempt_id: int
) -> list[int]:
    return [
        int(row["question_id"])
        for row in connection.execute(
            """
            SELECT question_id FROM quiz_attempt_questions
            WHERE attempt_id = ? ORDER BY position
            """,
            (attempt_id,),
        )
    ]


def _create_memory_board(
    connection: sqlite3.Connection, attempt_id: int
) -> dict[str, Any]:
    questions = connection.execute(
        """
        SELECT q.* FROM quiz_attempt_questions aq
        JOIN quiz_questions q ON q.id = aq.question_id
        WHERE aq.attempt_id = ? ORDER BY aq.position
        """,
        (attempt_id,),
    ).fetchall()
    cards: list[dict[str, Any]] = []
    pairs: dict[str, dict[str, Any]] = {}
    question_pairs: dict[str, list[str]] = {}

    for question in questions:
        question_id = int(question["id"])
        question_type = question["question_type"]
        options = json.loads(question["options_json"])
        answer_key = json.loads(question["answer_key_json"])
        question_pair_ids: list[str] = []
        if question_type == "matching":
            left_by_id = {item["id"]: item["text"] for item in options["left"]}
            right_by_id = {item["id"]: item["text"] for item in options["right"]}
            pair_rows = [
                (left_by_id[left_id], right_by_id[right_id])
                for left_id, right_id in answer_key.items()
            ]
        else:
            choices = {item["id"]: item["text"] for item in options["choices"]}
            correct_ids = answer_key if isinstance(answer_key, list) else [answer_key]
            answer_text = " · ".join(choices[choice_id] for choice_id in correct_ids)
            pair_rows = [(question["prompt"], answer_text)]

        for pair_index, (left_text, right_text) in enumerate(pair_rows, 1):
            pair_id = f"{question_id}:{pair_index}"
            question_pair_ids.append(pair_id)
            pairs[pair_id] = {
                "question_id": question_id,
                "answer_payload": answer_key,
            }
            cards.extend(
                [
                    {
                        "id": f"{pair_id}:left",
                        "pair_id": pair_id,
                        "side": "left",
                        "label": left_text,
                    },
                    {
                        "id": f"{pair_id}:right",
                        "pair_id": pair_id,
                        "side": "right",
                        "label": right_text,
                    },
                ]
            )
        question_pairs[str(question_id)] = question_pair_ids

    secrets.SystemRandom().shuffle(cards)
    return {
        "cards": cards,
        "pairs": pairs,
        "question_pairs": question_pairs,
    }


def start_attempt(student_id: int, quiz_id: int) -> int:
    with database._write_connection() as connection:
        quiz = _quiz_member(connection, student_id, quiz_id)
        now = datetime.now(timezone.utc)
        if quiz["status"] != "published" or quiz["is_paused"]:
            raise ValueError("This Quiz Battle is not accepting new attempts.")
        event = connection.execute(
            """
            SELECT e.status FROM quiz_events qe
            JOIN events e ON e.id = qe.event_id
            WHERE qe.quiz_id = ?
            """,
            (quiz_id,),
        ).fetchone()
        if event is not None and event["status"] != "open":
            raise ValueError("This event is closed to new game attempts.")
        if now < _parse_utc(quiz["starts_at"]) or now >= _parse_utc(quiz["closes_at"]):
            raise ValueError("This Quiz Battle is outside its participation window.")
        active = connection.execute(
            """
            SELECT id FROM quiz_attempts
            WHERE quiz_id = ? AND user_id = ? AND status = 'active'
            """,
            (quiz_id, student_id),
        ).fetchone()
        if active is not None:
            return int(active["id"])
        attempt_count = connection.execute(
            "SELECT COUNT(*) FROM quiz_attempts WHERE quiz_id = ? AND user_id = ?",
            (quiz_id, student_id),
        ).fetchone()[0]
        if attempt_count >= quiz["max_attempts"]:
            raise ValueError("You have used all attempts for this Quiz Battle.")
        team_id = None
        if quiz["mode"] == "team":
            membership = connection.execute(
                """
                SELECT team_id FROM quiz_team_members
                WHERE quiz_id = ? AND user_id = ?
                """,
                (quiz_id, student_id),
            ).fetchone()
            if membership is None:
                raise PermissionError("You are not assigned to a team for this quiz.")
            team_id = int(membership["team_id"])

        questions = _eligible_question_rows(connection, quiz)
        if len(questions) < quiz["question_count"]:
            raise ValueError("This Quiz Battle does not have enough questions.")
        if quiz["game_type"] == "memory_match":
            selected = questions[: int(quiz["question_count"])]
        else:
            secrets.SystemRandom().shuffle(questions)
            selected = questions[: int(quiz["question_count"])]
        max_score = sum(_question_max_score(int(question["points"])) for question in selected)
        started_at = now.isoformat(timespec="seconds").replace("+00:00", "Z")
        deadline = min(
            now + timedelta(seconds=int(quiz["duration_seconds"])),
            _parse_utc(quiz["closes_at"]),
        )
        deadline_at = deadline.isoformat(timespec="seconds").replace("+00:00", "Z")
        question_deadline = deadline
        if quiz["seconds_per_question"]:
            question_deadline = min(
                now + timedelta(seconds=int(quiz["seconds_per_question"])),
                deadline,
            )
        question_deadline_at = question_deadline.isoformat(timespec="seconds").replace(
            "+00:00", "Z"
        )
        cursor = connection.execute(
            """
            INSERT INTO quiz_attempts (
                quiz_id, user_id, team_id, started_at, deadline_at,
                question_started_at, question_deadline_at, max_score
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                quiz_id,
                student_id,
                team_id,
                started_at,
                deadline_at,
                started_at,
                question_deadline_at,
                max_score,
            ),
        )
        attempt_id = int(cursor.lastrowid)
        connection.executemany(
            """
            INSERT INTO quiz_attempt_questions (attempt_id, question_id, position, points)
            VALUES (?, ?, ?, ?)
            """,
            [
                (attempt_id, int(question["id"]), index, int(question["points"]))
                for index, question in enumerate(selected, 1)
            ],
        )
        if quiz["game_type"] == "memory_match":
            board = _create_memory_board(connection, attempt_id)
            connection.execute(
                """
                INSERT INTO memory_match_states (attempt_id, board_json)
                VALUES (?, ?)
                """,
                (attempt_id, json.dumps(board, ensure_ascii=False)),
            )
        return attempt_id


def _award_final_attempt(
    connection: sqlite3.Connection,
    attempt: sqlite3.Row,
    quiz: sqlite3.Row,
    status: str,
    finished_at: str,
) -> None:
    totals = connection.execute(
        """
        SELECT COALESCE(SUM(points_awarded), 0) AS score,
               COALESCE(SUM(is_correct), 0) AS correct_count
        FROM quiz_answers WHERE attempt_id = ?
        """,
        (attempt["id"],),
    ).fetchone()
    score = int(totals["score"])
    correct_count = int(totals["correct_count"])
    elapsed_ms = max(
        0,
        int(
            (_parse_utc(finished_at) - _parse_utc(attempt["started_at"])).total_seconds()
            * 1000
        ),
    )
    connection.execute(
        """
        UPDATE quiz_attempts
        SET status = ?, score = ?, correct_count = ?, finished_at = ?, elapsed_ms = ?
        WHERE id = ? AND status = 'active'
        """,
        (
            status,
            score,
            correct_count,
            finished_at,
            elapsed_ms,
            attempt["id"],
        ),
    )
    ratio = min(1.0, score / int(attempt["max_score"])) if attempt["max_score"] else 0.0
    event = connection.execute(
        """
        SELECT e.can_grant_rewards
        FROM quiz_events qe JOIN events e ON e.id = qe.event_id
        WHERE qe.quiz_id = ?
        """,
        (quiz["id"],),
    ).fetchone()
    rewards_allowed = event is None or bool(event["can_grant_rewards"])
    xp_amount = (
        math.floor(int(quiz["xp_reward"]) * ratio) if rewards_allowed else 0
    )
    gp_amount = (
        math.floor(int(quiz["gp_reward"]) * ratio) if rewards_allowed else 0
    )
    connection.execute(
        """
        INSERT INTO quiz_reward_transactions (
            attempt_id, user_id, xp_amount, gp_amount, granted_by
        ) VALUES (?, ?, ?, ?, ?)
        """,
        (
            attempt["id"],
            attempt["user_id"],
            xp_amount,
            gp_amount,
            quiz["teacher_id"],
        ),
    )
    profile = connection.execute(
        "SELECT total_xp, total_gp FROM player_profiles WHERE user_id = ?",
        (attempt["user_id"],),
    ).fetchone()
    total_xp = (int(profile["total_xp"]) if profile else 0) + xp_amount
    total_gp = (int(profile["total_gp"]) if profile else 0) + gp_amount
    connection.execute(
        """
        INSERT INTO player_profiles (user_id, total_xp, total_gp, level, updated_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(user_id) DO UPDATE SET
            total_xp = excluded.total_xp,
            total_gp = excluded.total_gp,
            level = excluded.level,
            updated_at = excluded.updated_at
        """,
        (attempt["user_id"], total_xp, total_gp, total_xp // 100 + 1, finished_at),
    )
    if correct_count == len(_attempt_question_ids(connection, int(attempt["id"]))):
        connection.execute(
            """
            INSERT OR IGNORE INTO quiz_badges (attempt_id, user_id, badge_key)
            VALUES (?, ?, 'perfect')
            """,
            (attempt["id"], attempt["user_id"]),
        )
        if quiz["game_type"] == "dungeon_challenge":
            connection.execute(
                """
                INSERT OR IGNORE INTO quiz_badges (attempt_id, user_id, badge_key)
                VALUES (?, ?, 'dungeon_cleared')
                """,
                (attempt["id"], attempt["user_id"]),
            )
    defeated_by = connection.execute(
        "SELECT boss_defeated_by FROM quizzes WHERE id = ?", (quiz["id"],)
    ).fetchone()["boss_defeated_by"]
    if quiz["mode"] == "boss" and defeated_by == attempt["user_id"]:
        connection.execute(
            """
            INSERT OR IGNORE INTO quiz_badges (attempt_id, user_id, badge_key)
            VALUES (?, ?, 'boss_slayer')
            """,
            (attempt["id"], attempt["user_id"]),
        )
    import achievement_service

    achievement_service.evaluate_player_achievements(
        connection, int(attempt["user_id"])
    )


def _finish_expired_attempt(
    connection: sqlite3.Connection,
    attempt: sqlite3.Row,
    quiz: sqlite3.Row,
    now: str,
) -> None:
    questions = connection.execute(
        """
        SELECT aq.question_id FROM quiz_attempt_questions aq
        LEFT JOIN quiz_answers a
          ON a.attempt_id = aq.attempt_id AND a.question_id = aq.question_id
        WHERE aq.attempt_id = ? AND a.id IS NULL
        """,
        (attempt["id"],),
    ).fetchall()
    connection.executemany(
        """
        INSERT INTO quiz_answers (
            attempt_id, question_id, answer_json, is_correct,
            points_awarded, response_ms, answered_at
        ) VALUES (?, ?, 'null', 0, 0, 0, ?)
        """,
        [(attempt["id"], row["question_id"], now) for row in questions],
    )
    _award_final_attempt(connection, attempt, quiz, "expired", now)


def _expire_current_question(
    connection: sqlite3.Connection,
    attempt: sqlite3.Row,
    quiz: sqlite3.Row,
    now: str,
) -> None:
    question = connection.execute(
        """
        SELECT aq.question_id FROM quiz_attempt_questions aq
        LEFT JOIN quiz_answers a
          ON a.attempt_id = aq.attempt_id AND a.question_id = aq.question_id
        WHERE aq.attempt_id = ? AND a.id IS NULL
        ORDER BY aq.position LIMIT 1
        """,
        (attempt["id"],),
    ).fetchone()
    if question is None:
        _award_final_attempt(connection, attempt, quiz, "submitted", now)
        return
    connection.execute(
        """
        INSERT INTO quiz_answers (
            attempt_id, question_id, answer_json, is_correct,
            points_awarded, response_ms, answered_at
        ) VALUES (?, ?, 'null', 0, 0, 0, ?)
        """,
        (attempt["id"], question["question_id"], now),
    )
    answered = connection.execute(
        "SELECT COUNT(*) FROM quiz_answers WHERE attempt_id = ?",
        (attempt["id"],),
    ).fetchone()[0]
    if answered >= len(_attempt_question_ids(connection, int(attempt["id"]))):
        _award_final_attempt(connection, attempt, quiz, "expired", now)
        return
    next_deadline = _parse_utc(attempt["deadline_at"])
    if quiz["seconds_per_question"]:
        next_deadline = min(
            _parse_utc(now) + timedelta(seconds=int(quiz["seconds_per_question"])),
            next_deadline,
        )
    connection.execute(
        """
        UPDATE quiz_attempts
        SET question_started_at = ?, question_deadline_at = ?
        WHERE id = ? AND status = 'active'
        """,
        (
            now,
            next_deadline.isoformat(timespec="seconds").replace("+00:00", "Z"),
            attempt["id"],
        ),
    )


def _expire_active_attempts(connection: sqlite3.Connection, quiz_id: int) -> None:
    now = _now()
    active_attempts = connection.execute(
        "SELECT * FROM quiz_attempts WHERE quiz_id = ? AND status = 'active'",
        (quiz_id,),
    ).fetchall()
    quiz = connection.execute("SELECT * FROM quizzes WHERE id = ?", (quiz_id,)).fetchone()
    for attempt in active_attempts:
        _finish_expired_attempt(connection, attempt, quiz, now)


def _refresh_attempt_clock(student_id: int, attempt_id: int) -> None:
    should_sync = False
    with database.closing(database.get_connection()) as connection:
        _require_account(connection, student_id, ("student",))
        attempt = connection.execute(
            """
            SELECT a.*, q.seconds_per_question, q.is_paused
            FROM quiz_attempts a JOIN quizzes q ON q.id = a.quiz_id
            WHERE a.id = ? AND a.user_id = ?
            """,
            (attempt_id, student_id),
        ).fetchone()
        if attempt is None:
            raise PermissionError("This attempt does not belong to your account.")
        if attempt["status"] == "active" and not attempt["is_paused"]:
            now = _now()
            should_sync = (
                now >= attempt["deadline_at"]
                or now >= attempt["question_deadline_at"]
            )
    if not should_sync:
        return

    with database._write_connection() as connection:
        _require_account(connection, student_id, ("student",))
        attempt = connection.execute(
            "SELECT * FROM quiz_attempts WHERE id = ? AND user_id = ?",
            (attempt_id, student_id),
        ).fetchone()
        if attempt is None or attempt["status"] != "active":
            return
        quiz = connection.execute(
            "SELECT * FROM quizzes WHERE id = ?", (attempt["quiz_id"],)
        ).fetchone()
        now = _now()
        if now >= attempt["deadline_at"]:
            _finish_expired_attempt(connection, attempt, quiz, now)
        elif now >= attempt["question_deadline_at"]:
            _expire_current_question(connection, attempt, quiz, now)


def _safe_question(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "position": int(row["position"]),
        "prompt": row["prompt"],
        "question_type": row["question_type"],
        "options": json.loads(row["options_json"]),
        "points": int(row["points"]),
    }


def _format_correct_answer(question: sqlite3.Row) -> str:
    options = json.loads(question["options_json"])
    answer = json.loads(question["answer_key_json"])
    if question["question_type"] == "matching":
        left_by_id = {item["id"]: item["text"] for item in options["left"]}
        right_by_id = {item["id"]: item["text"] for item in options["right"]}
        return "\n".join(
            f"{left_by_id[left]} → {right_by_id[right]}"
            for left, right in answer.items()
        )
    choices = {item["id"]: item["text"] for item in options["choices"]}
    selected = answer if isinstance(answer, list) else [answer]
    return ", ".join(choices.get(choice, choice) for choice in selected)


def get_attempt_view(student_id: int, attempt_id: int) -> dict[str, Any]:
    _refresh_attempt_clock(student_id, attempt_id)
    with database.closing(database.get_connection()) as connection:
        _require_account(connection, student_id, ("student",))
        attempt = connection.execute(
            """
            SELECT a.*, q.title, q.description, q.mode, q.delivery_mode,
                   q.feedback_mode, q.seconds_per_question, q.boss_health,
                   q.boss_current_health, q.boss_defeated_by, q.game_type,
                   q.game_difficulty, q.is_paused, q.paused_at
            FROM quiz_attempts a JOIN quizzes q ON q.id = a.quiz_id
            WHERE a.id = ? AND a.user_id = ?
            """,
            (attempt_id, student_id),
        ).fetchone()
        if attempt is None:
            raise PermissionError("This attempt does not belong to your account.")
        view: dict[str, Any] = {
            "attempt_id": int(attempt_id),
            "quiz_id": int(attempt["quiz_id"]),
            "title": attempt["title"],
            "game_type": attempt["game_type"],
            "game_difficulty": attempt["game_difficulty"],
            "is_paused": bool(attempt["is_paused"]),
            "description": attempt["description"],
            "mode": attempt["mode"],
            "delivery_mode": attempt["delivery_mode"],
            "feedback_mode": attempt["feedback_mode"],
            "status": attempt["status"],
            "boss_health": int(attempt["boss_health"]),
            "boss_current_health": int(attempt["boss_current_health"]),
            "boss_defeated": attempt["boss_current_health"] == 0
            and attempt["boss_health"] > 0,
        }
        if attempt["status"] != "active":
            return view

        question = connection.execute(
            """
            SELECT q.*, aq.position
            FROM quiz_attempt_questions aq
            JOIN quiz_questions q ON q.id = aq.question_id
            LEFT JOIN quiz_answers a
              ON a.attempt_id = aq.attempt_id AND a.question_id = aq.question_id
            WHERE aq.attempt_id = ? AND a.id IS NULL
            ORDER BY aq.position LIMIT 1
            """,
            (attempt_id,),
        ).fetchone()
        if question is None:
            return {**view, "status": "submitted"}
        now = (
            _parse_utc(attempt["paused_at"])
            if attempt["is_paused"]
            else datetime.now(timezone.utc)
        )
        attempt_deadline = _parse_utc(attempt["deadline_at"])
        question_deadline = _parse_utc(attempt["question_deadline_at"])
        view.update(
            {
                "question_index": int(question["position"]),
                "question_total": len(_attempt_question_ids(connection, attempt_id)),
                "seconds_remaining": max(
                    0, math.ceil((attempt_deadline - now).total_seconds())
                ),
                "question_seconds_remaining": max(
                    0, math.ceil((question_deadline - now).total_seconds())
                ),
                "score": int(attempt["score"]),
                "max_score": int(attempt["max_score"]),
            }
        )
        if attempt["game_type"] == "dungeon_challenge":
            totals = connection.execute(
                """
                SELECT COALESCE(SUM(is_correct), 0) AS correct_count,
                       COUNT(*) - COALESCE(SUM(is_correct), 0) AS incorrect_count
                FROM quiz_answers WHERE attempt_id = ?
                """,
                (attempt_id,),
            ).fetchone()
            view.update(
                {
                    "player_health": max(0, 3 - int(totals["incorrect_count"])),
                    "player_health_max": 3,
                    "monster_health": max(
                        0, view["question_total"] - int(totals["correct_count"])
                    ),
                    "monster_health_max": view["question_total"],
                    "correct_count": int(totals["correct_count"]),
                    "incorrect_count": int(totals["incorrect_count"]),
                }
            )
        if attempt["feedback_mode"] == "immediate":
            last_answer = connection.execute(
                """
                SELECT a.is_correct, a.points_awarded, q.explanation,
                       q.options_json, q.answer_key_json, q.question_type
                FROM quiz_answers a JOIN quiz_questions q ON q.id = a.question_id
                WHERE a.attempt_id = ? ORDER BY a.id DESC LIMIT 1
                """,
                (attempt_id,),
            ).fetchone()
            if last_answer is not None:
                view["last_feedback"] = {
                    "is_correct": bool(last_answer["is_correct"]),
                    "points_awarded": int(last_answer["points_awarded"]),
                    "explanation": last_answer["explanation"],
                    "correct_answer": _format_correct_answer(last_answer),
                }
        if not attempt["is_paused"]:
            view["question"] = _safe_question(question)
        return view


def _normalise_answer(
    question_type: str, payload: Any, options: dict[str, Any]
) -> Any:
    if question_type in {"single", "true_false"}:
        if not isinstance(payload, str):
            raise ValueError("Choose one answer.")
        allowed = {choice["id"] for choice in options["choices"]}
        if payload not in allowed:
            raise ValueError("Choose one of the displayed answers.")
        return payload
    if question_type == "multiple":
        if not isinstance(payload, list):
            raise ValueError("Select one or more answers.")
        allowed = {choice["id"] for choice in options["choices"]}
        if any(not isinstance(value, str) or value not in allowed for value in payload):
            raise ValueError("Answers must match the displayed choices.")
        if len(payload) != len(set(payload)):
            raise ValueError("An answer cannot be selected more than once.")
        return sorted(payload)
    if question_type == "matching":
        if not isinstance(payload, dict):
            raise ValueError("Match each item with one answer.")
        left_ids = {item["id"] for item in options["left"]}
        right_ids = {item["id"] for item in options["right"]}
        if set(payload) != left_ids or any(value not in right_ids for value in payload.values()):
            raise ValueError("Complete each matching pair using the displayed options.")
        if len(set(payload.values())) != len(payload):
            raise ValueError("Each matching answer can only be used once.")
        return payload
    raise ValueError("Unsupported question type.")


def _record_answer_locked(
    connection: sqlite3.Connection,
    attempt: sqlite3.Row,
    quiz: sqlite3.Row,
    question: sqlite3.Row,
    payload: Any,
    now: str,
) -> dict[str, Any]:
    options = json.loads(question["options_json"])
    answer = _normalise_answer(question["question_type"], payload, options)
    answer_key = json.loads(question["answer_key_json"])
    correct = answer == answer_key
    elapsed_ms = max(
        0,
        int(
            (_parse_utc(now) - _parse_utc(attempt["question_started_at"])).total_seconds()
            * 1000
        ),
    )
    time_limit_ms = max(
        1,
        int(
            min(
                (_parse_utc(attempt["question_deadline_at"]) - _parse_utc(attempt["question_started_at"])).total_seconds(),
                (_parse_utc(attempt["deadline_at"]) - _parse_utc(attempt["question_started_at"])).total_seconds(),
            )
            * 1000
        ),
    )
    speed_bonus = (
        round(int(question["points"]) * 0.5 * max(0.0, 1.0 - elapsed_ms / time_limit_ms))
        if correct
        else 0
    )
    points_awarded = int(question["points"]) + speed_bonus if correct else 0
    connection.execute(
        """
        INSERT INTO quiz_answers (
            attempt_id, question_id, answer_json, is_correct,
            points_awarded, response_ms, answered_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            attempt["id"],
            question["id"],
            json.dumps(answer, ensure_ascii=False, sort_keys=True),
            int(correct),
            points_awarded,
            elapsed_ms,
            now,
        ),
    )
    if correct and attempt["team_id"] is not None:
        connection.execute(
            "UPDATE quiz_teams SET score = score + ? WHERE id = ?",
            (points_awarded, attempt["team_id"]),
        )
    if correct and quiz["mode"] == "boss" and quiz["boss_current_health"] > 0:
        new_health = max(0, int(quiz["boss_current_health"]) - points_awarded)
        defeated_by = attempt["user_id"] if new_health == 0 else None
        connection.execute(
            """
            UPDATE quizzes SET boss_current_health = ?, boss_defeated_by = ?
            WHERE id = ?
            """,
            (new_health, defeated_by, quiz["id"]),
        )
    return {"is_correct": correct, "points_awarded": points_awarded}


def get_memory_game_view(student_id: int, attempt_id: int) -> dict[str, Any]:
    _refresh_attempt_clock(student_id, attempt_id)
    with database.closing(database.get_connection()) as connection:
        _require_account(connection, student_id, ("student",))
        attempt = connection.execute(
            """
            SELECT a.*, q.title, q.game_type, q.is_paused, q.paused_at
            FROM quiz_attempts a JOIN quizzes q ON q.id = a.quiz_id
            WHERE a.id = ? AND a.user_id = ?
            """,
            (attempt_id, student_id),
        ).fetchone()
        if attempt is None:
            raise PermissionError("This attempt does not belong to your account.")
        if attempt["game_type"] != "memory_match":
            raise ValueError("This attempt is not a Memory Match game.")
        state = connection.execute(
            "SELECT * FROM memory_match_states WHERE attempt_id = ?",
            (attempt_id,),
        ).fetchone()
        if state is None:
            raise RuntimeError("Memory Match board state is missing.")

        board = json.loads(state["board_json"])
        matched_ids = set(json.loads(state["matched_card_ids_json"]))
        flipped_ids = set(json.loads(state["flipped_card_ids_json"]))
        visible_ids = matched_ids | flipped_ids
        cards = [
            {
                "id": card["id"],
                "text": card["label"] if card["id"] in visible_ids else None,
                "is_matched": card["id"] in matched_ids,
                "is_flipped": card["id"] in flipped_ids,
            }
            for card in board["cards"]
        ]
        total_pairs = len(board["pairs"])
        matched_pairs = len(matched_ids) // 2
        clock_now = (
            _parse_utc(attempt["paused_at"])
            if attempt["is_paused"]
            else datetime.now(timezone.utc)
        )
        return {
            "attempt_id": int(attempt_id),
            "quiz_id": int(attempt["quiz_id"]),
            "title": attempt["title"],
            "status": attempt["status"],
            "is_paused": bool(attempt["is_paused"]),
            "moves": int(state["moves"]),
            "matched_pairs": matched_pairs,
            "total_pairs": total_pairs,
            "progress": matched_pairs / total_pairs if total_pairs else 0.0,
            "seconds_remaining": max(
                0,
                math.ceil(
                    (
                        _parse_utc(attempt["deadline_at"])
                        - clock_now
                    ).total_seconds()
                ),
            )
            if attempt["status"] == "active"
            else 0,
            "last_outcome": state["last_outcome"],
            "cards": cards,
        }


def flip_memory_card(
    student_id: int, attempt_id: int, card_id: str
) -> dict[str, Any]:
    if not isinstance(card_id, str) or not card_id.strip():
        raise ValueError("Choose a valid Memory Match card.")
    _refresh_attempt_clock(student_id, attempt_id)
    with database._write_connection() as connection:
        _require_account(connection, student_id, ("student",))
        attempt = connection.execute(
            """
            SELECT a.*, q.game_type, q.is_paused
            FROM quiz_attempts a JOIN quizzes q ON q.id = a.quiz_id
            WHERE a.id = ? AND a.user_id = ?
            """,
            (attempt_id, student_id),
        ).fetchone()
        if attempt is None:
            raise PermissionError("This attempt does not belong to your account.")
        if attempt["game_type"] != "memory_match":
            raise ValueError("This attempt is not a Memory Match game.")
        if attempt["is_paused"]:
            raise ValueError("This game is paused.")
        if attempt["status"] != "active":
            raise ValueError("This Memory Match game has already ended.")
        state = connection.execute(
            "SELECT * FROM memory_match_states WHERE attempt_id = ?",
            (attempt_id,),
        ).fetchone()
        if state is None:
            raise RuntimeError("Memory Match board state is missing.")
        board = json.loads(state["board_json"])
        card_by_id = {card["id"]: card for card in board["cards"]}
        if card_id not in card_by_id:
            raise ValueError("That card does not belong to this Memory Match board.")

        matched_ids = set(json.loads(state["matched_card_ids_json"]))
        flipped_ids = list(json.loads(state["flipped_card_ids_json"]))
        if card_id in matched_ids:
            raise ValueError("That pair has already been matched.")
        if card_id in flipped_ids:
            raise ValueError("That card is already face up.")
        if len(flipped_ids) == 2:
            flipped_ids = []

        flipped_ids.append(card_id)
        moves = int(state["moves"])
        outcome = ""
        if len(flipped_ids) == 2:
            moves += 1
            first, second = (card_by_id[value] for value in flipped_ids)
            if (
                first["pair_id"] == second["pair_id"]
                and first["side"] != second["side"]
            ):
                matched_ids.update(flipped_ids)
                flipped_ids = []
                outcome = "match"
                pair = board["pairs"][first["pair_id"]]
                question_id = int(pair["question_id"])
                question_pair_ids = board["question_pairs"][str(question_id)]
                if all(
                    any(
                        card["id"] in matched_ids
                        for card in board["cards"]
                        if card["pair_id"] == completed_pair_id
                    )
                    for completed_pair_id in question_pair_ids
                ):
                    question = connection.execute(
                        """
                        SELECT q.* FROM quiz_questions q
                        JOIN quiz_attempt_questions aq ON aq.question_id = q.id
                        WHERE aq.attempt_id = ? AND q.id = ?
                        """,
                        (attempt_id, question_id),
                    ).fetchone()
                    quiz = connection.execute(
                        "SELECT * FROM quizzes WHERE id = ?",
                        (attempt["quiz_id"],),
                    ).fetchone()
                    now = _now()
                    _record_answer_locked(
                        connection,
                        attempt,
                        quiz,
                        question,
                        pair["answer_payload"],
                        now,
                    )
                    _advance_after_answer(connection, attempt, quiz, now)
            else:
                outcome = "miss"

        connection.execute(
            """
            UPDATE memory_match_states
            SET matched_card_ids_json = ?, flipped_card_ids_json = ?, moves = ?,
                last_outcome = ?, updated_at = ?
            WHERE attempt_id = ?
            """,
            (
                json.dumps(sorted(matched_ids)),
                json.dumps(flipped_ids),
                moves,
                outcome,
                _now(),
                attempt_id,
            ),
        )
    return get_memory_game_view(student_id, attempt_id)


def _advance_after_answer(
    connection: sqlite3.Connection,
    attempt: sqlite3.Row,
    quiz: sqlite3.Row,
    now: str,
) -> None:
    answered = connection.execute(
        "SELECT COUNT(*) FROM quiz_answers WHERE attempt_id = ?",
        (attempt["id"],),
    ).fetchone()[0]
    total = len(_attempt_question_ids(connection, int(attempt["id"])))
    if quiz["game_type"] == "dungeon_challenge":
        incorrect_count = int(
            connection.execute(
                """
                SELECT COUNT(*) FROM quiz_answers
                WHERE attempt_id = ? AND is_correct = 0
                  AND answer_json != 'null'
                """,
                (attempt["id"],),
            ).fetchone()[0]
        )
        if incorrect_count >= 3 and answered < total:
            unanswered = connection.execute(
                """
                SELECT aq.question_id FROM quiz_attempt_questions aq
                LEFT JOIN quiz_answers a
                  ON a.attempt_id = aq.attempt_id AND a.question_id = aq.question_id
                WHERE aq.attempt_id = ? AND a.id IS NULL
                """,
                (attempt["id"],),
            ).fetchall()
            connection.executemany(
                """
                INSERT INTO quiz_answers (
                    attempt_id, question_id, answer_json, is_correct,
                    points_awarded, response_ms, answered_at
                ) VALUES (?, ?, 'null', 0, 0, 0, ?)
                """,
                [(attempt["id"], row["question_id"], now) for row in unanswered],
            )
            _award_final_attempt(connection, attempt, quiz, "submitted", now)
            return
    if answered >= total:
        _award_final_attempt(connection, attempt, quiz, "submitted", now)
        return
    question_deadline = _parse_utc(attempt["deadline_at"])
    if quiz["seconds_per_question"]:
        question_deadline = min(
            _parse_utc(now) + timedelta(seconds=int(quiz["seconds_per_question"])),
            question_deadline,
        )
    connection.execute(
        """
        UPDATE quiz_attempts
        SET question_started_at = ?, question_deadline_at = ?
        WHERE id = ? AND status = 'active'
        """,
        (
            now,
            question_deadline.isoformat(timespec="seconds").replace("+00:00", "Z"),
            attempt["id"],
        ),
    )


def submit_answer(
    student_id: int,
    attempt_id: int,
    question_id: int,
    answer_payload: Any,
) -> dict[str, Any]:
    with database._write_connection() as connection:
        _require_account(connection, student_id, ("student",))
        attempt = connection.execute(
            """
            SELECT a.*, q.is_paused FROM quiz_attempts a
            JOIN quizzes q ON q.id = a.quiz_id
            WHERE a.id = ? AND a.user_id = ?
            """,
            (attempt_id, student_id),
        ).fetchone()
        if attempt is None:
            raise PermissionError("This attempt does not belong to your account.")
        prior = connection.execute(
            """
            SELECT is_correct, points_awarded FROM quiz_answers
            WHERE attempt_id = ? AND question_id = ?
            """,
            (attempt_id, question_id),
        ).fetchone()
        if prior is not None:
            return {
                "duplicate": True,
                "is_correct": bool(prior["is_correct"]),
                "points_awarded": int(prior["points_awarded"]),
            }
        if attempt["status"] != "active":
            raise ValueError("This attempt has already ended.")
        if attempt["is_paused"]:
            raise ValueError("This game is paused.")
        question = connection.execute(
            """
            SELECT q.*, aq.position FROM quiz_questions q
            JOIN quiz_attempt_questions aq ON aq.question_id = q.id
            WHERE aq.attempt_id = ? AND q.id = ?
            """,
            (attempt_id, question_id),
        ).fetchone()
        if question is None:
            raise PermissionError("This question is not part of your attempt.")
        next_question = connection.execute(
            """
            SELECT aq.question_id FROM quiz_attempt_questions aq
            LEFT JOIN quiz_answers a
              ON a.attempt_id = aq.attempt_id AND a.question_id = aq.question_id
            WHERE aq.attempt_id = ? AND a.id IS NULL
            ORDER BY aq.position LIMIT 1
            """,
            (attempt_id,),
        ).fetchone()
        if next_question is None or int(next_question["question_id"]) != question_id:
            raise PermissionError("Answer the current question only.")
        quiz = connection.execute(
            "SELECT * FROM quizzes WHERE id = ?", (attempt["quiz_id"],)
        ).fetchone()
        now = _now()
        if now >= attempt["deadline_at"]:
            _finish_expired_attempt(connection, attempt, quiz, now)
            return {"expired": True}
        if now >= attempt["question_deadline_at"]:
            _expire_current_question(connection, attempt, quiz, now)
            return {"timed_out": True}
        result = _record_answer_locked(
            connection, attempt, quiz, question, answer_payload, now
        )
        _advance_after_answer(connection, attempt, quiz, now)
        result["finished"] = connection.execute(
            "SELECT status != 'active' FROM quiz_attempts WHERE id = ?",
            (attempt_id,),
        ).fetchone()[0] == 1
        return result


def get_active_attempt(student_id: int, quiz_id: int) -> int | None:
    with database.closing(database.get_connection()) as connection:
        _quiz_member(connection, student_id, quiz_id)
        row = connection.execute(
            """
            SELECT id FROM quiz_attempts
            WHERE quiz_id = ? AND user_id = ? AND status = 'active'
            """,
            (quiz_id, student_id),
        ).fetchone()
        return int(row["id"]) if row else None


def _individual_leaderboard(
    connection: sqlite3.Connection, quiz_id: int
) -> list[dict[str, Any]]:
    best_scores = connection.execute(
        """
        SELECT user_id, MAX(score) AS best_score
        FROM quiz_attempts
        WHERE quiz_id = ? AND status IN ('submitted', 'expired')
        GROUP BY user_id
        """,
        (quiz_id,),
    ).fetchall()
    rows = []
    for best in best_scores:
        best_attempt = connection.execute(
            """
            SELECT MIN(elapsed_ms) AS elapsed_ms
            FROM quiz_attempts
            WHERE quiz_id = ? AND user_id = ? AND status IN ('submitted', 'expired')
              AND score = ?
            """,
            (quiz_id, best["user_id"], best["best_score"]),
        ).fetchone()
        user = connection.execute(
            "SELECT full_name FROM users WHERE id = ?", (best["user_id"],)
        ).fetchone()
        rows.append(
            {
                "user_id": int(best["user_id"]),
                "name": user["full_name"],
                "score": int(best["best_score"]),
                "elapsed_ms": int(best_attempt["elapsed_ms"] or 0),
            }
        )
    rows.sort(key=lambda row: (-row["score"], row["elapsed_ms"], row["name"].casefold()))
    for rank, row in enumerate(rows, 1):
        row["rank"] = rank
    return rows


def _team_leaderboard(
    connection: sqlite3.Connection, quiz_id: int
) -> list[dict[str, Any]]:
    rows = connection.execute(
        """
        SELECT t.id AS team_id, t.name,
               COALESCE((
                   SELECT SUM(ans.points_awarded)
                   FROM quiz_attempts a
                   JOIN quiz_answers ans ON ans.attempt_id = a.id
                   WHERE a.team_id = t.id
                     AND a.status IN ('active', 'submitted', 'expired')
               ), 0) AS score,
               COALESCE((
                   SELECT SUM(a.max_score)
                   FROM quiz_attempts a
                   WHERE a.team_id = t.id
                     AND a.status IN ('active', 'submitted', 'expired')
               ), 0) AS max_score,
               (
                   SELECT COUNT(*)
                   FROM quiz_attempts a
                   WHERE a.team_id = t.id
                     AND a.status IN ('submitted', 'expired')
               ) AS completed_attempts
        FROM quiz_teams t
        WHERE t.quiz_id = ?
        ORDER BY score DESC, t.name COLLATE NOCASE
        """,
        (quiz_id,),
    ).fetchall()
    result = []
    for rank, row in enumerate(rows, 1):
        member_names = connection.execute(
            """
            SELECT u.id, u.full_name FROM quiz_team_members tm
            JOIN users u ON u.id = tm.user_id
            WHERE tm.team_id = ? ORDER BY u.full_name COLLATE NOCASE
            """,
            (row["team_id"],),
        ).fetchall()
        result.append(
            {
                "team_id": int(row["team_id"]),
                "name": row["name"],
                "members": ", ".join(member["full_name"] for member in member_names),
                "member_user_ids": [int(member["id"]) for member in member_names],
                "score": int(row["score"]),
                "max_score": int(row["max_score"]),
                "completed_attempts": int(row["completed_attempts"]),
                "rank": rank,
            }
        )
    return result


def list_leaderboard(
    actor_id: int, quiz_id: int
) -> list[dict[str, Any]]:
    with database.closing(database.get_connection()) as connection:
        actor = _require_account(
            connection, actor_id, ("administrator", "teacher", "student")
        )
        quiz = connection.execute(
            "SELECT * FROM quizzes WHERE id = ?", (quiz_id,)
        ).fetchone()
        if quiz is None:
            raise LookupError("Quiz Battle does not exist.")
        if actor["role"] in {"teacher", "activity_organizer"}:
            _quiz_for_teacher(connection, actor_id, quiz_id)
        elif actor["role"] == "student":
            _quiz_member(connection, actor_id, quiz_id)
        if quiz["mode"] == "team":
            return _team_leaderboard(connection, quiz_id)
        return _individual_leaderboard(connection, quiz_id)


def get_attempt_result(student_id: int, attempt_id: int) -> dict[str, Any]:
    with database.closing(database.get_connection()) as connection:
        _require_account(connection, student_id, ("student",))
        attempt = connection.execute(
            """
            SELECT a.*, q.title, q.mode, q.feedback_mode, q.boss_health,
                   q.boss_current_health, q.boss_defeated_by, q.game_type,
                   q.game_difficulty,
                   (SELECT moves FROM memory_match_states m
                    WHERE m.attempt_id = a.id) AS memory_moves,
                   t.name AS team_name, r.xp_amount, r.gp_amount
            FROM quiz_attempts a JOIN quizzes q ON q.id = a.quiz_id
            LEFT JOIN quiz_teams t ON t.id = a.team_id
            LEFT JOIN quiz_reward_transactions r ON r.attempt_id = a.id
            WHERE a.id = ? AND a.user_id = ?
            """,
            (attempt_id, student_id),
        ).fetchone()
        if attempt is None:
            raise PermissionError("This attempt does not belong to your account.")
        if attempt["status"] not in _FINAL_ATTEMPT_STATUSES:
            raise ValueError("This attempt has not finished yet.")
        _quiz_member(connection, student_id, int(attempt["quiz_id"]))
        answers: list[dict[str, Any]] = []
        if attempt["feedback_mode"] != "none":
            rows = connection.execute(
                """
                SELECT a.*, q.prompt, q.question_type, q.options_json,
                       q.answer_key_json, q.explanation
                FROM quiz_answers a JOIN quiz_questions q ON q.id = a.question_id
                WHERE a.attempt_id = ? ORDER BY q.position
                """,
                (attempt_id,),
            ).fetchall()
            for row in rows:
                options = json.loads(row["options_json"])
                selected_value = json.loads(row["answer_json"])
                if selected_value is None:
                    selected_label = "Không trả lời"
                elif row["question_type"] == "matching":
                    left_by_id = {item["id"]: item["text"] for item in options["left"]}
                    right_by_id = {item["id"]: item["text"] for item in options["right"]}
                    selected_label = "\n".join(
                        f"{left_by_id.get(left, left)} → {right_by_id.get(right, right)}"
                        for left, right in selected_value.items()
                    )
                else:
                    choices = {item["id"]: item["text"] for item in options["choices"]}
                    values = selected_value if isinstance(selected_value, list) else [selected_value]
                    selected_label = ", ".join(choices.get(value, value) for value in values)
                answers.append(
                    {
                        "prompt": row["prompt"],
                        "is_correct": bool(row["is_correct"]),
                        "selected_answer": selected_label,
                        "points_awarded": int(row["points_awarded"]),
                        "response_ms": int(row["response_ms"]),
                        "explanation": row["explanation"],
                        "correct_answer": _format_correct_answer(row),
                    }
                )
        board = (
            _team_leaderboard(connection, int(attempt["quiz_id"]))
            if attempt["mode"] == "team"
            else _individual_leaderboard(connection, int(attempt["quiz_id"]))
        )
        rank_target = (
            next(
                (
                    row for row in board
                    if row["team_id"] == attempt["team_id"]
                ),
                None,
            )
            if attempt["mode"] == "team"
            else next((row for row in board if row["user_id"] == student_id), None)
        )
        badge_rows = connection.execute(
            "SELECT badge_key FROM quiz_badges WHERE attempt_id = ? AND user_id = ?",
            (attempt_id, student_id),
        ).fetchall()
        return {
            "attempt_id": int(attempt_id),
            "quiz_id": int(attempt["quiz_id"]),
            "title": attempt["title"],
            "game_type": attempt["game_type"],
            "game_difficulty": attempt["game_difficulty"],
            "mode": attempt["mode"],
            "team_name": attempt["team_name"],
            "status": attempt["status"],
            "score": int(attempt["score"]),
            "max_score": int(attempt["max_score"]),
            "correct_count": int(attempt["correct_count"]),
            "question_count": len(_attempt_question_ids(connection, attempt_id)),
            "accuracy_rate": (
                int(attempt["correct_count"])
                / max(1, len(_attempt_question_ids(connection, attempt_id)))
            ),
            "average_response_ms": connection.execute(
                """
                SELECT AVG(response_ms) FROM quiz_answers
                WHERE attempt_id = ? AND answer_json != 'null'
                """,
                (attempt_id,),
            ).fetchone()[0],
            "memory_moves": (
                int(attempt["memory_moves"])
                if attempt["memory_moves"] is not None
                else None
            ),
            "elapsed_ms": int(attempt["elapsed_ms"] or 0),
            "rank": rank_target["rank"] if rank_target else None,
            "leaderboard": board[:10],
            "boss_health": int(attempt["boss_health"]),
            "boss_current_health": int(attempt["boss_current_health"]),
            "boss_defeated": attempt["boss_health"] > 0
            and attempt["boss_current_health"] == 0,
            "player_health": (
                max(
                    0,
                    3
                    - int(
                        connection.execute(
                            """
                            SELECT COUNT(*) FROM quiz_answers
                            WHERE attempt_id = ? AND is_correct = 0
                              AND answer_json != 'null'
                            """,
                            (attempt_id,),
                        ).fetchone()[0]
                    ),
                )
                if attempt["game_type"] == "dungeon_challenge"
                else None
            ),
            "monster_health": (
                max(
                    0,
                    len(_attempt_question_ids(connection, attempt_id))
                    - int(attempt["correct_count"]),
                )
                if attempt["game_type"] == "dungeon_challenge"
                else None
            ),
            "dungeon_won": (
                attempt["game_type"] == "dungeon_challenge"
                and int(attempt["correct_count"])
                == len(_attempt_question_ids(connection, attempt_id))
            ),
            "dungeon_failed": (
                attempt["game_type"] == "dungeon_challenge"
                and int(attempt["correct_count"])
                < len(_attempt_question_ids(connection, attempt_id))
                and int(
                    connection.execute(
                        """
                        SELECT COUNT(*) FROM quiz_answers
                        WHERE attempt_id = ? AND is_correct = 0
                          AND answer_json != 'null'
                        """,
                        (attempt_id,),
                    ).fetchone()[0]
                )
                >= 3
            ),
            "xp_awarded": int(attempt["xp_amount"] or 0),
            "gp_awarded": int(attempt["gp_amount"] or 0),
            "badges": [row["badge_key"] for row in badge_rows],
            "answers": answers,
        }


def list_student_attempts(student_id: int) -> list[sqlite3.Row]:
    with database.closing(database.get_connection()) as connection:
        _require_account(connection, student_id, ("student",))
        return connection.execute(
            """
            SELECT a.id, a.quiz_id, a.status, a.score, a.max_score,
                   a.correct_count, a.started_at, a.finished_at, a.elapsed_ms,
                   (SELECT AVG(response_ms) FROM quiz_answers ans
                    WHERE ans.attempt_id = a.id AND ans.answer_json != 'null')
                       AS average_response_ms,
                   q.title, q.mode, q.game_type, q.question_count,
                   COALESCE(r.xp_amount, 0) AS xp_awarded,
                   COALESCE(r.gp_amount, 0) AS gp_awarded,
                   (SELECT COUNT(*) FROM quiz_badges b
                    WHERE b.attempt_id = a.id AND b.user_id = a.user_id) AS badge_count
            FROM quiz_attempts a JOIN quizzes q ON q.id = a.quiz_id
            LEFT JOIN quiz_reward_transactions r ON r.attempt_id = a.id
            WHERE a.user_id = ?
            ORDER BY a.started_at DESC, a.id DESC LIMIT 100
            """,
            (student_id,),
        ).fetchall()


def list_teacher_results(teacher_id: int, quiz_id: int) -> list[sqlite3.Row]:
    with database.closing(database.get_connection()) as connection:
        _quiz_for_teacher(connection, teacher_id, quiz_id)
        return connection.execute(
            """
            SELECT a.id, a.user_id, a.team_id, a.status, a.score, a.max_score,
                   a.correct_count, a.started_at, a.finished_at, a.elapsed_ms,
                   (SELECT AVG(response_ms) FROM quiz_answers ans
                    WHERE ans.attempt_id = a.id AND ans.answer_json != 'null')
                       AS average_response_ms,
                   (SELECT COUNT(*) FROM quiz_attempt_questions aq
                    WHERE aq.attempt_id = a.id) AS question_count,
                   u.full_name, t.name AS team_name,
                   COALESCE(r.xp_amount, 0) AS xp_awarded,
                   COALESCE(r.gp_amount, 0) AS gp_awarded
            FROM quiz_attempts a
            JOIN users u ON u.id = a.user_id
            LEFT JOIN quiz_teams t ON t.id = a.team_id
            LEFT JOIN quiz_reward_transactions r ON r.attempt_id = a.id
            WHERE a.quiz_id = ?
            ORDER BY a.started_at DESC, a.id DESC
            """,
            (quiz_id,),
        ).fetchall()


def list_teacher_question_stats(
    teacher_id: int, quiz_id: int
) -> list[sqlite3.Row]:
    with database.closing(database.get_connection()) as connection:
        _quiz_for_teacher(connection, teacher_id, quiz_id)
        return connection.execute(
            """
            SELECT q.id, q.position, q.prompt, q.points,
                   COUNT(a.id) AS answer_count,
                   COALESCE(SUM(a.is_correct), 0) AS correct_count,
                   COUNT(a.id) - COALESCE(SUM(a.is_correct), 0) AS incorrect_count
            FROM quiz_questions q
            LEFT JOIN quiz_attempt_questions aq ON aq.question_id = q.id
            LEFT JOIN quiz_answers a
              ON a.attempt_id = aq.attempt_id AND a.question_id = q.id
            WHERE q.quiz_id = ?
            GROUP BY q.id
            ORDER BY q.position
            """,
            (quiz_id,),
        ).fetchall()


def list_quiz_questions_for_admin(
    administrator_id: int, quiz_id: int
) -> list[sqlite3.Row]:
    with database.closing(database.get_connection()) as connection:
        _require_account(connection, administrator_id, ("administrator",))
        if connection.execute(
            "SELECT 1 FROM quizzes WHERE id = ?", (quiz_id,)
        ).fetchone() is None:
            raise LookupError("Quiz Battle does not exist.")
        return connection.execute(
            "SELECT * FROM quiz_questions WHERE quiz_id = ? ORDER BY position",
            (quiz_id,),
        ).fetchall()


def list_admin_quizzes(administrator_id: int) -> list[sqlite3.Row]:
    with database.closing(database.get_connection()) as connection:
        _require_account(connection, administrator_id, ("administrator",))
        return connection.execute(
            """
            SELECT             q.id, q.title, q.mode, q.game_type, q.game_difficulty,
            q.question_difficulty,
                   q.delivery_mode, q.status, q.join_code,
                   q.starts_at, q.closes_at, q.teacher_id,
                   u.full_name AS teacher_name, u.role AS owner_role,
                   (SELECT COUNT(*) FROM quiz_questions qq
                    WHERE qq.quiz_id = q.id) AS question_count,
                   (SELECT COUNT(*) FROM quiz_attempts a
                    WHERE a.quiz_id = q.id) AS attempt_count,
                   (SELECT AVG(score * 1.0 / NULLIF(max_score, 0))
                    FROM quiz_attempts a
                    WHERE a.quiz_id = q.id AND a.status IN ('submitted', 'expired'))
                    AS average_score_rate
            FROM quizzes q JOIN users u ON u.id = q.teacher_id
            ORDER BY q.created_at DESC
            """
        ).fetchall()


def _moderate_quiz_locked(
    connection: sqlite3.Connection,
    administrator_id: int,
    quiz_id: int,
    status: str,
) -> None:
    if status not in {"closed", "moderated"}:
        raise ValueError("Select a valid moderation status.")
    cursor = connection.execute(
        "UPDATE quizzes SET status = ?, updated_at = ? WHERE id = ?",
        (status, _now(), quiz_id),
    )
    if cursor.rowcount != 1:
        raise LookupError("Quiz Battle does not exist.")
    _expire_active_attempts(connection, quiz_id)


def admin_set_quiz_status(
    administrator_id: int, quiz_id: int, status: str
) -> None:
    with database._write_connection() as connection:
        _require_account(connection, administrator_id, ("administrator",))
        _moderate_quiz_locked(connection, administrator_id, quiz_id, status)


def report_content(
    reporter_id: int,
    quiz_id: int,
    question_id: int | None,
    reason: str,
) -> int:
    reason = _text(reason, "Report reason", 1000, required=True)
    with database._write_connection() as connection:
        actor = _require_account(
            connection, reporter_id, ("student", "teacher", "activity_organizer")
        )
        quiz = connection.execute(
            "SELECT id, teacher_id FROM quizzes WHERE id = ?", (quiz_id,)
        ).fetchone()
        if quiz is None:
            raise LookupError("Quiz Battle does not exist.")
        if actor["role"] == "student":
            _quiz_member(connection, reporter_id, quiz_id)
        if question_id is not None and connection.execute(
            "SELECT 1 FROM quiz_questions WHERE id = ? AND quiz_id = ?",
            (question_id, quiz_id),
        ).fetchone() is None:
            raise LookupError("Question does not belong to this quiz.")
        cursor = connection.execute(
            """
            INSERT INTO quiz_content_reports (quiz_id, question_id, reporter_id, reason)
            VALUES (?, ?, ?, ?)
            """,
            (quiz_id, question_id, reporter_id, reason),
        )
        return int(cursor.lastrowid)


def list_content_reports(administrator_id: int) -> list[sqlite3.Row]:
    with database.closing(database.get_connection()) as connection:
        _require_account(connection, administrator_id, ("administrator",))
        return connection.execute(
            """
            SELECT r.*, q.title AS quiz_title, qq.prompt AS question_prompt,
                   reporter.full_name AS reporter_name
            FROM quiz_content_reports r
            JOIN quizzes q ON q.id = r.quiz_id
            LEFT JOIN quiz_questions qq ON qq.id = r.question_id
            JOIN users reporter ON reporter.id = r.reporter_id
            ORDER BY CASE r.status WHEN 'open' THEN 0 ELSE 1 END, r.created_at DESC
            """
        ).fetchall()


def review_content_report(
    administrator_id: int,
    report_id: int,
    action: str,
    review_note: str,
) -> None:
    if action not in {"reviewed", "dismissed", "moderated"}:
        raise ValueError("Select a valid report action.")
    review_note = _text(review_note, "Review note", 2000)
    with database._write_connection() as connection:
        _require_account(connection, administrator_id, ("administrator",))
        report = connection.execute(
            "SELECT id, quiz_id FROM quiz_content_reports WHERE id = ?",
            (report_id,),
        ).fetchone()
        if report is None:
            raise LookupError("Content report does not exist.")
        connection.execute(
            """
            UPDATE quiz_content_reports
            SET status = ?, review_note = ?, reviewed_by = ?, reviewed_at = ?
            WHERE id = ?
            """,
            (action, review_note, administrator_id, _now(), report_id),
        )
        if action == "moderated":
            _moderate_quiz_locked(
                connection, administrator_id, int(report["quiz_id"]), "moderated"
            )
