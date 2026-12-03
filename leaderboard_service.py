from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
import sqlite3
from typing import Any

import database


_METRICS = {"xp", "gp", "quests", "games", "achievements"}
_PERIODS = {"all", "week", "month", "custom"}
_EVENT_METRICS = {"xp", "gp", "quests"}
_TITLES = {
    1: "Quán quân",
    2: "Á quân",
    3: "Hạng ba",
}


@dataclass(frozen=True)
class _PeriodWindow:
    kind: str
    key: str
    label: str
    start: date | None
    end_exclusive: date | None


def initialize_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS leaderboard_rank_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            scope_key TEXT NOT NULL,
            metric TEXT NOT NULL,
            period_key TEXT NOT NULL,
            rank INTEGER NOT NULL CHECK (rank > 0),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_leaderboard_rank_history_user
            ON leaderboard_rank_history(user_id, scope_key, metric, period_key, id DESC);
        CREATE TABLE IF NOT EXISTS leaderboard_awards (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scope_key TEXT NOT NULL,
            metric TEXT NOT NULL,
            period_key TEXT NOT NULL,
            period_label TEXT NOT NULL,
            period_start TEXT NOT NULL,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            rank INTEGER NOT NULL CHECK (rank BETWEEN 1 AND 3),
            title TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (scope_key, metric, period_key, user_id)
        );
        CREATE INDEX IF NOT EXISTS idx_leaderboard_awards_scope
            ON leaderboard_awards(scope_key, metric, period_start DESC, rank);
        """
    )


def _period_window(
    period: str,
    start_date: date | None = None,
    end_date: date | None = None,
    today: date | None = None,
) -> _PeriodWindow:
    if period not in _PERIODS:
        raise ValueError("Unsupported leaderboard period.")
    current_day = today or date.today()
    if period == "all":
        return _PeriodWindow(period, "all", "Toàn thời gian", None, None)
    if period == "week":
        start = current_day - timedelta(days=current_day.weekday())
        end = start + timedelta(days=7)
        iso_year, iso_week, _ = start.isocalendar()
        key = f"week:{iso_year}-W{iso_week:02d}"
        return _PeriodWindow(
            period, key, f"Tuần {iso_year}-W{iso_week:02d}", start, end
        )
    if period == "month":
        start = current_day.replace(day=1)
        end = (
            start.replace(year=start.year + 1, month=1)
            if start.month == 12
            else start.replace(month=start.month + 1)
        )
        key = f"month:{start:%Y-%m}"
        return _PeriodWindow(period, key, f"Tháng {start:%m/%Y}", start, end)

    if not isinstance(start_date, date) or not isinstance(end_date, date):
        raise ValueError("Choose both the start and end date for the selected period.")
    if start_date > end_date:
        raise ValueError("The start date must be on or before the end date.")
    key = f"custom:{start_date.isoformat()}:{end_date.isoformat()}"
    return _PeriodWindow(
        period,
        key,
        f"{start_date:%d/%m/%Y} – {end_date:%d/%m/%Y}",
        start_date,
        end_date + timedelta(days=1),
    )


def _previous_period(window: _PeriodWindow) -> _PeriodWindow:
    if window.kind == "week":
        assert window.start is not None
        start = window.start - timedelta(days=7)
        end = window.start
        iso_year, iso_week, _ = start.isocalendar()
        return _PeriodWindow(
            "custom",
            f"week:{iso_year}-W{iso_week:02d}",
            f"Tuần {iso_year}-W{iso_week:02d}",
            start,
            end,
        )
    if window.kind == "month":
        assert window.start is not None
        last_day = window.start - timedelta(days=1)
        start = last_day.replace(day=1)
        return _PeriodWindow(
            "custom",
            f"month:{start:%Y-%m}",
            f"Tháng {start:%m/%Y}",
            start,
            window.start,
        )
    raise ValueError("Previous awards are only available for weekly and monthly boards.")


def _scope_key(scope: str, scope_id: int | None) -> str:
    if scope == "global":
        return "global"
    if scope_id is None:
        raise ValueError("Choose a class or event for this leaderboard.")
    return f"{scope}:{scope_id}"


def _resolve_scope(
    connection: sqlite3.Connection,
    actor_id: int,
    actor_role: str,
    scope: str,
    class_id: int | None,
    event_id: int | None,
) -> tuple[str, int | None, str]:
    if scope == "global":
        if actor_role not in {"administrator", "student"}:
            raise PermissionError("This role can only view assigned classes or events.")
        return scope, None, "Toàn hệ thống"

    if scope == "class":
        if class_id is None:
            raise ValueError("Choose a class to view its leaderboard.")
        classroom = connection.execute(
            "SELECT id, name, teacher_id FROM classes WHERE id = ?",
            (class_id,),
        ).fetchone()
        if classroom is None:
            raise LookupError("Class does not exist.")
        if actor_role == "teacher" and int(classroom["teacher_id"] or 0) != actor_id:
            raise PermissionError("Teachers can only view their own classes.")
        if actor_role == "student":
            membership = connection.execute(
                "SELECT 1 FROM class_members WHERE class_id = ? AND user_id = ?",
                (class_id, actor_id),
            ).fetchone()
            if membership is None:
                raise PermissionError("Students can only view classes they have joined.")
        elif actor_role not in {"administrator", "teacher"}:
            raise PermissionError("This role cannot view class leaderboards.")
        return scope, class_id, str(classroom["name"])

    if scope == "event":
        if event_id is None:
            raise ValueError("Choose an event to view its leaderboard.")
        event = connection.execute(
            "SELECT id, title, organizer_id FROM events WHERE id = ?",
            (event_id,),
        ).fetchone()
        if event is None:
            raise LookupError("Event does not exist.")
        if actor_role == "activity_organizer":
            if int(event["organizer_id"]) != actor_id:
                raise PermissionError("Organizers can only view their own events.")
        elif actor_role != "administrator":
            raise PermissionError("Only event organizers and administrators can view it.")
        return scope, event_id, str(event["title"])

    raise ValueError("Unsupported leaderboard scope.")


def _time_clause(
    column: str, window: _PeriodWindow
) -> tuple[str, tuple[str, ...]]:
    if window.start is None or window.end_exclusive is None:
        return "", ()
    return (
        f" AND date({column}) >= date(?) AND date({column}) < date(?)",
        (window.start.isoformat(), window.end_exclusive.isoformat()),
    )


def _student_rows(
    connection: sqlite3.Connection, scope: str, scope_id: int | None
) -> list[sqlite3.Row]:
    conditions = [
        "u.role = 'student'",
        "u.is_active = 1",
        "u.approval_status = 'approved'",
    ]
    parameters: list[Any] = []
    if scope == "class":
        conditions.append(
            "EXISTS (SELECT 1 FROM class_members cm "
            "WHERE cm.user_id = u.id AND cm.class_id = ?)"
        )
        parameters.append(scope_id)
    elif scope == "event":
        conditions.append(
            "EXISTS (SELECT 1 FROM event_members em "
            "WHERE em.user_id = u.id AND em.event_id = ?)"
        )
        parameters.append(scope_id)
    class_name_parameters: list[Any] = []
    if scope == "event":
        class_names_expression = "'' AS class_names"
    elif scope == "class":
        class_names_expression = (
            "(SELECT c.name FROM classes c WHERE c.id = ?) AS class_names"
        )
        class_name_parameters.append(scope_id)
    else:
        class_names_expression = """
        (SELECT GROUP_CONCAT(c.name, ', ')
         FROM class_members cm
         JOIN classes c ON c.id = cm.class_id
         WHERE cm.user_id = u.id) AS class_names
        """
    return connection.execute(
        f"""
        SELECT u.id, u.full_name,
               COALESCE(p.level, 1) AS level,
               COALESCE(p.total_xp, 0) AS current_xp,
               COALESCE(p.total_gp, 0) AS current_gp,
               {class_names_expression}
        FROM users u
        LEFT JOIN player_profiles p ON p.user_id = u.id
        WHERE {' AND '.join(conditions)}
        ORDER BY u.full_name COLLATE NOCASE, u.id
        """,
        (*class_name_parameters, *parameters),
    ).fetchall()


def _quest_stats(
    connection: sqlite3.Connection,
    scope: str,
    scope_id: int | None,
    window: _PeriodWindow,
) -> dict[int, dict[str, int]]:
    time_filter, time_params = _time_clause("rt.created_at", window)
    scope_filter = ""
    scope_params: tuple[Any, ...] = ()
    if scope == "class":
        scope_filter = """
          AND (
              EXISTS (
                  SELECT 1 FROM quest_classes qc
                  WHERE qc.quest_id = q.id AND qc.class_id = ?
              )
              OR EXISTS (
                  SELECT 1 FROM quest_submissions qs
                  JOIN quest_teams qt ON qt.id = qs.team_id
                  WHERE qs.id = rt.submission_id AND qt.class_id = ?
              )
          )
        """
        scope_params = (scope_id, scope_id)
    elif scope == "event":
        scope_filter = """
          AND (
              q.event_id = ?
              OR EXISTS (
                  SELECT 1 FROM quest_submissions qs
                  JOIN quest_teams qt ON qt.id = qs.team_id
                  WHERE qs.id = rt.submission_id AND qt.event_id = ?
              )
          )
        """
        scope_params = (scope_id, scope_id)
    rows = connection.execute(
        f"""
        SELECT rt.user_id,
               COUNT(*) AS completed_quests,
               COALESCE(SUM(rt.xp_amount), 0) AS xp_earned,
               COALESCE(SUM(rt.gp_amount), 0) AS gp_earned
        FROM reward_transactions rt
        JOIN quest_submissions s ON s.id = rt.submission_id
        JOIN quests q ON q.id = s.quest_id
        WHERE 1 = 1 {time_filter} {scope_filter}
        GROUP BY rt.user_id
        """,
        (*time_params, *scope_params),
    ).fetchall()
    return {
        int(row["user_id"]): {
            "completed_quests": int(row["completed_quests"]),
            "xp_earned": int(row["xp_earned"]),
            "gp_earned": int(row["gp_earned"]),
        }
        for row in rows
    }


def _game_stats(
    connection: sqlite3.Connection,
    scope: str,
    scope_id: int | None,
    window: _PeriodWindow,
) -> dict[int, dict[str, float | int]]:
    if scope == "event":
        return {}
    time_filter, time_params = _time_clause("a.finished_at", window)
    scope_filter = ""
    scope_params: tuple[Any, ...] = ()
    if scope == "class":
        scope_filter = """
          AND EXISTS (
              SELECT 1 FROM quiz_classes qc
              WHERE qc.quiz_id = q.id AND qc.class_id = ?
          )
        """
        scope_params = (scope_id,)
    rows = connection.execute(
        f"""
        SELECT a.user_id,
               COUNT(*) AS games_played,
               COALESCE(SUM(a.score), 0) AS game_score,
               AVG(a.score) AS average_game_score,
               COALESCE(SUM(COALESCE(r.xp_amount, 0)), 0) AS xp_earned,
               COALESCE(SUM(COALESCE(r.gp_amount, 0)), 0) AS gp_earned
        FROM quiz_attempts a
        JOIN quizzes q ON q.id = a.quiz_id
        LEFT JOIN quiz_reward_transactions r ON r.attempt_id = a.id
        WHERE a.status IN ('submitted', 'expired') {time_filter} {scope_filter}
        GROUP BY a.user_id
        """,
        (*time_params, *scope_params),
    ).fetchall()
    return {
        int(row["user_id"]): {
            "games_played": int(row["games_played"]),
            "game_score": int(row["game_score"]),
            "average_game_score": float(row["average_game_score"] or 0),
            "xp_earned": int(row["xp_earned"]),
            "gp_earned": int(row["gp_earned"]),
        }
        for row in rows
    }


def _achievement_stats(
    connection: sqlite3.Connection, window: _PeriodWindow
) -> dict[int, int]:
    time_filter, params = _time_clause("awarded_at", window)
    rows = connection.execute(
        f"""
        SELECT user_id, COUNT(*) AS achievement_count
        FROM player_achievements
        WHERE 1 = 1 {time_filter}
        GROUP BY user_id
        """,
        params,
    ).fetchall()
    return {
        int(row["user_id"]): int(row["achievement_count"])
        for row in rows
    }


def _gp_spend_stats(
    connection: sqlite3.Connection, window: _PeriodWindow
) -> dict[int, int]:
    if window.start is None or window.end_exclusive is None:
        return {}
    rows = connection.execute(
        """
        SELECT user_id, SUM(cost_gp) AS spent_gp
        FROM (
            SELECT user_id, cost_gp, purchased_at AS spent_at
            FROM store_purchases
            UNION ALL
            SELECT user_id, cost_gp, created_at AS spent_at
            FROM character_item_history
            WHERE action = 'purchase'
        ) purchases
        WHERE date(spent_at) >= date(?) AND date(spent_at) < date(?)
        GROUP BY user_id
        """,
        (window.start.isoformat(), window.end_exclusive.isoformat()),
    ).fetchall()
    return {int(row["user_id"]): int(row["spent_gp"]) for row in rows}


def _rank_rows(
    connection: sqlite3.Connection,
    scope: str,
    scope_id: int | None,
    metric: str,
    window: _PeriodWindow,
) -> list[dict[str, Any]]:
    students = _student_rows(connection, scope, scope_id)
    quest_stats = _quest_stats(connection, scope, scope_id, window)
    game_stats = _game_stats(connection, scope, scope_id, window)
    achievement_stats = (
        _achievement_stats(connection, window)
        if scope != "event"
        else {}
    )
    spent_stats = (
        _gp_spend_stats(connection, window)
        if scope != "event"
        else {}
    )
    result: list[dict[str, Any]] = []
    all_time = window.kind == "all"
    for student in students:
        user_id = int(student["id"])
        quest = quest_stats.get(user_id, {})
        game = game_stats.get(user_id, {})
        achievements = achievement_stats.get(user_id, 0)
        if scope == "event":
            xp_score = int(quest.get("xp_earned", 0))
            gp_score = int(quest.get("gp_earned", 0))
        elif all_time:
            xp_score = int(student["current_xp"])
            gp_score = int(student["current_gp"])
        else:
            xp_score = int(quest.get("xp_earned", 0)) + int(
                game.get("xp_earned", 0)
            )
            gp_score = (
                int(quest.get("gp_earned", 0))
                + int(game.get("gp_earned", 0))
                - spent_stats.get(user_id, 0)
            )
        completed_quests = int(quest.get("completed_quests", 0))
        games_played = int(game.get("games_played", 0))
        game_score = int(game.get("game_score", 0))
        achievement_count = int(achievements)
        scores = {
            "xp": xp_score,
            "gp": gp_score,
            "quests": completed_quests,
            "games": game_score,
            "achievements": achievement_count,
        }
        result.append(
            {
                "user_id": user_id,
                "name": str(student["full_name"]),
                "class_names": str(student["class_names"] or ""),
                "level": None if scope == "event" else int(student["level"]),
                "current_xp": (
                    None if scope == "event" else int(student["current_xp"])
                ),
                "current_gp": (
                    None if scope == "event" else int(student["current_gp"])
                ),
                "xp_score": xp_score,
                "gp_score": gp_score,
                "completed_quests": completed_quests,
                "games_played": games_played,
                "game_score": game_score,
                "average_game_score": float(game.get("average_game_score", 0)),
                "achievement_count": achievement_count,
                "score": scores[metric],
            }
        )
    result.sort(
        key=lambda row: (
            -float(row["score"]),
            -int(row["current_xp"] or 0),
            str(row["name"]).casefold(),
            int(row["user_id"]),
        )
    )
    for rank, row in enumerate(result, start=1):
        row["rank"] = rank
    return result


def _materialize_previous_awards(
    connection: sqlite3.Connection,
    scope_key: str,
    scope: str,
    scope_id: int | None,
    metric: str,
    period: str,
    window: _PeriodWindow,
) -> None:
    if period not in {"week", "month"}:
        return
    previous = _previous_period(window)
    winners = _rank_rows(connection, scope, scope_id, metric, previous)
    suffix = "tuần" if period == "week" else "tháng"
    for row in winners[:3]:
        rank = int(row["rank"])
        connection.execute(
            """
            INSERT OR IGNORE INTO leaderboard_awards (
                scope_key, metric, period_key, period_label, period_start,
                user_id, rank, title
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                scope_key,
                metric,
                previous.key,
                previous.label,
                previous.start.isoformat() if previous.start else "",
                row["user_id"],
                rank,
                f"{_TITLES[rank]} {suffix}",
            ),
        )


