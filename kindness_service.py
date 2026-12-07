from __future__ import annotations

from datetime import datetime, timezone
import csv
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path
import secrets
import sqlite3
from typing import Any

from PIL import Image, UnidentifiedImageError
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFError, TTFont
from reportlab.pdfgen import canvas

import database


ACTIVITY_CATEGORIES = {
    "peer_support": "Giúp đỡ bạn học",
    "environment": "Bảo vệ môi trường",
    "campus_care": "Giữ gìn không gian học đường",
    "knowledge_sharing": "Chia sẻ kiến thức",
    "volunteering": "Tình nguyện",
    "personal_growth": "Phát triển bản thân",
    "community": "Hoạt động cộng đồng",
}
_ACTIVITY_STATUSES = {"draft", "published", "paused", "ended"}
_ACTIVITY_TRANSITIONS = {
    "draft": {"published", "ended"},
    "published": {"paused", "ended"},
    "paused": {"published", "ended"},
    "ended": set(),
}
_MAX_EVIDENCE_BYTES = 5 * 1024 * 1024
_MAX_EVIDENCE_PIXELS = 16_000_000
_VIETNAMESE_GLYPHS = (
    "áàảãạăắằẳẵặâấầẩẫậ"
    "éèẻẽẹêếềểễệ"
    "íìỉĩị"
    "óòỏõọôốồổỗộơớờởỡợ"
    "úùủũụưứừửữự"
    "ýỳỷỹỵđ"
    "ÁÀẢÃẠĂẮẰẲẴẶÂẤẦẨẪẬ"
    "ÉÈẺẼẸÊẾỀỂỄỆ"
    "ÍÌỈĨỊ"
    "ÓÒỎÕỌÔỐỒỔỖỘƠỚỜỞỠỢ"
    "ÚÙỦŨỤƯỨỪỬỮỰ"
    "ÝỲỶỸỴĐ"
)


