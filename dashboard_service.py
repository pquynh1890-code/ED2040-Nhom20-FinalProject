from __future__ import annotations

import database
import quest_service
import quiz_service


def get_teacher_dashboard_stats(teacher_id: int) -> dict[str, int]:
    classes = database.list_teacher_classes(teacher_id)
    quests = quest_service.list_creator_quests(teacher_id)
    quizzes = quiz_service.list_teacher_quizzes(teacher_id)
    return {
        "class_count": len(classes),
        "active_quest_count": len(quests),
        "completed_quest_submission_count": sum(
            int(quest["completed_count"]) for quest in quests
        ),
        "completed_game_attempt_count": sum(
            int(quiz["attempt_count"]) for quiz in quizzes
        ),
    }


def get_organizer_dashboard_stats(organizer_id: int) -> dict[str, int]:
    with database.closing(database.get_connection()) as connection:
        database._require_account(
            connection, organizer_id, ("activity_organizer",)
        )
        row = connection.execute(
            """
            WITH organizer_events AS (
                SELECT id FROM events WHERE organizer_id = ?
            ),
            event_roster AS (
                SELECT em.event_id, em.user_id
                FROM event_members em
                JOIN organizer_events oe ON oe.id = em.event_id
            ),
            activity_flags AS (
                SELECT roster.event_id, roster.user_id,
                    CASE WHEN
                        EXISTS (
                            SELECT 1
                            FROM quests q
                            JOIN quest_submissions s ON s.quest_id = q.id
                            WHERE q.event_id = roster.event_id
                              AND (
                                  s.student_id = roster.user_id
                                  OR EXISTS (
                                      SELECT 1
                                      FROM quest_team_members tm
                                      WHERE tm.quest_id = s.quest_id
                                        AND tm.team_id = s.team_id
                                        AND tm.user_id = roster.user_id
                                  )
                              )
                        )
                        OR EXISTS (
                            SELECT 1
                            FROM quiz_events qe
                            JOIN quiz_attempts a ON a.quiz_id = qe.quiz_id
                            WHERE qe.event_id = roster.event_id
                              AND a.user_id = roster.user_id
                        )
                    THEN 1 ELSE 0 END AS has_participated,
                    CASE WHEN
                        EXISTS (
                            SELECT 1
                            FROM quests q
                            JOIN quest_submissions s ON s.quest_id = q.id
                            WHERE q.event_id = roster.event_id
                              AND s.status = 'completed'
                              AND (
                                  s.student_id = roster.user_id
                                  OR EXISTS (
                                      SELECT 1
                                      FROM quest_team_members tm
                                      WHERE tm.quest_id = s.quest_id
                                        AND tm.team_id = s.team_id
                                        AND tm.user_id = roster.user_id
                                  )
                              )
                        )
                        OR EXISTS (
                            SELECT 1
                            FROM quiz_events qe
                            JOIN quiz_attempts a ON a.quiz_id = qe.quiz_id
                            WHERE qe.event_id = roster.event_id
                              AND a.user_id = roster.user_id
                              AND a.status = 'submitted'
                        )
                    THEN 1 ELSE 0 END AS has_completed
                FROM event_roster roster
            )
            SELECT
                (SELECT COUNT(*) FROM organizer_events) AS event_count,
                (SELECT COUNT(*) FROM event_roster) AS registration_count,
                COALESCE(SUM(has_participated), 0) AS participant_count,
                COALESCE(SUM(has_completed), 0) AS completed_participant_count
            FROM activity_flags
            """,
            (organizer_id,),
        ).fetchone()
        if row is None:
            raise RuntimeError("Organizer dashboard statistics could not be loaded.")
        return {key: int(row[key]) for key in row.keys()}