def _list_awards(
    connection: sqlite3.Connection, scope_key: str, metric: str
) -> list[dict[str, Any]]:
    rows = connection.execute(
        """
        SELECT a.user_id, u.full_name AS name, a.rank, a.title,
               a.period_label, a.created_at
        FROM leaderboard_awards a
        JOIN users u ON u.id = a.user_id
        WHERE a.scope_key = ? AND a.metric = ?
        ORDER BY a.period_start DESC, a.rank, a.user_id
        LIMIT 30
        """,
        (scope_key, metric),
    ).fetchall()
    return [
        {
            "user_id": int(row["user_id"]),
            "name": str(row["name"]),
            "rank": int(row["rank"]),
            "title": str(row["title"]),
            "period_label": str(row["period_label"]),
            "created_at": str(row["created_at"]),
        }
        for row in rows
    ]


def _record_viewer_rank(
    connection: sqlite3.Connection,
    user_id: int,
    scope_key: str,
    metric: str,
    period_key: str,
    rank: int,
) -> dict[str, int] | None:
    previous = connection.execute(
        """
        SELECT rank FROM leaderboard_rank_history
        WHERE user_id = ? AND scope_key = ? AND metric = ? AND period_key = ?
        ORDER BY id DESC LIMIT 1
        """,
        (user_id, scope_key, metric, period_key),
    ).fetchone()
    previous_rank = int(previous["rank"]) if previous is not None else None
    if previous_rank == rank:
        return None
    connection.execute(
        """
        INSERT INTO leaderboard_rank_history (
            user_id, scope_key, metric, period_key, rank
        ) VALUES (?, ?, ?, ?, ?)
        """,
        (user_id, scope_key, metric, period_key, rank),
    )
    if previous_rank is not None and rank < previous_rank:
        return {"previous_rank": previous_rank, "rank": rank}
    return None