def initialize_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS kindness_activities (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id INTEGER REFERENCES events(id) ON DELETE RESTRICT,
            class_id INTEGER REFERENCES classes(id) ON DELETE RESTRICT,
            created_by INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            category TEXT NOT NULL CHECK (category IN (
                'peer_support', 'environment', 'campus_care',
                'knowledge_sharing', 'volunteering',
                'personal_growth', 'community'
            )),
            starts_at TEXT NOT NULL,
            ends_at TEXT NOT NULL,
            location TEXT NOT NULL,
            capacity INTEGER CHECK (capacity IS NULL OR capacity > 0),
            eligibility TEXT NOT NULL DEFAULT '',
            xp_reward INTEGER NOT NULL DEFAULT 0 CHECK (xp_reward >= 0),
            gp_reward INTEGER NOT NULL DEFAULT 0 CHECK (gp_reward >= 0),
            requires_certificate INTEGER NOT NULL DEFAULT 0
                CHECK (requires_certificate IN (0, 1)),
            status TEXT NOT NULL DEFAULT 'draft'
                CHECK (status IN ('draft', 'published', 'paused', 'ended')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            CHECK ((event_id IS NOT NULL AND class_id IS NULL)
                OR (event_id IS NULL AND class_id IS NOT NULL))
        );
        CREATE INDEX IF NOT EXISTS idx_kindness_activities_event
            ON kindness_activities(event_id, status, starts_at);
        CREATE INDEX IF NOT EXISTS idx_kindness_activities_class
            ON kindness_activities(class_id, status, starts_at);
        CREATE TABLE IF NOT EXISTS kindness_activity_registrations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            activity_id INTEGER NOT NULL
                REFERENCES kindness_activities(id) ON DELETE RESTRICT,
            student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            status TEXT NOT NULL DEFAULT 'pending'
                CHECK (status IN ('pending', 'approved', 'rejected')),
            rejection_reason TEXT NOT NULL DEFAULT '',
            applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            decision_by INTEGER REFERENCES users(id) ON DELETE RESTRICT,
            decided_at TEXT,
            attendance_status TEXT NOT NULL DEFAULT 'not_checked'
                CHECK (attendance_status IN ('not_checked', 'present', 'absent')),
            attendance_by INTEGER REFERENCES users(id) ON DELETE RESTRICT,
            attendance_at TEXT,
            evidence_description TEXT NOT NULL DEFAULT '',
            evidence_file_name TEXT,
            evidence_mime_type TEXT,
            evidence_file_data BLOB,
            evidence_sha256 TEXT,
            evidence_submitted_at TEXT,
            completion_status TEXT NOT NULL DEFAULT 'not_submitted'
                CHECK (completion_status IN (
                    'not_submitted', 'under_review', 'rejected', 'completed'
                )),
            review_reason TEXT NOT NULL DEFAULT '',
            reviewed_by INTEGER REFERENCES users(id) ON DELETE RESTRICT,
            reviewed_at TEXT,
            completed_at TEXT,
            UNIQUE (activity_id, student_id)
        );
        CREATE INDEX IF NOT EXISTS idx_kindness_registrations_activity
            ON kindness_activity_registrations(activity_id, status, applied_at);
        CREATE INDEX IF NOT EXISTS idx_kindness_registrations_student
            ON kindness_activity_registrations(student_id, applied_at DESC);
        CREATE TABLE IF NOT EXISTS kindness_reward_transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            registration_id INTEGER NOT NULL
                REFERENCES kindness_activity_registrations(id) ON DELETE RESTRICT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            xp_amount INTEGER NOT NULL CHECK (xp_amount >= 0),
            gp_amount INTEGER NOT NULL CHECK (gp_amount >= 0),
            granted_by INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (registration_id, user_id)
        );
        CREATE INDEX IF NOT EXISTS idx_kindness_rewards_user
            ON kindness_reward_transactions(user_id, created_at DESC);
        CREATE TABLE IF NOT EXISTS kindness_certificates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            registration_id INTEGER NOT NULL UNIQUE
                REFERENCES kindness_activity_registrations(id) ON DELETE RESTRICT,
            verification_code TEXT NOT NULL UNIQUE,
            issued_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS kindness_registration_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            registration_id INTEGER NOT NULL
                REFERENCES kindness_activity_registrations(id) ON DELETE RESTRICT,
            event_type TEXT NOT NULL CHECK (event_type IN (
                'registered', 'cancelled', 're_registered'
            )),
            occurred_at TEXT NOT NULL,
            actor_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT
        );
        CREATE INDEX IF NOT EXISTS idx_kindness_registration_history_registration
            ON kindness_registration_history(registration_id, occurred_at, id);
        """
    )
    registration_columns = {
        row["name"]
        for row in connection.execute(
            "PRAGMA table_info(kindness_activity_registrations)"
        ).fetchall()
    }
    if "cancelled_at" not in registration_columns:
        connection.execute(
            "ALTER TABLE kindness_activity_registrations ADD COLUMN cancelled_at TEXT"
        )
    connection.execute(
        """
        INSERT INTO kindness_registration_history (
            registration_id, event_type, occurred_at, actor_id
        )
        SELECT r.id, 'registered', r.applied_at, r.student_id
        FROM kindness_activity_registrations r
        WHERE NOT EXISTS (
            SELECT 1 FROM kindness_registration_history h
            WHERE h.registration_id = r.id
        )
        """
    )
    connection.execute(
        """
        INSERT INTO kindness_registration_history (
            registration_id, event_type, occurred_at, actor_id
        )
        SELECT r.id, 'cancelled', r.cancelled_at, r.student_id
        FROM kindness_activity_registrations r
        WHERE r.cancelled_at IS NOT NULL
          AND NOT EXISTS (
              SELECT 1 FROM kindness_registration_history h
              WHERE h.registration_id = r.id
                AND h.event_type = 'cancelled'
                AND h.occurred_at = r.cancelled_at
          )
        """
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace(
        "+00:00", "Z"
    )


def _record_registration_event(
    connection: sqlite3.Connection,
    registration_id: int,
    event_type: str,
    occurred_at: str,
    actor_id: int,
) -> None:
    connection.execute(
        """
        INSERT INTO kindness_registration_history (
            registration_id, event_type, occurred_at, actor_id
        ) VALUES (?, ?, ?, ?)
        """,
        (registration_id, event_type, occurred_at, actor_id),
    )


def _normalise_datetime(value: str, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} is required.")
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError(f"{label} must be a valid ISO date and time.") from error
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{label} must include a timezone.")
    return parsed.astimezone(timezone.utc).isoformat(timespec="seconds").replace(
        "+00:00", "Z"
    )


def _validate_text(value: str, label: str, maximum: int, required: bool = False) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be text.")
    normalized = value.strip()
    if required and not normalized:
        raise ValueError(f"{label} is required.")
    if len(normalized) > maximum:
        raise ValueError(f"{label} must be at most {maximum} characters.")
    if any(ord(character) < 32 and character not in "\n\r\t" for character in normalized):
        raise ValueError(f"{label} contains unsupported control characters.")
    return normalized


def _validate_activity_fields(
    title: str,
    description: str,
    category: str,
    starts_at: str,
    ends_at: str,
    location: str,
    capacity: int | None,
    eligibility: str,
    xp_reward: int,
    gp_reward: int,
    requires_certificate: bool,
) -> dict[str, Any]:
    title = _validate_text(title, "Activity name", 120, required=True)
    description = _validate_text(description, "Description", 3000, required=True)
    location = _validate_text(location, "Location", 250, required=True)
    eligibility = _validate_text(eligibility, "Eligibility criteria", 1000)
    if not isinstance(category, str) or category not in ACTIVITY_CATEGORIES:
        raise ValueError("Choose a supported activity category.")
    starts_at = _normalise_datetime(starts_at, "Start time")
    ends_at = _normalise_datetime(ends_at, "End time")
    if datetime.fromisoformat(ends_at.replace("Z", "+00:00")) <= datetime.fromisoformat(
        starts_at.replace("Z", "+00:00")
    ):
        raise ValueError("End time must be after start time.")
    if capacity is not None and (
        not isinstance(capacity, int)
        or isinstance(capacity, bool)
        or capacity < 1
        or capacity > 5000
    ):
        raise ValueError("Capacity must be between 1 and 5000 or unlimited.")
    for label, amount in (("XP", xp_reward), ("GP", gp_reward)):
        if (
            not isinstance(amount, int)
            or isinstance(amount, bool)
            or not 0 <= amount <= 10000
        ):
            raise ValueError(f"{label} reward must be between 0 and 10000.")
    if not isinstance(requires_certificate, bool):
        raise ValueError("Choose whether the activity issues a certificate.")
    return {
        "title": title,
        "description": description,
        "category": category,
        "starts_at": starts_at,
        "ends_at": ends_at,
        "location": location,
        "capacity": capacity,
        "eligibility": eligibility,
        "xp_reward": xp_reward,
        "gp_reward": gp_reward,
        "requires_certificate": int(requires_certificate),
    }


def _manager_activity(
    connection: sqlite3.Connection,
    actor_id: int,
    activity_id: int,
    capability: str = "view",
) -> tuple[sqlite3.Row, sqlite3.Row]:
    actor = database._require_account(
        connection,
        actor_id,
        ("administrator", "teacher", "activity_organizer"),
    )
    activity = connection.execute(
        """
        SELECT a.*, e.organizer_id, e.can_manage_quests, e.can_review,
               e.can_grant_rewards, e.status AS event_status,
               c.teacher_id, c.status AS class_status
        FROM kindness_activities a
        LEFT JOIN events e ON e.id = a.event_id
        LEFT JOIN classes c ON c.id = a.class_id
        WHERE a.id = ?
        """,
        (activity_id,),
    ).fetchone()
    if activity is None:
        raise LookupError("Activity does not exist.")
    if actor["role"] == "administrator":
        return actor, activity
    if actor["role"] == "teacher":
        if activity["class_id"] is None or activity["teacher_id"] != actor_id:
            raise PermissionError("Teachers can only manage their own class activities.")
        return actor, activity
    if activity["event_id"] is None or activity["organizer_id"] != actor_id:
        raise PermissionError("You can only access activities in your assigned events.")
    if capability == "view" and not (
        activity["can_manage_quests"] or activity["can_review"]
    ):
        raise PermissionError("This event does not grant activity access.")
    if capability == "manage" and not activity["can_manage_quests"]:
        raise PermissionError("This event does not grant activity-management permission.")
    if capability == "review":
        if not activity["can_review"]:
            raise PermissionError("This event does not grant evidence-review permission.")
    return actor, activity


def create_activity(
    actor_id: int,
    title: str,
    description: str,
    category: str,
    starts_at: str,
    ends_at: str,
    location: str,
    capacity: int | None,
    eligibility: str,
    xp_reward: int,
    gp_reward: int,
    requires_certificate: bool,
    *,
    event_id: int | None = None,
    class_id: int | None = None,
) -> int:
    if (event_id is None) == (class_id is None):
        raise ValueError("Choose exactly one assigned event or class.")
    values = _validate_activity_fields(
        title,
        description,
        category,
        starts_at,
        ends_at,
        location,
        capacity,
        eligibility,
        xp_reward,
        gp_reward,
        requires_certificate,
    )
    with database._write_connection() as connection:
        actor = database._require_account(
            connection, actor_id, ("teacher", "activity_organizer")
        )
        if actor["role"] == "teacher":
            if event_id is not None:
                raise PermissionError("Teachers can create activities only for their classes.")
            classroom = connection.execute(
                "SELECT id, status FROM classes WHERE id = ? AND teacher_id = ?",
                (class_id, actor_id),
            ).fetchone()
            if classroom is None:
                raise PermissionError("Teachers can only create activities for their own classes.")
            if classroom["status"] != "open":
                raise ValueError("Activities can only be created for open classes.")
        else:
            if class_id is not None:
                raise PermissionError("Organizers can create activities only for assigned events.")
            event = connection.execute(
                """
                SELECT can_manage_quests, can_grant_rewards, status
                FROM events WHERE id = ? AND organizer_id = ?
                """,
                (event_id, actor_id),
            ).fetchone()
            if event is None or not event["can_manage_quests"]:
                raise PermissionError("You are not authorized to create activities for this event.")
            if event["status"] != "open":
                raise ValueError("This event is closed.")
            if (xp_reward or gp_reward) and not event["can_grant_rewards"]:
                raise PermissionError("This event does not grant XP/GP reward permission.")

        cursor = connection.execute(
            """
            INSERT INTO kindness_activities (
                event_id, class_id, created_by, title, description, category,
                starts_at, ends_at, location, capacity, eligibility,
                xp_reward, gp_reward, requires_certificate, status, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'draft', ?)
            """,
            (
                event_id,
                class_id,
                actor_id,
                values["title"],
                values["description"],
                values["category"],
                values["starts_at"],
                values["ends_at"],
                values["location"],
                values["capacity"],
                values["eligibility"],
                xp_reward,
                gp_reward,
                values["requires_certificate"],
                _now(),
            ),
        )
        return int(cursor.lastrowid)


def update_activity(
    actor_id: int,
    activity_id: int,
    title: str,
    description: str,
    category: str,
    starts_at: str,
    ends_at: str,
    location: str,
    capacity: int | None,
    eligibility: str,
    xp_reward: int,
    gp_reward: int,
    requires_certificate: bool,
) -> None:
    values = _validate_activity_fields(
        title,
        description,
        category,
        starts_at,
        ends_at,
        location,
        capacity,
        eligibility,
        xp_reward,
        gp_reward,
        requires_certificate,
    )
    with database._write_connection() as connection:
        _, activity = _manager_activity(
            connection, actor_id, activity_id, "manage"
        )
        if activity["status"] == "ended":
            raise ValueError("Ended activities cannot be edited.")
        if activity["event_id"] is not None and not activity["can_grant_rewards"]:
            if (
                xp_reward != int(activity["xp_reward"])
                or gp_reward != int(activity["gp_reward"])
            ):
                raise PermissionError(
                    "This event does not grant XP/GP reward-management permission."
                )
        registration_stats = connection.execute(
            """
            SELECT COUNT(*) AS registration_count,
                   COALESCE(SUM(CASE WHEN completion_status = 'completed'
                       THEN 1 ELSE 0 END), 0) AS completed_count
            FROM kindness_activity_registrations
            WHERE activity_id = ? AND cancelled_at IS NULL
            """,
            (activity_id,),
        ).fetchone()
        if int(registration_stats["completed_count"]):
            raise ValueError("Activities with completed participants cannot be edited.")
        if int(registration_stats["registration_count"]) and (
            xp_reward != int(activity["xp_reward"])
            or gp_reward != int(activity["gp_reward"])
            or values["requires_certificate"] != int(activity["requires_certificate"])
        ):
            raise ValueError(
                "Rewards and certificate settings cannot change after registration."
            )
        registered_count = connection.execute(
            """
            SELECT COUNT(*) FROM kindness_activity_registrations
            WHERE activity_id = ? AND status IN ('pending', 'approved')
              AND cancelled_at IS NULL
            """,
            (activity_id,),
        ).fetchone()[0]
        if capacity is not None and registered_count > capacity:
            raise ValueError("Capacity cannot be lower than current registrations.")
        connection.execute(
            """
            UPDATE kindness_activities
            SET title = ?, description = ?, category = ?, starts_at = ?,
                ends_at = ?, location = ?, capacity = ?, eligibility = ?,
                xp_reward = ?, gp_reward = ?, requires_certificate = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                values["title"],
                values["description"],
                values["category"],
                values["starts_at"],
                values["ends_at"],
                values["location"],
                values["capacity"],
                values["eligibility"],
                xp_reward,
                gp_reward,
                values["requires_certificate"],
                _now(),
                activity_id,
            ),
        )


