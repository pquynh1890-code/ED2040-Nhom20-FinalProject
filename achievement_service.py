from __future__ import annotations

import sqlite3
from typing import Any

import database


_ACHIEVEMENTS = {
    "quest_first": (
        "Bước chân tiên phong",
        "Hoàn thành nhiệm vụ đầu tiên.",
        "quest",
    ),
    "quest_10": (
        "Nhà chinh phục nhiệm vụ",
        "Hoàn thành 10 nhiệm vụ.",
        "quest",
    ),
    "quest_50": (
        "Huyền thoại nhiệm vụ",
        "Hoàn thành 50 nhiệm vụ.",
        "quest",
    ),
    "game_first": (
        "Nhập cuộc",
        "Hoàn thành lượt chơi đầu tiên.",
        "game",
    ),
    "game_10": (
        "Tay chơi bền bỉ",
        "Hoàn thành 10 lượt chơi.",
        "game",
    ),
    "game_50": (
        "Bậc thầy đấu trường",
        "Hoàn thành 50 lượt chơi.",
        "game",
    ),
    "perfect_score": (
        "Tri thức hoàn hảo",
        "Hoàn thành một lượt chơi với toàn bộ câu trả lời chính xác.",
        "special",
    ),
    "dungeon_cleared": (
        "Kẻ chinh phục hầm ngục",
        "Đánh bại quái vật trong Dungeon Challenge.",
        "special",
    ),
    "boss_slayer": (
        "Thợ săn Boss",
        "Đánh bại Boss trong Quiz Battle.",
        "special",
    ),
    "kindness_first": (
        "Mầm tử tế",
        "Hoàn thành hoạt động cộng đồng đầu tiên.",
        "special",
    ),
    "kindness_10": (
        "Người gieo điều tốt",
        "Hoàn thành 10 hoạt động cộng đồng.",
        "special",
    ),
}


def initialize_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS player_achievements (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            achievement_key TEXT NOT NULL,
            awarded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (user_id, achievement_key)
        );
        CREATE INDEX IF NOT EXISTS idx_player_achievements_user
            ON player_achievements(user_id, awarded_at DESC);
        """
    )


def evaluate_player_achievements(
    connection: sqlite3.Connection, user_id: int
) -> list[str]:
    database._require_account(connection, user_id, ("student",))
    quest_count = int(
        connection.execute(
            "SELECT COUNT(*) FROM reward_transactions WHERE user_id = ?",
            (user_id,),
        ).fetchone()[0]
    )
    game_count = int(
        connection.execute(
            """
            SELECT COUNT(*) FROM quiz_attempts
            WHERE user_id = ? AND status IN ('submitted', 'expired')
            """,
            (user_id,),
        ).fetchone()[0]
    )
    kindness_count = int(
        connection.execute(
            """
            SELECT COUNT(*) FROM kindness_activity_registrations
            WHERE student_id = ? AND completion_status = 'completed'
            """,
            (user_id,),
        ).fetchone()[0]
    )
    special_badges = {
        row["badge_key"]
        for row in connection.execute(
            "SELECT DISTINCT badge_key FROM quiz_badges WHERE user_id = ?",
            (user_id,),
        )
    }
    eligible: set[str] = set()
    if quest_count >= 1:
        eligible.add("quest_first")
    if quest_count >= 10:
        eligible.add("quest_10")
    if quest_count >= 50:
        eligible.add("quest_50")
    if game_count >= 1:
        eligible.add("game_first")
    if game_count >= 10:
        eligible.add("game_10")
    if game_count >= 50:
        eligible.add("game_50")
    if kindness_count >= 1:
        eligible.add("kindness_first")
    if kindness_count >= 10:
        eligible.add("kindness_10")
    if "perfect" in special_badges:
        eligible.add("perfect_score")
    if "dungeon_cleared" in special_badges:
        eligible.add("dungeon_cleared")
    if "boss_slayer" in special_badges:
        eligible.add("boss_slayer")

    awarded: list[str] = []
    for key in sorted(eligible):
        cursor = connection.execute(
            """
            INSERT OR IGNORE INTO player_achievements (user_id, achievement_key)
            VALUES (?, ?)
            """,
            (user_id, key),
        )
        if cursor.rowcount:
            awarded.append(key)
    return awarded


def _achievement_rows(
    connection: sqlite3.Connection, user_id: int
) -> list[dict[str, Any]]:
    rows = connection.execute(
        """
        SELECT achievement_key, awarded_at
        FROM player_achievements
        WHERE user_id = ?
        ORDER BY awarded_at DESC, achievement_key
        """,
        (user_id,),
    ).fetchall()
    return [
        {
            "achievement_key": row["achievement_key"],
            "name": _ACHIEVEMENTS.get(
                row["achievement_key"],
                (row["achievement_key"], "Thành tích đã đạt.", "special"),
            )[0],
            "description": _ACHIEVEMENTS.get(
                row["achievement_key"],
                (row["achievement_key"], "Thành tích đã đạt.", "special"),
            )[1],
            "category": _ACHIEVEMENTS.get(
                row["achievement_key"],
                (row["achievement_key"], "Thành tích đã đạt.", "special"),
            )[2],
            "awarded_at": row["awarded_at"],
        }
        for row in rows
    ]


def list_player_achievements(student_id: int) -> list[dict[str, Any]]:
    with database._write_connection() as connection:
        database._require_account(connection, student_id, ("student",))
        evaluate_player_achievements(connection, student_id)
        return _achievement_rows(connection, student_id)


def list_class_achievement_summary(
    teacher_id: int, class_id: int
) -> list[dict[str, Any]]:
    with database._write_connection() as connection:
        database._require_account(connection, teacher_id, ("teacher",))
        classroom = connection.execute(
            "SELECT id FROM classes WHERE id = ? AND teacher_id = ?",
            (class_id, teacher_id),
        ).fetchone()
        if classroom is None:
            raise PermissionError("Teachers can only view their own classes.")
        members = connection.execute(
            """
            SELECT u.id, u.full_name
            FROM class_members cm
            JOIN users u ON u.id = cm.user_id
            WHERE cm.class_id = ?
            ORDER BY u.full_name COLLATE NOCASE, u.id
            """,
            (class_id,),
        ).fetchall()
        for member in members:
            evaluate_player_achievements(connection, int(member["id"]))
        return [
            {
                "student_id": int(member["id"]),
                "student_name": member["full_name"],
                "achievements": _achievement_rows(connection, int(member["id"])),
            }
            for member in members
        ]