def _list_rank_history(
    connection: sqlite3.Connection,
    user_id: int,
    scope_key: str,
    metric: str,
    period_key: str,
) -> list[dict[str, Any]]:
    rows = connection.execute(
        """
        SELECT rank, created_at FROM leaderboard_rank_history
        WHERE user_id = ? AND scope_key = ? AND metric = ? AND period_key = ?
        ORDER BY id DESC LIMIT 10
        """,
        (user_id, scope_key, metric, period_key),
    ).fetchall()
    return [
        {"rank": int(row["rank"]), "created_at": str(row["created_at"])}
        for row in rows
    ]


def get_leaderboard(
    actor_id: int,
    metric: str = "xp",
    period: str = "all",
    scope: str = "global",
    class_id: int | None = None,
    event_id: int | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> dict[str, Any]:
    if metric not in _METRICS:
        raise ValueError("Unsupported leaderboard metric.")
    window = _period_window(period, start_date, end_date)
    with database._write_connection() as connection:
        actor = database._require_account(
            connection,
            actor_id,
            ("administrator", "teacher", "activity_organizer", "student"),
        )
        actual_scope, scope_id, scope_label = _resolve_scope(
            connection, actor_id, str(actor["role"]), scope, class_id, event_id
        )
        if actual_scope == "event" and metric not in _EVENT_METRICS:
            raise ValueError("Event leaderboards support XP, GP, or completed quests.")
        board_key = _scope_key(actual_scope, scope_id)
        rows = _rank_rows(connection, actual_scope, scope_id, metric, window)
        _materialize_previous_awards(
            connection,
            board_key,
            actual_scope,
            scope_id,
            metric,
            period,
            window,
        )
        rank_change = None
        rank_history: list[dict[str, Any]] = []
        if actor["role"] == "student":
            own_rank = next(
                (
                    int(row["rank"])
                    for row in rows
                    if int(row["user_id"]) == actor_id
                ),
                None,
            )
            if own_rank is not None:
                rank_change = _record_viewer_rank(
                    connection,
                    actor_id,
                    board_key,
                    metric,
                    window.key,
                    own_rank,
                )
                rank_history = _list_rank_history(
                    connection, actor_id, board_key, metric, window.key
                )
        awards = _list_awards(connection, board_key, metric)
    return {
        "rows": rows,
        "metric": metric,
        "period": period,
        "period_key": window.key,
        "period_label": window.label,
        "scope": actual_scope,
        "scope_id": scope_id,
        "scope_key": board_key,
        "scope_label": scope_label,
        "rank_change": rank_change,
        "rank_history": rank_history,
        "awards": awards,
    }


def get_student_profile(
    actor_id: int,
    student_id: int,
    scope: str,
    class_id: int | None = None,
    event_id: int | None = None,
) -> dict[str, Any]:
    with database.closing(database.get_connection()) as connection:
        actor = database._require_account(
            connection,
            actor_id,
            ("administrator", "teacher", "activity_organizer", "student"),
        )
        actual_scope, scope_id, _ = _resolve_scope(
            connection, actor_id, str(actor["role"]), scope, class_id, event_id
        )
        student = next(
            (
                row
                for row in _student_rows(connection, actual_scope, scope_id)
                if int(row["id"]) == student_id
            ),
            None,
        )
        if student is None:
            raise PermissionError("This student is outside the visible leaderboard.")
        if actual_scope == "event":
            event_quest_stats = _quest_stats(
                connection,
                actual_scope,
                scope_id,
                _PeriodWindow("all", "all", "Toàn thời gian", None, None),
            ).get(student_id, {})
            return {
                "user_id": student_id,
                "name": str(student["full_name"]),
                "class_names": "",
                "event_xp_earned": int(event_quest_stats.get("xp_earned", 0)),
                "event_gp_earned": int(event_quest_stats.get("gp_earned", 0)),
                "completed_quests": int(
                    event_quest_stats.get("completed_quests", 0)
                ),
                "achievements": [],
            }
        profile = connection.execute(
            """
            SELECT COALESCE(level, 1) AS level,
                   COALESCE(total_xp, 0) AS total_xp,
                   COALESCE(total_gp, 0) AS total_gp
            FROM player_profiles WHERE user_id = ?
            """,
            (student_id,),
        ).fetchone()
        quest_count = int(
            connection.execute(
                "SELECT COUNT(*) FROM reward_transactions WHERE user_id = ?",
                (student_id,),
            ).fetchone()[0]
        )
        game_stats = connection.execute(
            """
            SELECT COUNT(*) AS games_played, AVG(score) AS average_score
            FROM quiz_attempts
            WHERE user_id = ? AND status IN ('submitted', 'expired')
            """,
            (student_id,),
        ).fetchone()
        badges = connection.execute(
            """
            SELECT achievement_key, awarded_at
            FROM player_achievements
            WHERE user_id = ?
            ORDER BY awarded_at DESC, achievement_key
            """,
            (student_id,),
        ).fetchall()
        profile_level = int(profile["level"]) if profile else 1
        profile_xp = int(profile["total_xp"]) if profile else 0
        profile_gp = int(profile["total_gp"]) if profile else 0
        return {
            "user_id": student_id,
            "name": str(student["full_name"]),
            "class_names": str(student["class_names"] or ""),
            "level": profile_level,
            "total_xp": profile_xp,
            "total_gp": profile_gp,
            "completed_quests": quest_count,
            "games_played": int(game_stats["games_played"]),
            "average_game_score": float(game_stats["average_score"] or 0),
            "achievements": [
                {
                    "achievement_key": str(row["achievement_key"]),
                    "awarded_at": str(row["awarded_at"]),
                }
                for row in badges
            ],
        }