def set_activity_status(actor_id: int, activity_id: int, status: str) -> None:
    if status not in _ACTIVITY_STATUSES:
        raise ValueError("Choose a valid activity status.")
    with database._write_connection() as connection:
        _, activity = _manager_activity(
            connection, actor_id, activity_id, "manage"
        )
        current_status = activity["status"]
        if status == current_status:
            return
        if status not in _ACTIVITY_TRANSITIONS[current_status]:
            raise ValueError(f"An activity cannot move from {current_status} to {status}.")
        if status == "published":
            if datetime.fromisoformat(activity["ends_at"].replace("Z", "+00:00")) <= (
                datetime.now(timezone.utc)
            ):
                raise ValueError("An activity that has already ended cannot be published.")
            if activity["event_id"] is not None and activity["event_status"] != "open":
                raise ValueError("The assigned event is closed.")
            if activity["class_id"] is not None and activity["class_status"] != "open":
                raise ValueError("The assigned class is closed.")
        connection.execute(
            "UPDATE kindness_activities SET status = ?, updated_at = ? WHERE id = ?",
            (status, _now(), activity_id),
        )


def list_managed_activities(actor_id: int) -> list[sqlite3.Row]:
    with database.closing(database.get_connection()) as connection:
        actor = database._require_account(
            connection,
            actor_id,
            ("administrator", "teacher", "activity_organizer"),
        )
        if actor["role"] == "administrator":
            where = "1 = 1"
            parameters: tuple[int, ...] = ()
        elif actor["role"] == "teacher":
            where = "a.class_id IS NOT NULL AND c.teacher_id = ?"
            parameters = (actor_id,)
        else:
            where = (
                "a.event_id IS NOT NULL AND e.organizer_id = ? "
                "AND (e.can_manage_quests = 1 OR e.can_review = 1)"
            )
            parameters = (actor_id,)
        return connection.execute(
            f"""
            SELECT a.*, e.title AS event_title,
                   e.can_manage_quests AS event_can_manage_quests,
                   e.can_review AS event_can_review,
                   e.can_grant_rewards AS event_can_grant_rewards,
                   c.name AS class_name,
                   COUNT(DISTINCT CASE WHEN r.status = 'pending'
                       AND r.cancelled_at IS NULL THEN r.id END)
                       AS pending_registration_count,
                   COUNT(DISTINCT CASE WHEN r.completion_status = 'under_review'
                       THEN r.id END) AS pending_evidence_count,
                   COUNT(DISTINCT CASE WHEN r.completion_status = 'completed'
                       THEN r.id END) AS completed_count
            FROM kindness_activities a
            LEFT JOIN events e ON e.id = a.event_id
            LEFT JOIN classes c ON c.id = a.class_id
            LEFT JOIN kindness_activity_registrations r ON r.activity_id = a.id
            WHERE {where}
            GROUP BY a.id
            ORDER BY a.created_at DESC, a.id DESC
            """,
            parameters,
        ).fetchall()


def get_activity_dashboard_stats(actor_id: int) -> dict[str, int]:
    with database.closing(database.get_connection()) as connection:
        actor = database._require_account(
            connection,
            actor_id,
            ("administrator", "teacher", "activity_organizer"),
        )
        if actor["role"] == "administrator":
            where = "1 = 1"
            parameters: tuple[int, ...] = ()
        elif actor["role"] == "teacher":
            where = "a.class_id IS NOT NULL AND c.teacher_id = ?"
            parameters = (actor_id,)
        else:
            where = (
                "a.event_id IS NOT NULL AND e.organizer_id = ? "
                "AND (e.can_manage_quests = 1 OR e.can_review = 1)"
            )
            parameters = (actor_id,)
        row = connection.execute(
            f"""
            SELECT COUNT(DISTINCT a.id) AS activity_count,
                   COALESCE(SUM(CASE WHEN r.id IS NOT NULL
                       AND r.cancelled_at IS NULL THEN 1 ELSE 0 END), 0)
                       AS registration_count,
                   COALESCE(SUM(CASE WHEN r.status = 'pending'
                       AND r.cancelled_at IS NULL THEN 1 ELSE 0 END), 0)
                       AS pending_registration_count,
                   COALESCE(SUM(CASE WHEN r.attendance_status = 'present'
                       AND r.cancelled_at IS NULL
                       THEN 1 ELSE 0 END), 0) AS attended_participant_count,
                   COALESCE(SUM(CASE WHEN r.completion_status = 'under_review'
                       AND r.cancelled_at IS NULL
                       THEN 1 ELSE 0 END), 0) AS pending_evidence_count,
                   COALESCE(SUM(CASE WHEN r.completion_status = 'completed'
                       AND r.cancelled_at IS NULL
                       THEN 1 ELSE 0 END), 0) AS completed_participant_count,
                   COALESCE(SUM(CASE WHEN cert.id IS NOT NULL
                       AND r.cancelled_at IS NULL THEN 1 ELSE 0 END), 0)
                       AS certificate_count
            FROM kindness_activities a
            LEFT JOIN events e ON e.id = a.event_id
            LEFT JOIN classes c ON c.id = a.class_id
            LEFT JOIN kindness_activity_registrations r ON r.activity_id = a.id
            LEFT JOIN kindness_certificates cert ON cert.registration_id = r.id
            WHERE {where}
            """,
            parameters,
        ).fetchone()
        if row is None:
            raise RuntimeError("Activity dashboard statistics could not be loaded.")
        return {key: int(row[key]) for key in row.keys()}


def list_student_activities(student_id: int) -> list[sqlite3.Row]:
    with database.closing(database.get_connection()) as connection:
        database._require_account(connection, student_id, ("student",))
        return connection.execute(
            """
            SELECT a.*, e.title AS event_title, e.status AS event_status,
                   c.name AS class_name, c.status AS class_status,
                   r.id AS registration_id, r.status AS registration_status,
                   r.rejection_reason, r.cancelled_at, r.attendance_status,
                   r.completion_status, r.review_reason,
                   r.evidence_file_name, r.evidence_submitted_at, r.completed_at,
                   (SELECT COUNT(*) FROM kindness_activity_registrations active
                    WHERE active.activity_id = a.id
                      AND active.status IN ('pending', 'approved')
                      AND active.cancelled_at IS NULL) AS registered_count
            FROM kindness_activities a
            LEFT JOIN events e ON e.id = a.event_id
            LEFT JOIN classes c ON c.id = a.class_id
            LEFT JOIN kindness_activity_registrations r
              ON r.activity_id = a.id AND r.student_id = ?
            WHERE a.status IN ('published', 'paused', 'ended')
              AND (
                  a.class_id IS NULL
                  OR EXISTS (
                      SELECT 1 FROM class_members cm
                      WHERE cm.class_id = a.class_id AND cm.user_id = ?
                  )
              )
            ORDER BY CASE a.status WHEN 'published' THEN 0
                WHEN 'paused' THEN 1 ELSE 2 END, a.starts_at, a.id
            """,
            (student_id, student_id),
        ).fetchall()


def list_student_activity_history(student_id: int) -> list[sqlite3.Row]:
    with database.closing(database.get_connection()) as connection:
        database._require_account(connection, student_id, ("student",))
        return connection.execute(
            """
            SELECT r.*, a.title, a.category, a.starts_at, a.ends_at,
                   a.location, a.requires_certificate,
                   e.title AS event_title, c.name AS class_name,
                   cert.id AS certificate_id,
                   cert.verification_code, cert.issued_at
            FROM kindness_activity_registrations r
            JOIN kindness_activities a ON a.id = r.activity_id
            LEFT JOIN events e ON e.id = a.event_id
            LEFT JOIN classes c ON c.id = a.class_id
            LEFT JOIN kindness_certificates cert ON cert.registration_id = r.id
            WHERE r.student_id = ?
            ORDER BY COALESCE(r.completed_at, r.applied_at) DESC, r.id DESC
            """,
            (student_id,),
        ).fetchall()


def list_student_registration_status_history(
    student_id: int,
) -> list[sqlite3.Row]:
    with database.closing(database.get_connection()) as connection:
        database._require_account(connection, student_id, ("student",))
        return connection.execute(
            """
            SELECT h.registration_id, h.event_type, h.occurred_at
            FROM kindness_registration_history h
            JOIN kindness_activity_registrations r ON r.id = h.registration_id
            WHERE r.student_id = ?
            ORDER BY h.occurred_at, h.id
            """,
            (student_id,),
        ).fetchall()


def register_for_activity(student_id: int, activity_id: int) -> int:
    with database._write_connection() as connection:
        database._require_account(connection, student_id, ("student",))
        activity = connection.execute(
            """
            SELECT a.*, e.status AS event_status, c.status AS class_status
            FROM kindness_activities a
            LEFT JOIN events e ON e.id = a.event_id
            LEFT JOIN classes c ON c.id = a.class_id
            WHERE a.id = ?
            """,
            (activity_id,),
        ).fetchone()
        if activity is None:
            raise LookupError("Activity does not exist.")
        if activity["status"] != "published":
            raise ValueError("This activity is not accepting registrations.")
        now = datetime.now(timezone.utc)
        starts_at = datetime.fromisoformat(activity["starts_at"].replace("Z", "+00:00"))
        ends_at = datetime.fromisoformat(activity["ends_at"].replace("Z", "+00:00"))
        if now >= starts_at or now >= ends_at:
            raise ValueError("Registration is closed because the activity has started.")
        if activity["event_id"] is not None and activity["event_status"] != "open":
            raise ValueError("The assigned event is closed.")
        if activity["class_id"] is not None:
            if activity["class_status"] != "open":
                raise ValueError("The assigned class is closed.")
            member = connection.execute(
                "SELECT 1 FROM class_members WHERE class_id = ? AND user_id = ?",
                (activity["class_id"], student_id),
            ).fetchone()
            if member is None:
                raise PermissionError("You are not a member of the assigned class.")
        existing = connection.execute(
            """
            SELECT r.id, r.cancelled_at, r.status, r.attendance_status,
                   r.completion_status, r.evidence_submitted_at,
                   EXISTS (
                       SELECT 1 FROM kindness_reward_transactions reward
                       WHERE reward.registration_id = r.id
                   ) AS has_reward,
                   EXISTS (
                       SELECT 1 FROM kindness_certificates certificate
                       WHERE certificate.registration_id = r.id
                   ) AS has_certificate
            FROM kindness_activity_registrations r
            WHERE r.activity_id = ? AND r.student_id = ?
            """,
            (activity_id, student_id),
        ).fetchone()
        if existing is not None and existing["cancelled_at"] is None:
            raise ValueError("You have already registered for this activity.")
        if existing is not None and (
            existing["status"] not in {"pending", "approved"}
            or existing["attendance_status"] != "not_checked"
            or existing["completion_status"] != "not_submitted"
            or existing["evidence_submitted_at"] is not None
            or existing["has_reward"]
            or existing["has_certificate"]
        ):
            raise ValueError("This cancelled registration cannot be reactivated.")
        if activity["capacity"] is not None:
            count = connection.execute(
                """
                SELECT COUNT(*) FROM kindness_activity_registrations
                WHERE activity_id = ? AND status IN ('pending', 'approved')
                  AND cancelled_at IS NULL
                """,
                (activity_id,),
            ).fetchone()[0]
            if int(count) >= int(activity["capacity"]):
                raise ValueError("This activity has reached its registration capacity.")
        applied_at = _now()
        if existing is not None:
            registration_id = int(existing["id"])
            connection.execute(
                """
                UPDATE kindness_activity_registrations
                SET status = 'pending', rejection_reason = '', applied_at = ?,
                    decision_by = NULL, decided_at = NULL,
                    attendance_status = 'not_checked', attendance_by = NULL,
                    attendance_at = NULL, evidence_description = '',
                    evidence_file_name = NULL, evidence_mime_type = NULL,
                    evidence_file_data = NULL, evidence_sha256 = NULL,
                    evidence_submitted_at = NULL,
                    completion_status = 'not_submitted', review_reason = '',
                    reviewed_by = NULL, reviewed_at = NULL, completed_at = NULL,
                    cancelled_at = NULL
                WHERE id = ?
                """,
                (applied_at, registration_id),
            )
            _record_registration_event(
                connection, registration_id, "re_registered", applied_at, student_id
            )
            return registration_id
        cursor = connection.execute(
            """
            INSERT INTO kindness_activity_registrations (
                activity_id, student_id, applied_at
            ) VALUES (?, ?, ?)
            """,
            (activity_id, student_id, applied_at),
        )
        registration_id = int(cursor.lastrowid)
        _record_registration_event(
            connection, registration_id, "registered", applied_at, student_id
        )
        return registration_id


def cancel_activity_registration(student_id: int, registration_id: int) -> None:
    with database._write_connection() as connection:
        database._require_account(connection, student_id, ("student",))
        registration = connection.execute(
            """
            SELECT r.status, r.cancelled_at, r.attendance_status,
                   r.completion_status, r.evidence_submitted_at,
                   a.status AS activity_status, a.starts_at
            FROM kindness_activity_registrations r
            JOIN kindness_activities a ON a.id = r.activity_id
            WHERE r.id = ? AND r.student_id = ?
            """,
            (registration_id, student_id),
        ).fetchone()
        if registration is None:
            raise PermissionError("This activity registration does not belong to you.")
        if registration["cancelled_at"] is not None:
            raise ValueError("This registration has already been cancelled.")
        if (
            registration["activity_status"] == "ended"
            or datetime.now(timezone.utc)
            >= datetime.fromisoformat(
                registration["starts_at"].replace("Z", "+00:00")
            )
        ):
            raise ValueError(
                "Registration cannot be cancelled after the activity has started or ended."
            )
        if registration["status"] not in {"pending", "approved"}:
            raise ValueError("Only pending or approved registrations can be cancelled.")
        if (
            registration["attendance_status"] != "not_checked"
            or registration["completion_status"] != "not_submitted"
            or registration["evidence_submitted_at"] is not None
        ):
            raise ValueError(
                "A registration cannot be cancelled after attendance or evidence submission."
            )
        cancelled_at = _now()
        connection.execute(
            """
            UPDATE kindness_activity_registrations
            SET cancelled_at = ?
            WHERE id = ?
            """,
            (cancelled_at, registration_id),
        )
        _record_registration_event(
            connection, registration_id, "cancelled", cancelled_at, student_id
        )


def list_activity_registrations(
    actor_id: int, activity_id: int
) -> list[sqlite3.Row]:
    with database.closing(database.get_connection()) as connection:
        _manager_activity(connection, actor_id, activity_id)
        return connection.execute(
            """
            SELECT r.id, r.activity_id, r.student_id, u.full_name AS student_name,
                   r.status, r.rejection_reason, r.cancelled_at,
                   r.applied_at, r.decided_at,
                   r.attendance_status, r.attendance_at,
                   r.evidence_description, r.evidence_file_name,
                   r.evidence_mime_type, r.evidence_submitted_at,
                   r.completion_status, r.review_reason, r.reviewed_at,
                   r.completed_at, cert.verification_code
            FROM kindness_activity_registrations r
            JOIN users u ON u.id = r.student_id
            LEFT JOIN kindness_certificates cert ON cert.registration_id = r.id
            WHERE r.activity_id = ?
            ORDER BY CASE r.status WHEN 'pending' THEN 0
                WHEN 'approved' THEN 1 ELSE 2 END,
                r.applied_at, r.id
            """,
            (activity_id,),
        ).fetchall()


def review_activity_registration(
    actor_id: int,
    registration_id: int,
    approve: bool,
    reason: str = "",
) -> None:
    if not isinstance(approve, bool):
        raise ValueError("Choose whether to approve the registration.")
    reason = _validate_text(reason, "Decision reason", 1000)
    if not approve and not reason:
        raise ValueError("A reason is required when rejecting a registration.")
    with database._write_connection() as connection:
        registration = connection.execute(
            """
            SELECT r.*, a.capacity
            FROM kindness_activity_registrations r
            JOIN kindness_activities a ON a.id = r.activity_id
            WHERE r.id = ?
            """,
            (registration_id,),
        ).fetchone()
        if registration is None:
            raise LookupError("Activity registration does not exist.")
        _manager_activity(
            connection, actor_id, int(registration["activity_id"]), "manage"
        )
        if registration["cancelled_at"] is not None:
            raise ValueError("Cancelled registrations cannot be reviewed.")
        if registration["status"] != "pending":
            raise ValueError("Only pending registrations can be reviewed.")
        if approve and registration["capacity"] is not None:
            approved = connection.execute(
                """
                SELECT COUNT(*) FROM kindness_activity_registrations
                WHERE activity_id = ? AND status = 'approved'
                  AND cancelled_at IS NULL
                """,
                (registration["activity_id"],),
            ).fetchone()[0]
            if int(approved) >= int(registration["capacity"]):
                raise ValueError("This activity has reached its approved capacity.")
        connection.execute(
            """
            UPDATE kindness_activity_registrations
            SET status = ?, rejection_reason = ?, decision_by = ?, decided_at = ?
            WHERE id = ?
            """,
            (
                "approved" if approve else "rejected",
                "" if approve else reason,
                actor_id,
                _now(),
                registration_id,
            ),
        )


def mark_activity_attendance(
    actor_id: int, registration_id: int, present: bool
) -> None:
    if not isinstance(present, bool):
        raise ValueError("Choose whether the participant was present.")
    with database._write_connection() as connection:
        registration = connection.execute(
            """
            SELECT id, activity_id, status, cancelled_at, attendance_status
            FROM kindness_activity_registrations WHERE id = ?
            """,
            (registration_id,),
        ).fetchone()
        if registration is None:
            raise LookupError("Activity registration does not exist.")
        _manager_activity(
            connection, actor_id, int(registration["activity_id"]), "manage"
        )
        if registration["cancelled_at"] is not None:
            raise ValueError("Cancelled registrations cannot be marked present.")
        if registration["status"] != "approved":
            raise ValueError("Only approved participants can be marked present.")
        if registration["attendance_status"] != "not_checked":
            raise ValueError("Attendance has already been recorded.")
        connection.execute(
            """
            UPDATE kindness_activity_registrations
            SET attendance_status = ?, attendance_by = ?, attendance_at = ?
            WHERE id = ?
            """,
            ("present" if present else "absent", actor_id, _now(), registration_id),
        )


def _validate_evidence_file(file_name: str, file_data: bytes) -> tuple[str, str, bytes]:
    if not isinstance(file_name, str) or not isinstance(file_data, bytes):
        raise ValueError("Choose an image or PDF evidence file.")
    safe_name = file_name.replace("\\", "/").rsplit("/", 1)[-1].strip()
    if (
        not safe_name
        or len(safe_name) > 180
        or any(ord(character) < 32 or ord(character) == 127 for character in safe_name)
    ):
        raise ValueError("Evidence filename is invalid.")
    if not file_data or len(file_data) > _MAX_EVIDENCE_BYTES:
        raise ValueError("Evidence files must be between 1 byte and 5 MB.")
    extension = Path(safe_name).suffix.casefold()
    if extension == ".pdf":
        try:
            reader = PdfReader(BytesIO(file_data), strict=True)
            if len(reader.pages) == 0:
                raise PdfReadError("The PDF does not contain any pages.")
            reader.pages[0]
        except (PdfReadError, ValueError, OSError, IndexError) as error:
            raise ValueError("The uploaded file is not a valid PDF document.") from error
        return safe_name, "application/pdf", file_data
    if extension not in {".png", ".jpg", ".jpeg", ".webp"}:
        raise ValueError("Upload a PNG, JPEG, WebP image, or PDF.")
    try:
        with Image.open(BytesIO(file_data)) as image:
            image_format = image.format
            width, height = image.size
            if width < 1 or height < 1 or width * height > _MAX_EVIDENCE_PIXELS:
                raise ValueError("Evidence images must not exceed 16 megapixels.")
            image.verify()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise ValueError("The uploaded image could not be validated.") from error
    expected_formats = {
        ".png": ("PNG", "image/png"),
        ".jpg": ("JPEG", "image/jpeg"),
        ".jpeg": ("JPEG", "image/jpeg"),
        ".webp": ("WEBP", "image/webp"),
    }
    expected_format, mime_type = expected_formats[extension]
    if image_format != expected_format:
        raise ValueError("The image contents do not match the filename extension.")
    return safe_name, mime_type, file_data


def submit_activity_evidence(
    student_id: int,
    registration_id: int,
    description: str,
    file_name: str,
    file_data: bytes,
) -> None:
    description = _validate_text(description, "Evidence description", 3000, required=True)
    safe_name, mime_type, file_data = _validate_evidence_file(file_name, file_data)
    digest = sha256(file_data).hexdigest()
    with database._write_connection() as connection:
        database._require_account(connection, student_id, ("student",))
        registration = connection.execute(
            """
            SELECT status, cancelled_at, attendance_status, completion_status
            FROM kindness_activity_registrations
            WHERE id = ? AND student_id = ?
            """,
            (registration_id, student_id),
        ).fetchone()
        if registration is None:
            raise PermissionError("This activity registration does not belong to you.")
        if registration["status"] != "approved":
            raise ValueError("Your activity registration must be approved first.")
        if registration["cancelled_at"] is not None:
            raise ValueError("Cancelled registrations cannot submit evidence.")
        if registration["attendance_status"] != "present":
            raise ValueError("Evidence can only be submitted after attendance is confirmed.")
        if registration["completion_status"] in {"under_review", "completed"}:
            raise ValueError("Evidence is already awaiting review or has been approved.")
        connection.execute(
            """
            UPDATE kindness_activity_registrations
            SET evidence_description = ?, evidence_file_name = ?,
                evidence_mime_type = ?, evidence_file_data = ?, evidence_sha256 = ?,
                evidence_submitted_at = ?, completion_status = 'under_review',
                review_reason = '', reviewed_by = NULL, reviewed_at = NULL
            WHERE id = ?
            """,
            (
                description,
                safe_name,
                mime_type,
                file_data,
                digest,
                _now(),
                registration_id,
            ),
        )


def get_activity_evidence(actor_id: int, registration_id: int) -> dict[str, Any]:
    with database.closing(database.get_connection()) as connection:
        actor = database._require_account(
            connection,
            actor_id,
            ("administrator", "teacher", "activity_organizer", "student"),
        )
        registration = connection.execute(
            """
            SELECT r.*, a.id AS activity_id
            FROM kindness_activity_registrations r
            JOIN kindness_activities a ON a.id = r.activity_id
            WHERE r.id = ?
            """,
            (registration_id,),
        ).fetchone()
        if registration is None:
            raise LookupError("Activity registration does not exist.")
        if actor["role"] == "student":
            if registration["student_id"] != actor_id:
                raise PermissionError("You can only access your own evidence.")
        else:
            _manager_activity(
                connection,
                actor_id,
                int(registration["activity_id"]),
                "review",
            )
        if (
            registration["evidence_file_data"] is None
            or registration["evidence_file_name"] is None
            or registration["evidence_mime_type"] is None
        ):
            raise LookupError("No evidence file has been submitted.")
        data = bytes(registration["evidence_file_data"])
        if sha256(data).hexdigest() != registration["evidence_sha256"]:
            raise RuntimeError("Stored evidence failed its integrity check.")
        return {
            "registration_id": int(registration_id),
            "description": registration["evidence_description"],
            "file_name": registration["evidence_file_name"],
            "mime_type": registration["evidence_mime_type"],
            "data": data,
        }


def review_activity_evidence(
    actor_id: int,
    registration_id: int,
    approve: bool,
    reason: str = "",
) -> dict[str, Any]:
    if not isinstance(approve, bool):
        raise ValueError("Choose whether to confirm the activity completion.")
    reason = _validate_text(reason, "Review reason", 1000)
    if not approve and not reason:
        raise ValueError("A reason is required when rejecting evidence.")
    with database._write_connection() as connection:
        registration = connection.execute(
            """
            SELECT r.*, a.title, a.xp_reward, a.gp_reward,
                   a.requires_certificate, a.event_id
            FROM kindness_activity_registrations r
            JOIN kindness_activities a ON a.id = r.activity_id
            WHERE r.id = ?
            """,
            (registration_id,),
        ).fetchone()
        if registration is None:
            raise LookupError("Activity registration does not exist.")
        reviewer, activity = _manager_activity(
            connection,
            actor_id,
            int(registration["activity_id"]),
            "review",
        )
        if (
            approve
            and reviewer["role"] == "activity_organizer"
            and (registration["xp_reward"] or registration["gp_reward"])
            and not activity["can_grant_rewards"]
        ):
            raise PermissionError("This event does not grant XP/GP reward permission.")
        if registration["cancelled_at"] is not None:
            raise ValueError("Cancelled registrations cannot be completed.")
        if registration["completion_status"] != "under_review":
            raise ValueError("Only submitted evidence can be reviewed.")
        now = _now()
        if not approve:
            connection.execute(
                """
                UPDATE kindness_activity_registrations
                SET completion_status = 'rejected', review_reason = ?,
                    reviewed_by = ?, reviewed_at = ?
                WHERE id = ?
                """,
                (reason, actor_id, now, registration_id),
            )
            return {
                "completed": False,
                "xp_awarded": 0,
                "gp_awarded": 0,
                "certificate_code": None,
            }

        connection.execute(
            """
            UPDATE kindness_activity_registrations
            SET completion_status = 'completed', review_reason = ?,
                reviewed_by = ?, reviewed_at = ?, completed_at = ?
            WHERE id = ?
            """,
            (reason, actor_id, now, now, registration_id),
        )
        connection.execute(
            """
            INSERT INTO kindness_reward_transactions (
                registration_id, user_id, xp_amount, gp_amount, granted_by
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (
                registration_id,
                registration["student_id"],
                registration["xp_reward"],
                registration["gp_reward"],
                actor_id,
            ),
        )
        profile = connection.execute(
            "SELECT total_xp, total_gp FROM player_profiles WHERE user_id = ?",
            (registration["student_id"],),
        ).fetchone()
        total_xp = (int(profile["total_xp"]) if profile else 0) + int(
            registration["xp_reward"]
        )
        total_gp = (int(profile["total_gp"]) if profile else 0) + int(
            registration["gp_reward"]
        )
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
            (
                registration["student_id"],
                total_xp,
                total_gp,
                total_xp // 100 + 1,
                now,
            ),
        )
        import achievement_service

        achievement_service.evaluate_player_achievements(
            connection, int(registration["student_id"])
        )

        certificate_code = None
        if registration["requires_certificate"]:
            certificate_code = secrets.token_urlsafe(24)
            connection.execute(
                """
                INSERT INTO kindness_certificates (registration_id, verification_code)
                VALUES (?, ?)
                """,
                (registration_id, certificate_code),
            )
        return {
            "completed": True,
            "xp_awarded": int(registration["xp_reward"]),
            "gp_awarded": int(registration["gp_reward"]),
            "certificate_code": certificate_code,
        }


def list_student_certificates(student_id: int) -> list[sqlite3.Row]:
    with database.closing(database.get_connection()) as connection:
        database._require_account(connection, student_id, ("student",))
        return connection.execute(
            """
            SELECT cert.id, cert.verification_code, cert.issued_at,
                   a.title, a.category, a.ends_at, r.completed_at
            FROM kindness_certificates cert
            JOIN kindness_activity_registrations r
              ON r.id = cert.registration_id
            JOIN kindness_activities a ON a.id = r.activity_id
            WHERE r.student_id = ?
            ORDER BY cert.issued_at DESC, cert.id DESC
            """,
            (student_id,),
        ).fetchall()


def verify_certificate(verification_code: str) -> dict[str, str] | None:
    if not isinstance(verification_code, str):
        return None
    code = verification_code.strip()
    if not code or len(code) > 100:
        return None
    with database.closing(database.get_connection()) as connection:
        row = connection.execute(
            """
            SELECT cert.verification_code, cert.issued_at,
                   u.full_name AS recipient_name, a.title AS activity_title,
                   a.category, r.completed_at
            FROM kindness_certificates cert
            JOIN kindness_activity_registrations r
              ON r.id = cert.registration_id
            JOIN kindness_activities a ON a.id = r.activity_id
            JOIN users u ON u.id = r.student_id
            WHERE cert.verification_code = ?
              AND r.completion_status = 'completed'
            """,
            (code,),
        ).fetchone()
        if row is None:
            return None
        return {
            "verification_code": row["verification_code"],
            "issued_at": row["issued_at"],
            "recipient_name": row["recipient_name"],
            "activity_title": row["activity_title"],
            "category": ACTIVITY_CATEGORIES[row["category"]],
            "completed_at": row["completed_at"],
        }


def _certificate_font(required_text: str) -> str:
    candidates = (
        Path("C:/Windows/Fonts/arial.ttf"),
        Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"),
    )
    for font_path in candidates:
        if not font_path.is_file():
            continue
        font_name = f"EduQuestCertificate_{font_path.stem}"
        try:
            if font_name in pdfmetrics.getRegisteredFontNames():
                font = pdfmetrics.getFont(font_name)
            else:
                font = TTFont(font_name, str(font_path))
            if all(ord(character) in font.face.charToGlyph for character in required_text):
                if font_name not in pdfmetrics.getRegisteredFontNames():
                    pdfmetrics.registerFont(font)
                return font_name
        except (OSError, TTFError):
            continue
    raise RuntimeError(
        "Install Arial, DejaVu Sans, or Liberation Sans with Vietnamese glyph "
        "support to export certificates."
    )


def _wrap_certificate_text(
    text: str,
    font_name: str,
    font_size: int,
    max_width: float,
    max_lines: int,
) -> tuple[list[str], int]:
    while font_size >= 8:
        lines = simpleSplit(text, font_name, font_size, max_width)
        if len(lines) <= max_lines:
            return lines, font_size
        font_size -= 1
    raise ValueError("Certificate text is too long to fit without clipping.")


def _draw_centered_lines(
    document: canvas.Canvas,
    lines: list[str],
    font_name: str,
    font_size: int,
    color: colors.Color,
    center_x: float,
    first_y: float,
    line_height: float,
) -> None:
    document.setFillColor(color)
    document.setFont(font_name, font_size)
    for index, line in enumerate(lines):
        document.drawCentredString(center_x, first_y - index * line_height, line)


def get_certificate_pdf(student_id: int, certificate_id: int) -> bytes:
    with database.closing(database.get_connection()) as connection:
        database._require_account(connection, student_id, ("student",))
        certificate = connection.execute(
            """
            SELECT cert.verification_code, cert.issued_at, u.full_name,
                   a.title, a.category, r.completed_at
            FROM kindness_certificates cert
            JOIN kindness_activity_registrations r
              ON r.id = cert.registration_id
            JOIN kindness_activities a ON a.id = r.activity_id
            JOIN users u ON u.id = r.student_id
            WHERE cert.id = ? AND r.student_id = ?
              AND r.completion_status = 'completed'
            """,
            (certificate_id, student_id),
        ).fetchone()
        if certificate is None:
            raise PermissionError("You can only export your own valid certificates.")

    page_width, page_height = A4
    center_x = page_width / 2
    max_width = page_width - 112
    title = "CHỨNG NHẬN HOÀN THÀNH"
    intro = "Trân trọng ghi nhận hành trình đóng góp của"
    name = certificate["full_name"]
    activity_intro = "Đã hoàn thành hoạt động"
    activity_title = certificate["title"]
    category = f"Nhóm hoạt động: {ACTIVITY_CATEGORIES[certificate['category']]}"
    completed = f"Hoàn thành: {certificate['completed_at']}"
    verification = f"Mã xác thực: {certificate['verification_code']}"
    disclaimer = (
        "Chứng nhận điện tử do nền tảng EDUQUEST tạo ra; "
        "không phải giấy xác nhận chính thức của nhà trường."
    )
    font_name = _certificate_font(
        _VIETNAMESE_GLYPHS
        + "EDUQUEST · KINDNESS JOURNEY "
        + " ".join(
            (
                title,
                intro,
                name,
                activity_intro,
                activity_title,
                category,
                completed,
                verification,
                disclaimer,
            )
        )
    )
    name_lines, name_size = _wrap_certificate_text(
        name, font_name, 23, max_width, 3
    )
    activity_lines, activity_size = _wrap_certificate_text(
        activity_title, font_name, 18, max_width, 4
    )
    disclaimer_lines, disclaimer_size = _wrap_certificate_text(
        disclaimer, font_name, 9, max_width, 2
    )

    output = BytesIO()
    document = canvas.Canvas(output, pagesize=A4, pageCompression=1)
    document.setTitle("EDUQUEST Kindness Journey certificate")
    document.setFillColor(colors.HexColor("#10152b"))
    document.rect(0, 0, page_width, page_height, stroke=0, fill=1)
    document.setStrokeColor(colors.HexColor("#d7b76d"))
    document.setLineWidth(3)
    document.roundRect(
        24, 24, page_width - 48, page_height - 48, 14, stroke=1, fill=0
    )
    document.setStrokeColor(colors.HexColor("#7763c7"))
    document.setLineWidth(1)
    document.roundRect(
        36, 36, page_width - 72, page_height - 72, 10, stroke=1, fill=0
    )

    gold = colors.HexColor("#d7b76d")
    light = colors.HexColor("#f3f0e9")
    muted = colors.HexColor("#c3c6d6")
    _draw_centered_lines(
        document, ["EDUQUEST · KINDNESS JOURNEY"], font_name, 15, gold,
        center_x, page_height - 92, 20,
    )
    _draw_centered_lines(
        document, [title], font_name, 27, light, center_x, page_height - 160, 32
    )
    _draw_centered_lines(
        document, [intro], font_name, 12, muted, center_x, page_height - 212, 18
    )
    _draw_centered_lines(
        document, name_lines, font_name, name_size, gold, center_x,
        page_height - 264, name_size + 7,
    )
    activity_label_y = page_height - 365
    _draw_centered_lines(
        document, [activity_intro], font_name, 12, muted,
        center_x, activity_label_y, 18,
    )
    _draw_centered_lines(
        document, activity_lines, font_name, activity_size, light,
        center_x, activity_label_y - 42, activity_size + 7,
    )
    category_y = 292
    _draw_centered_lines(
        document, [category], font_name, 12, muted, center_x, category_y, 18
    )
    _draw_centered_lines(
        document, [completed], font_name, 10, muted, center_x, category_y - 32, 16
    )
    _draw_centered_lines(
        document, [verification], font_name, 12, gold, center_x, category_y - 82, 18
    )
    disclaimer_start_y = 92 + (len(disclaimer_lines) - 1) * 13
    _draw_centered_lines(
        document, disclaimer_lines, font_name, disclaimer_size, muted,
        center_x, disclaimer_start_y, 13,
    )
    document.save()
    return output.getvalue()


def export_completed_participants_csv(actor_id: int, activity_id: int) -> bytes:
    with database.closing(database.get_connection()) as connection:
        _manager_activity(connection, actor_id, activity_id, "review")
        rows = connection.execute(
            """
            SELECT u.full_name, r.completed_at, cert.verification_code
            FROM kindness_activity_registrations r
            JOIN users u ON u.id = r.student_id
            LEFT JOIN kindness_certificates cert ON cert.registration_id = r.id
            WHERE r.activity_id = ? AND r.completion_status = 'completed'
            ORDER BY u.full_name COLLATE NOCASE, u.id
            """,
            (activity_id,),
        ).fetchall()
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(("Sinh viên", "Hoàn thành lúc", "Mã chứng nhận"))
    for row in rows:
        values = (row["full_name"], row["completed_at"], row["verification_code"] or "")
        writer.writerow(
            tuple(
                "'" + value if value and value[0] in "=+-@" else value
                for value in values
            )
        )
    return ("\ufeff" + output.getvalue()).encode("utf-8")
