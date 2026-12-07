from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
import secrets
import sqlite3
from typing import Any
from urllib.parse import urlparse

from PIL import Image, UnidentifiedImageError

import database


_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_QUEST_TYPES = {"individual", "group", "assignment", "quiz", "challenge"}
_QUEST_KINDS = {"daily", "weekly", "team", "challenge", "treasure"}
_DIFFICULTIES = {"easy", "medium", "hard", "legendary"}
_STORE_CATEGORIES = {
    "badge",
    "title",
    "profile_frame",
    "profile_background",
    "game_hint",
    "challenge_ticket",
    "other",
}
_STORE_RARITIES = {"common", "uncommon", "rare", "epic", "legendary"}
_STORE_EQUIPMENT_SLOTS = {
    "badge": "badge",
    "title": "title",
    "profile_frame": "profile_frame",
    "profile_background": "profile_background",
}
_STORE_IMAGE_MAX_BYTES = 2 * 1024 * 1024
_STORE_IMAGE_MAX_PIXELS = 16_000_000


def initialize_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            join_code TEXT NOT NULL UNIQUE,
            organizer_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            can_manage_quests INTEGER NOT NULL DEFAULT 1
                CHECK (can_manage_quests IN (0, 1)),
            can_review INTEGER NOT NULL DEFAULT 1 CHECK (can_review IN (0, 1)),
            can_grant_rewards INTEGER NOT NULL DEFAULT 0
                CHECK (can_grant_rewards IN (0, 1)),
            can_view_characters INTEGER NOT NULL DEFAULT 0
                CHECK (can_view_characters IN (0, 1)),
            status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'closed')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_events_organizer
            ON events(organizer_id, status);
        CREATE TABLE IF NOT EXISTS event_members (
            event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE RESTRICT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            joined_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (event_id, user_id)
        );
        CREATE INDEX IF NOT EXISTS idx_event_members_user
            ON event_members(user_id, event_id);
        """
    )

    event_columns = {
        row["name"] for row in connection.execute("PRAGMA table_info(events)")
    }
    if "can_view_characters" not in event_columns:
        connection.execute(
            "ALTER TABLE events ADD COLUMN can_view_characters INTEGER NOT NULL "
            "DEFAULT 0 CHECK (can_view_characters IN (0, 1))"
        )

    existing_columns = {
        row["name"] for row in connection.execute("PRAGMA table_info(quests)")
    }
    quest_columns = {
        "creator_id": "INTEGER REFERENCES users(id) ON DELETE RESTRICT",
        "quest_type": "TEXT NOT NULL DEFAULT 'individual'",
        "quest_kind": "TEXT NOT NULL DEFAULT 'challenge'",
        "difficulty": "TEXT NOT NULL DEFAULT 'medium'",
        "instructions": "TEXT NOT NULL DEFAULT ''",
        "objectives": "TEXT NOT NULL DEFAULT ''",
        "due_at": "TEXT",
        "xp_reward": "INTEGER NOT NULL DEFAULT 0",
        "gp_reward": "INTEGER NOT NULL DEFAULT 0",
        "attachment_url": "TEXT NOT NULL DEFAULT ''",
        "event_id": "INTEGER REFERENCES events(id) ON DELETE RESTRICT",
        "is_active": "INTEGER NOT NULL DEFAULT 0",
        "updated_at": "TEXT",
    }
    for column, definition in quest_columns.items():
        if column not in existing_columns:
            connection.execute(f"ALTER TABLE quests ADD COLUMN {column} {definition}")

    connection.executescript(
        """
        CREATE INDEX IF NOT EXISTS idx_quests_creator
            ON quests(creator_id, is_active, created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_quests_event
            ON quests(event_id, is_active);
        CREATE TABLE IF NOT EXISTS quest_classes (
            quest_id INTEGER NOT NULL REFERENCES quests(id) ON DELETE RESTRICT,
            class_id INTEGER NOT NULL REFERENCES classes(id) ON DELETE RESTRICT,
            PRIMARY KEY (quest_id, class_id)
        );
        CREATE INDEX IF NOT EXISTS idx_quest_classes_class
            ON quest_classes(class_id, quest_id);
        CREATE TABLE IF NOT EXISTS quest_teams (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            quest_id INTEGER NOT NULL REFERENCES quests(id) ON DELETE RESTRICT,
            class_id INTEGER REFERENCES classes(id) ON DELETE RESTRICT,
            event_id INTEGER REFERENCES events(id) ON DELETE RESTRICT,
            name TEXT NOT NULL,
            join_code TEXT NOT NULL UNIQUE,
            created_by INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (id, quest_id),
            CHECK ((class_id IS NULL) != (event_id IS NULL))
        );
        CREATE TABLE IF NOT EXISTS quest_team_members (
            team_id INTEGER NOT NULL,
            quest_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            joined_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (team_id, user_id),
            UNIQUE (quest_id, user_id),
            FOREIGN KEY (team_id, quest_id)
                REFERENCES quest_teams(id, quest_id) ON DELETE RESTRICT
        );
        CREATE INDEX IF NOT EXISTS idx_quest_team_members_user
            ON quest_team_members(user_id, quest_id);
        CREATE TABLE IF NOT EXISTS quest_submissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            quest_id INTEGER NOT NULL REFERENCES quests(id) ON DELETE RESTRICT,
            student_id INTEGER REFERENCES users(id) ON DELETE RESTRICT,
            team_id INTEGER,
            status TEXT NOT NULL DEFAULT 'in_progress'
                CHECK (status IN ('in_progress', 'submitted', 'completed')),
            submission_text TEXT NOT NULL DEFAULT '',
            submission_url TEXT NOT NULL DEFAULT '',
            accepted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            submitted_at TEXT,
            score REAL,
            feedback TEXT NOT NULL DEFAULT '',
            reviewed_by INTEGER REFERENCES users(id) ON DELETE RESTRICT,
            reviewed_at TEXT,
            completed_at TEXT,
            CHECK ((student_id IS NOT NULL AND team_id IS NULL)
                OR (student_id IS NULL AND team_id IS NOT NULL)),
            FOREIGN KEY (team_id, quest_id)
                REFERENCES quest_teams(id, quest_id) ON DELETE RESTRICT
        );
        CREATE UNIQUE INDEX IF NOT EXISTS idx_quest_submission_student
            ON quest_submissions(quest_id, student_id) WHERE student_id IS NOT NULL;
        CREATE UNIQUE INDEX IF NOT EXISTS idx_quest_submission_team
            ON quest_submissions(quest_id, team_id) WHERE team_id IS NOT NULL;
        CREATE INDEX IF NOT EXISTS idx_quest_submissions_status
            ON quest_submissions(quest_id, status, submitted_at);
        CREATE TABLE IF NOT EXISTS player_profiles (
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE RESTRICT,
            total_xp INTEGER NOT NULL DEFAULT 0 CHECK (total_xp >= 0),
            total_gp INTEGER NOT NULL DEFAULT 0 CHECK (total_gp >= 0),
            level INTEGER NOT NULL DEFAULT 1 CHECK (level >= 1),
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS store_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            cost_gp INTEGER NOT NULL CHECK (cost_gp > 0),
            category TEXT NOT NULL DEFAULT 'badge' CHECK (
                category IN (
                    'badge', 'title', 'profile_frame', 'profile_background',
                    'game_hint', 'challenge_ticket', 'other'
                )
            ),
            rarity TEXT NOT NULL DEFAULT 'common' CHECK (
                rarity IN ('common', 'uncommon', 'rare', 'epic', 'legendary')
            ),
            image_data BLOB,
            stock_limit INTEGER CHECK (stock_limit IS NULL OR stock_limit >= 0),
            is_unique INTEGER NOT NULL DEFAULT 1 CHECK (is_unique IN (0, 1)),
            is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
            created_by INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE UNIQUE INDEX IF NOT EXISTS idx_store_items_name_unique
            ON store_items(name COLLATE NOCASE);
        CREATE TABLE IF NOT EXISTS store_purchases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id INTEGER NOT NULL REFERENCES store_items(id) ON DELETE RESTRICT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            cost_gp INTEGER NOT NULL CHECK (cost_gp > 0),
            item_name_snapshot TEXT NOT NULL DEFAULT '',
            request_key TEXT,
            purchased_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_store_purchases_user
            ON store_purchases(user_id, purchased_at DESC);
        CREATE TABLE IF NOT EXISTS store_inventory (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            item_id INTEGER NOT NULL REFERENCES store_items(id) ON DELETE RESTRICT,
            quantity INTEGER NOT NULL DEFAULT 1 CHECK (quantity >= 0),
            acquired_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (user_id, item_id)
        );
        CREATE TABLE IF NOT EXISTS store_loadout (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            slot TEXT NOT NULL CHECK (
                slot IN ('badge', 'title', 'profile_frame', 'profile_background')
            ),
            item_id INTEGER NOT NULL,
            equipped_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (user_id, slot),
            FOREIGN KEY (user_id, item_id)
                REFERENCES store_inventory(user_id, item_id) ON DELETE RESTRICT
        );
        CREATE TABLE IF NOT EXISTS store_inventory_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            actor_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            item_id INTEGER NOT NULL REFERENCES store_items(id) ON DELETE RESTRICT,
            action TEXT NOT NULL CHECK (action IN ('equip', 'unequip')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_store_inventory_events_user
            ON store_inventory_events(user_id, created_at DESC, id DESC);
        CREATE TABLE IF NOT EXISTS reward_transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            submission_id INTEGER NOT NULL
                REFERENCES quest_submissions(id) ON DELETE RESTRICT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            xp_amount INTEGER NOT NULL CHECK (xp_amount >= 0),
            gp_amount INTEGER NOT NULL CHECK (gp_amount >= 0),
            granted_by INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (submission_id, user_id)
        );
        CREATE INDEX IF NOT EXISTS idx_reward_transactions_user
            ON reward_transactions(user_id, created_at DESC);
        """
    )
    store_item_columns = {
        row["name"] for row in connection.execute("PRAGMA table_info(store_items)")
    }
    store_item_migrations = {
        "category": "TEXT NOT NULL DEFAULT 'badge'",
        "rarity": "TEXT NOT NULL DEFAULT 'common'",
        "image_data": "BLOB",
        "stock_limit": "INTEGER",
        "is_unique": "INTEGER NOT NULL DEFAULT 1",
        "updated_at": "TEXT",
    }
    for column, definition in store_item_migrations.items():
        if column not in store_item_columns:
            connection.execute(
                f"ALTER TABLE store_items ADD COLUMN {column} {definition}"
            )
    connection.execute(
        "UPDATE store_items SET updated_at = COALESCE(updated_at, created_at)"
    )
    purchase_columns = {
        row["name"] for row in connection.execute("PRAGMA table_info(store_purchases)")
    }
    if "item_name_snapshot" not in purchase_columns:
        connection.execute(
            "ALTER TABLE store_purchases ADD COLUMN item_name_snapshot "
            "TEXT NOT NULL DEFAULT ''"
        )
    if "request_key" not in purchase_columns:
        connection.execute("ALTER TABLE store_purchases ADD COLUMN request_key TEXT")
    connection.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_store_purchases_request_key
        ON store_purchases(request_key) WHERE request_key IS NOT NULL
        """
    )
    connection.execute(
        """
        UPDATE store_purchases
        SET item_name_snapshot = (
            SELECT name FROM store_items WHERE store_items.id = store_purchases.item_id
        )
        WHERE item_name_snapshot = ''
        """
    )
    connection.execute(
        """
        INSERT OR IGNORE INTO store_inventory (
            user_id, item_id, quantity, acquired_at, updated_at
        )
        SELECT user_id, item_id, COUNT(*), MIN(purchased_at), MAX(purchased_at)
        FROM store_purchases GROUP BY user_id, item_id
        """
    )


def _require_account(
    connection: sqlite3.Connection,
    user_id: int,
    roles: tuple[str, ...],
) -> sqlite3.Row:
    return database._require_account(connection, user_id, roles)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _normalise_due_at(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("A deadline is required.")
    try:
        deadline = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError("The deadline is invalid.") from error
    if deadline.tzinfo is None:
        deadline = deadline.replace(tzinfo=timezone.utc)
    return deadline.astimezone(timezone.utc).isoformat(timespec="seconds").replace(
        "+00:00", "Z"
    )


def _validate_text(value: str, label: str, maximum: int, required: bool = False) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be text.")
    result = value.strip()
    if required and not result:
        raise ValueError(f"{label} is required.")
    if len(result) > maximum:
        raise ValueError(f"{label} must be {maximum} characters or fewer.")
    return result


def _validate_store_image(image_data: bytes | None) -> bytes | None:
    if image_data is None:
        return None
    if not isinstance(image_data, bytes):
        raise ValueError("Reward image must be uploaded as an image file.")
    if not image_data or len(image_data) > _STORE_IMAGE_MAX_BYTES:
        raise ValueError("Reward image must be between 1 byte and 2 MB.")
    try:
        with Image.open(BytesIO(image_data)) as source:
            if source.format not in {"PNG", "JPEG", "WEBP"}:
                raise ValueError("Reward images must be PNG, JPEG, or WebP.")
            if getattr(source, "n_frames", 1) != 1:
                raise ValueError("Animated reward images are not supported.")
            if source.width * source.height > _STORE_IMAGE_MAX_PIXELS:
                raise ValueError("Reward image dimensions are too large.")
            source.load()
            image = source.convert(
                "RGBA" if source.mode in {"RGBA", "LA"} or "transparency" in source.info
                else "RGB"
            )
            image.thumbnail((512, 512), Image.Resampling.LANCZOS)
            output = BytesIO()
            image.save(output, format="PNG", optimize=True)
            return output.getvalue()
    except (OSError, UnidentifiedImageError, Image.DecompressionBombError) as error:
        raise ValueError("Reward image could not be decoded.") from error


def _validate_url(value: str) -> str:
    url = _validate_text(value, "Resource URL", 2048)
    if url:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("Resource links must use http:// or https://.")
    return url


def _new_code() -> str:
    return "".join(secrets.choice(_CODE_ALPHABET) for _ in range(8))


def _unique_code(connection: sqlite3.Connection, table: str) -> str:
    column = "join_code"
    for _ in range(16):
        code = _new_code()
        if connection.execute(
            f"SELECT 1 FROM {table} WHERE {column} = ?", (code,)
        ).fetchone() is None:
            return code
    raise RuntimeError("Unable to generate a unique join code.")


def create_event(
    administrator_id: int,
    title: str,
    description: str,
    organizer_id: int,
    can_manage_quests: bool,
    can_review: bool,
    can_grant_rewards: bool,
    can_view_characters: bool = False,
) -> int:
    title = _validate_text(title, "Event name", 120, required=True)
    description = _validate_text(description, "Description", 2000)
    if not all(
        isinstance(permission, bool)
        for permission in (
            can_manage_quests,
            can_review,
            can_grant_rewards,
            can_view_characters,
        )
    ):
        raise ValueError("Event permissions must be explicitly selected.")
    if can_grant_rewards and not can_review:
        raise ValueError("Reward permission requires result-review permission.")
    with database._write_connection() as connection:
        _require_account(connection, administrator_id, ("administrator",))
        _require_account(connection, organizer_id, ("activity_organizer",))
        cursor = connection.execute(
            """
            INSERT INTO events (
                title, description, join_code, organizer_id,
                can_manage_quests, can_review, can_grant_rewards,
                can_view_characters
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                title,
                description,
                _unique_code(connection, "events"),
                organizer_id,
                int(can_manage_quests),
                int(can_review),
                int(can_grant_rewards),
                int(can_view_characters),
            ),
        )
        return int(cursor.lastrowid)


def update_event_permissions(
    administrator_id: int,
    event_id: int,
    can_manage_quests: bool,
    can_review: bool,
    can_grant_rewards: bool,
    status: str,
    can_view_characters: bool | None = None,
) -> bool:
    if not all(
        isinstance(permission, bool)
        for permission in (
            can_manage_quests,
            can_review,
            can_grant_rewards,
        )
    ):
        raise ValueError("Event permissions must be explicitly selected.")
    if can_view_characters is not None and not isinstance(
        can_view_characters, bool
    ):
        raise ValueError("Character-view permission must be explicitly selected.")
    if can_grant_rewards and not can_review:
        raise ValueError("Reward permission requires result-review permission.")
    if status not in {"open", "closed"}:
        raise ValueError("Select a valid event status.")
    with database._write_connection() as connection:
        _require_account(connection, administrator_id, ("administrator",))
        event = connection.execute(
            "SELECT id, can_view_characters FROM events WHERE id = ?", (event_id,)
        ).fetchone()
        if event is None:
            raise LookupError("Event does not exist.")
        connection.execute(
            """
            UPDATE events
            SET can_manage_quests = ?, can_review = ?, can_grant_rewards = ?,
                can_view_characters = ?, status = ?
            WHERE id = ?
            """,
            (
                int(can_manage_quests),
                int(can_review),
                int(can_grant_rewards),
                int(
                    event["can_view_characters"]
                    if can_view_characters is None
                    else can_view_characters
                ),
                status,
                event_id,
            ),
        )
    return True


def set_quest_active(administrator_id: int, quest_id: int, is_active: bool) -> bool:
    if not isinstance(is_active, bool):
        raise ValueError("Choose whether the quest is active.")
    with database._write_connection() as connection:
        _require_account(connection, administrator_id, ("administrator",))
        cursor = connection.execute(
            "UPDATE quests SET is_active = ?, updated_at = ? WHERE id = ?",
            (int(is_active), _now(), quest_id),
        )
        if cursor.rowcount != 1:
            raise LookupError("Quest does not exist.")
    return True


def list_events(actor_id: int) -> list[sqlite3.Row]:
    with database.closing(database.get_connection()) as connection:
        actor = _require_account(
            connection, actor_id, ("administrator", "activity_organizer")
        )
        where = "" if actor["role"] == "administrator" else "WHERE e.organizer_id = ?"
        parameters: tuple[Any, ...] = () if not where else (actor_id,)
        return connection.execute(
            """
            SELECT e.*, u.full_name AS organizer_name,
                   COUNT(DISTINCT em.user_id) AS participant_count
            FROM events e
            JOIN users u ON u.id = e.organizer_id
            LEFT JOIN event_members em ON em.event_id = e.id
            """
            + where
            + " GROUP BY e.id ORDER BY e.created_at DESC",
            parameters,
        ).fetchall()


def list_approved_organizers(administrator_id: int) -> list[sqlite3.Row]:
    with database.closing(database.get_connection()) as connection:
        _require_account(connection, administrator_id, ("administrator",))
        return connection.execute(
            """
            SELECT id, full_name, email FROM users
            WHERE role = 'activity_organizer' AND is_active = 1
              AND approval_status = 'approved'
            ORDER BY full_name COLLATE NOCASE
            """
        ).fetchall()


def join_event(student_id: int, join_code: str) -> int:
    code = _validate_text(join_code, "Event code", 32, required=True).upper()
    with database._write_connection() as connection:
        _require_account(connection, student_id, ("student",))
        event = connection.execute(
            "SELECT id, status FROM events WHERE join_code = ? COLLATE NOCASE",
            (code,),
        ).fetchone()
        if event is None:
            raise LookupError("No event matches that code.")
        if event["status"] != "open":
            raise ValueError("This event is closed to new participants.")
        try:
            connection.execute(
                "INSERT INTO event_members (event_id, user_id) VALUES (?, ?)",
                (event["id"], student_id),
            )
        except sqlite3.IntegrityError as error:
            raise ValueError("You have already joined this event.") from error
        return int(event["id"])


def create_quest(
    actor_id: int,
    title: str,
    description: str,
    instructions: str,
    objectives: str,
    quest_type: str,
    quest_kind: str,
    difficulty: str,
    due_at: str,
    xp_reward: int,
    gp_reward: int,
    attachment_url: str,
    class_ids: list[int] | tuple[int, ...] = (),
    event_id: int | None = None,
) -> int:
    title = _validate_text(title, "Quest title", 120, required=True)
    description = _validate_text(description, "Description", 3000, required=True)
    instructions = _validate_text(instructions, "Instructions", 5000)
    objectives = _validate_text(objectives, "Objectives", 2000)
    if quest_type not in _QUEST_TYPES:
        raise ValueError("Select a valid quest type.")
    if quest_kind not in _QUEST_KINDS:
        raise ValueError("Select a valid quest category.")
    if difficulty not in _DIFFICULTIES:
        raise ValueError("Select a valid difficulty.")
    if not isinstance(xp_reward, int) or isinstance(xp_reward, bool) or not 0 <= xp_reward <= 100000:
        raise ValueError("XP reward must be between 0 and 100000.")
    if not isinstance(gp_reward, int) or isinstance(gp_reward, bool) or not 0 <= gp_reward <= 100000:
        raise ValueError("GP reward must be between 0 and 100000.")
    deadline = _normalise_due_at(due_at)
    attachment_url = _validate_url(attachment_url)
    unique_class_ids = list(dict.fromkeys(class_ids))
    if any(not isinstance(class_id, int) or isinstance(class_id, bool) for class_id in unique_class_ids):
        raise ValueError("Select valid class targets.")

    with database._write_connection() as connection:
        actor = _require_account(
            connection, actor_id, ("teacher", "activity_organizer")
        )
        if actor["role"] == "teacher":
            if event_id is not None or not unique_class_ids:
                raise ValueError("Choose at least one class owned by you.")
            placeholders = ", ".join("?" for _ in unique_class_ids)
            classes = connection.execute(
                f"""
                SELECT id, status FROM classes
                WHERE teacher_id = ? AND id IN ({placeholders})
                """,
                (actor_id, *unique_class_ids),
            ).fetchall()
            if len(classes) != len(unique_class_ids):
                raise PermissionError("Teachers can only assign quests to their own classes.")
            if any(row["status"] != "open" for row in classes):
                raise ValueError("Quests can only target open classes.")
        else:
            if event_id is None or unique_class_ids:
                raise ValueError("Choose one event assigned to your organizer account.")
            event = connection.execute(
                """
                SELECT id, can_manage_quests, can_grant_rewards, status
                FROM events WHERE id = ? AND organizer_id = ?
                """,
                (event_id, actor_id),
            ).fetchone()
            if event is None or not event["can_manage_quests"]:
                raise PermissionError("You are not authorized to create quests for this event.")
            if event["status"] != "open":
                raise ValueError("This event is closed.")
            if (xp_reward or gp_reward) and not event["can_grant_rewards"]:
                raise PermissionError("This event does not grant reward permissions.")

        cursor = connection.execute(
            """
            INSERT INTO quests (
                title, description, status, creator_id, quest_type, quest_kind,
                difficulty, instructions, objectives, due_at, xp_reward,
                gp_reward, attachment_url, event_id, is_active, updated_at
            ) VALUES (?, ?, 'open', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
            """,
            (
                title,
                description,
                actor_id,
                quest_type,
                quest_kind,
                difficulty,
                instructions,
                objectives,
                deadline,
                xp_reward,
                gp_reward,
                attachment_url,
                event_id,
                _now(),
            ),
        )
        quest_id = int(cursor.lastrowid)
        if unique_class_ids:
            connection.executemany(
                "INSERT INTO quest_classes (quest_id, class_id) VALUES (?, ?)",
                [(quest_id, class_id) for class_id in unique_class_ids],
            )
        return quest_id


def list_teacher_classes_for_quests(teacher_id: int) -> list[sqlite3.Row]:
    return database.list_teacher_classes(teacher_id)


def list_creator_quests(actor_id: int) -> list[sqlite3.Row]:
    with database.closing(database.get_connection()) as connection:
        actor = _require_account(
            connection, actor_id, ("teacher", "activity_organizer")
        )
        return connection.execute(
            """
            SELECT q.*, e.title AS event_title,
                   e.can_review AS event_can_review,
                   e.can_grant_rewards AS event_can_grant_rewards,
                   (SELECT GROUP_CONCAT(c.name, ', ')
                    FROM quest_classes qc JOIN classes c ON c.id = qc.class_id
                    WHERE qc.quest_id = q.id) AS class_names,
                   (SELECT COUNT(*) FROM quest_submissions s
                    WHERE s.quest_id = q.id) AS submission_count,
                   (SELECT COUNT(*) FROM quest_submissions s
                    WHERE s.quest_id = q.id AND s.status = 'completed') AS completed_count
            FROM quests q
            LEFT JOIN events e ON e.id = q.event_id
            WHERE q.creator_id = ? AND q.is_active = 1
            ORDER BY q.created_at DESC, q.id DESC
            """,
            (actor_id,),
        ).fetchall()


def list_student_quests(student_id: int) -> list[dict[str, Any]]:
    with database.closing(database.get_connection()) as connection:
        _require_account(connection, student_id, ("student",))
        rows = connection.execute(
            """
            SELECT q.*, e.title AS event_title,
                   (SELECT GROUP_CONCAT(c.name, ', ')
                    FROM quest_classes qc JOIN classes c ON c.id = qc.class_id
                    JOIN class_members cm ON cm.class_id = c.id
                    WHERE qc.quest_id = q.id AND cm.user_id = ?) AS class_names,
                   (SELECT s.id FROM quest_submissions s
                    WHERE s.quest_id = q.id AND s.student_id = ?) AS individual_submission_id,
                   (SELECT s.status FROM quest_submissions s
                    WHERE s.quest_id = q.id AND s.student_id = ?) AS individual_status,
                   (SELECT tm.team_id FROM quest_team_members tm
                    WHERE tm.quest_id = q.id AND tm.user_id = ?) AS team_id,
                   (SELECT t.name FROM quest_team_members tm
                    JOIN quest_teams t ON t.id = tm.team_id
                    WHERE tm.quest_id = q.id AND tm.user_id = ?) AS team_name,
                   (SELECT t.join_code FROM quest_team_members tm
                    JOIN quest_teams t ON t.id = tm.team_id
                    WHERE tm.quest_id = q.id AND tm.user_id = ?) AS team_join_code,
                   (SELECT s.id FROM quest_team_members tm
                    JOIN quest_submissions s ON s.team_id = tm.team_id
                        AND s.quest_id = tm.quest_id
                    WHERE tm.quest_id = q.id AND tm.user_id = ?) AS team_submission_id,
                   (SELECT s.status FROM quest_team_members tm
                    JOIN quest_submissions s ON s.team_id = tm.team_id
                        AND s.quest_id = tm.quest_id
                    WHERE tm.quest_id = q.id AND tm.user_id = ?) AS team_status
            FROM quests q
            LEFT JOIN events e ON e.id = q.event_id
            WHERE (
                q.is_active = 1
                OR EXISTS (
                    SELECT 1 FROM quest_submissions s
                    WHERE s.quest_id = q.id AND s.student_id = ?
                )
                OR EXISTS (
                    SELECT 1 FROM quest_team_members tm
                    WHERE tm.quest_id = q.id AND tm.user_id = ?
                )
              )
              AND (
                EXISTS (
                    SELECT 1 FROM quest_classes qc
                    JOIN class_members cm ON cm.class_id = qc.class_id
                    WHERE qc.quest_id = q.id AND cm.user_id = ?
                )
                OR EXISTS (
                    SELECT 1 FROM event_members em
                    WHERE em.event_id = q.event_id AND em.user_id = ?
                )
              )
            ORDER BY q.due_at, q.created_at DESC
            """,
            (student_id,) * 12,
        ).fetchall()
        now = _now()
        result: list[dict[str, Any]] = []
        for row in rows:
            quest = dict(row)
            quest["submission_id"] = (
                quest["team_submission_id"] or quest["individual_submission_id"]
            )
            quest["status"] = quest["team_status"] or quest["individual_status"]
            if quest["status"] is None:
                quest["display_status"] = (
                    "overdue"
                    if quest["due_at"] and quest["due_at"] < now
                    else "unaccepted"
                )
            elif quest["status"] == "in_progress" and quest["due_at"] and quest["due_at"] < now:
                quest["display_status"] = "overdue"
            else:
                quest["display_status"] = quest["status"]
            result.append(quest)
        return result


def list_student_quest_targets(student_id: int, quest_id: int) -> list[sqlite3.Row]:
    with database.closing(database.get_connection()) as connection:
        _require_account(connection, student_id, ("student",))
        quest = connection.execute(
            "SELECT id, event_id FROM quests WHERE id = ? AND is_active = 1",
            (quest_id,),
        ).fetchone()
        if quest is None:
            raise LookupError("Quest does not exist.")
        if quest["event_id"] is not None:
            return connection.execute(
                """
                SELECT e.id, e.title AS name, 'event' AS target_type
                FROM events e JOIN event_members em ON em.event_id = e.id
                WHERE e.id = ? AND em.user_id = ?
                """,
                (quest["event_id"], student_id),
            ).fetchall()
        return connection.execute(
            """
            SELECT c.id, c.name, 'class' AS target_type
            FROM quest_classes qc JOIN classes c ON c.id = qc.class_id
            JOIN class_members cm ON cm.class_id = c.id
            WHERE qc.quest_id = ? AND cm.user_id = ?
            ORDER BY c.name
            """,
            (quest_id, student_id),
        ).fetchall()


def _ensure_student_eligible(
    connection: sqlite3.Connection,
    student_id: int,
    quest_id: int,
    require_active: bool = True,
) -> sqlite3.Row:
    quest = connection.execute(
        "SELECT * FROM quests WHERE id = ?", (quest_id,)
    ).fetchone()
    if quest is None:
        raise LookupError("Quest does not exist.")
    if require_active and not quest["is_active"]:
        raise LookupError("Quest is no longer available.")
    if quest["event_id"] is not None:
        eligible = connection.execute(
            "SELECT 1 FROM event_members WHERE event_id = ? AND user_id = ?",
            (quest["event_id"], student_id),
        ).fetchone()
    else:
        eligible = connection.execute(
            """
            SELECT 1 FROM quest_classes qc
            JOIN class_members cm ON cm.class_id = qc.class_id
            WHERE qc.quest_id = ? AND cm.user_id = ?
            LIMIT 1
            """,
            (quest_id, student_id),
        ).fetchone()
    if eligible is None:
        raise PermissionError("This quest is not assigned to one of your classes or events.")
    return quest


def accept_individual_quest(student_id: int, quest_id: int) -> int:
    with database._write_connection() as connection:
        _require_account(connection, student_id, ("student",))
        quest = _ensure_student_eligible(connection, student_id, quest_id)
        if quest["quest_type"] == "group":
            raise ValueError("This is a group quest. Create a team or join one first.")
        try:
            cursor = connection.execute(
                """
                INSERT INTO quest_submissions (quest_id, student_id)
                VALUES (?, ?)
                """,
                (quest_id, student_id),
            )
        except sqlite3.IntegrityError as error:
            raise ValueError("You have already accepted this quest.") from error
        return int(cursor.lastrowid)


def _ensure_no_quest_participation(
    connection: sqlite3.Connection, student_id: int, quest_id: int
) -> None:
    exists = connection.execute(
        """
        SELECT 1 FROM quest_submissions
        WHERE quest_id = ? AND student_id = ?
        UNION ALL
        SELECT 1 FROM quest_team_members
        WHERE quest_id = ? AND user_id = ?
        LIMIT 1
        """,
        (quest_id, student_id, quest_id, student_id),
    ).fetchone()
    if exists:
        raise ValueError("You are already participating in this quest.")


def create_quest_team(
    student_id: int, quest_id: int, target_type: str, target_id: int, name: str
) -> tuple[int, str]:
    name = _validate_text(name, "Team name", 80, required=True)
    if target_type not in {"class", "event"}:
        raise ValueError("Choose a valid team target.")
    with database._write_connection() as connection:
        _require_account(connection, student_id, ("student",))
        quest = _ensure_student_eligible(connection, student_id, quest_id)
        if quest["quest_type"] != "group":
            raise ValueError("Teams are only available for group quests.")
        _ensure_no_quest_participation(connection, student_id, quest_id)
        if target_type == "class":
            valid_target = connection.execute(
                """
                SELECT 1 FROM quest_classes qc
                JOIN class_members cm ON cm.class_id = qc.class_id
                WHERE qc.quest_id = ? AND qc.class_id = ? AND cm.user_id = ?
                """,
                (quest_id, target_id, student_id),
            ).fetchone()
            class_id, event_id = target_id, None
        else:
            valid_target = connection.execute(
                "SELECT 1 FROM event_members WHERE event_id = ? AND user_id = ?",
                (target_id, student_id),
            ).fetchone()
            class_id, event_id = None, target_id
            if quest["event_id"] != target_id:
                valid_target = None
        if valid_target is None:
            raise PermissionError("You cannot create a team for this target.")
        join_code = _unique_code(connection, "quest_teams")
        cursor = connection.execute(
            """
            INSERT INTO quest_teams (quest_id, class_id, event_id, name, join_code, created_by)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (quest_id, class_id, event_id, name, join_code, student_id),
        )
        team_id = int(cursor.lastrowid)
        connection.execute(
            """
            INSERT INTO quest_team_members (team_id, quest_id, user_id)
            VALUES (?, ?, ?)
            """,
            (team_id, quest_id, student_id),
        )
        connection.execute(
            "INSERT INTO quest_submissions (quest_id, team_id) VALUES (?, ?)",
            (quest_id, team_id),
        )
        return team_id, join_code


def join_quest_team(student_id: int, quest_id: int, join_code: str) -> int:
    code = _validate_text(join_code, "Team code", 32, required=True).upper()
    with database._write_connection() as connection:
        _require_account(connection, student_id, ("student",))
        quest = _ensure_student_eligible(connection, student_id, quest_id)
        if quest["quest_type"] != "group":
            raise ValueError("This quest does not use teams.")
        _ensure_no_quest_participation(connection, student_id, quest_id)
        team = connection.execute(
            """
            SELECT t.*, s.status AS submission_status
            FROM quest_teams t JOIN quest_submissions s
              ON s.team_id = t.id AND s.quest_id = t.quest_id
            WHERE t.quest_id = ? AND t.join_code = ? COLLATE NOCASE
            """,
            (quest_id, code),
        ).fetchone()
        if team is None:
            raise LookupError("No team matches that code for this quest.")
        if team["submission_status"] != "in_progress":
            raise ValueError("This team is no longer accepting members.")
        if team["class_id"] is not None:
            eligible = connection.execute(
                "SELECT 1 FROM class_members WHERE class_id = ? AND user_id = ?",
                (team["class_id"], student_id),
            ).fetchone()
        else:
            eligible = connection.execute(
                "SELECT 1 FROM event_members WHERE event_id = ? AND user_id = ?",
                (team["event_id"], student_id),
            ).fetchone()
        if eligible is None:
            raise PermissionError("You are not a member of this team's class or event.")
        connection.execute(
            """
            INSERT INTO quest_team_members (team_id, quest_id, user_id)
            VALUES (?, ?, ?)
            """,
            (team["id"], quest_id, student_id),
        )
        return int(team["id"])


def _student_submission(
    connection: sqlite3.Connection, student_id: int, quest_id: int
) -> sqlite3.Row:
    submission = connection.execute(
        """
        SELECT s.* FROM quest_submissions s
        WHERE s.quest_id = ? AND s.student_id = ?
        UNION ALL
        SELECT s.* FROM quest_submissions s
        JOIN quest_team_members tm ON tm.team_id = s.team_id AND tm.quest_id = s.quest_id
        WHERE s.quest_id = ? AND tm.user_id = ?
        LIMIT 1
        """,
        (quest_id, student_id, quest_id, student_id),
    ).fetchone()
    if submission is None:
        raise PermissionError("Accept this quest or join its team before submitting.")
    return submission


def submit_quest(
    student_id: int, quest_id: int, submission_text: str, submission_url: str = ""
) -> bool:
    submission_text = _validate_text(submission_text, "Submission", 10000)
    submission_url = _validate_url(submission_url)
    if not submission_text and not submission_url:
        raise ValueError("Provide submission text or a link to your work.")
    with database._write_connection() as connection:
        _require_account(connection, student_id, ("student",))
        _ensure_student_eligible(
            connection, student_id, quest_id, require_active=False
        )
        submission = _student_submission(connection, student_id, quest_id)
        if submission["status"] != "in_progress":
            raise ValueError("Only work in progress can be submitted.")
        connection.execute(
            """
            UPDATE quest_submissions
            SET status = 'submitted', submission_text = ?, submission_url = ?,
                submitted_at = ?, feedback = '', score = NULL,
                reviewed_by = NULL, reviewed_at = NULL
            WHERE id = ?
            """,
            (submission_text, submission_url, _now(), submission["id"]),
        )
    return True


def get_student_submission_detail(
    student_id: int, quest_id: int
) -> sqlite3.Row:
    with database.closing(database.get_connection()) as connection:
        _require_account(connection, student_id, ("student",))
        _ensure_student_eligible(
            connection, student_id, quest_id, require_active=False
        )
        return _student_submission(connection, student_id, quest_id)


def _require_quest_reviewer(
    connection: sqlite3.Connection, actor_id: int, quest_id: int
) -> tuple[sqlite3.Row, sqlite3.Row]:
    actor = _require_account(
        connection, actor_id, ("teacher", "activity_organizer")
    )
    quest = connection.execute(
        "SELECT * FROM quests WHERE id = ? AND creator_id = ?",
        (quest_id, actor_id),
    ).fetchone()
    if quest is None:
        raise PermissionError("You can only review quests created by your account.")
    if actor["role"] == "teacher":
        valid = connection.execute(
            """
            SELECT 1 FROM quest_classes qc JOIN classes c ON c.id = qc.class_id
            WHERE qc.quest_id = ? AND c.teacher_id = ? LIMIT 1
            """,
            (quest_id, actor_id),
        ).fetchone()
        if valid is None:
            raise PermissionError("You do not manage a class assigned to this quest.")
    else:
        event = connection.execute(
            """
            SELECT can_review, can_grant_rewards FROM events
            WHERE id = ? AND organizer_id = ?
            """,
            (quest["event_id"], actor_id),
        ).fetchone()
        if event is None or not event["can_review"]:
            raise PermissionError("You are not authorized to review this event quest.")
        if (quest["xp_reward"] or quest["gp_reward"]) and not event["can_grant_rewards"]:
            raise PermissionError("This event does not grant reward permissions.")
    return actor, quest


def list_quest_submissions(
    actor_id: int, quest_id: int
) -> list[sqlite3.Row | dict[str, Any]]:
    with database.closing(database.get_connection()) as connection:
        _require_quest_reviewer(connection, actor_id, quest_id)
        submissions = list(connection.execute(
            """
            SELECT s.*, u.full_name AS student_name, t.name AS team_name,
                   COALESCE(
                     (SELECT GROUP_CONCAT(member.full_name, ', ')
                      FROM quest_team_members tm
                      JOIN users member ON member.id = tm.user_id
                      WHERE tm.team_id = t.id),
                     u.full_name
                   ) AS participant_names
            FROM quest_submissions s
            LEFT JOIN users u ON u.id = s.student_id
            LEFT JOIN quest_teams t ON t.id = s.team_id
            WHERE s.quest_id = ?
            ORDER BY CASE s.status
                WHEN 'submitted' THEN 0 WHEN 'in_progress' THEN 1 ELSE 2 END,
                s.submitted_at DESC, s.accepted_at DESC
            """,
            (quest_id,),
        ).fetchall())
        quest = connection.execute(
            "SELECT event_id, due_at FROM quests WHERE id = ?", (quest_id,)
        ).fetchone()
        known_users: set[int] = set()
        for submission in submissions:
            if submission["student_id"] is not None:
                known_users.add(int(submission["student_id"]))
            elif submission["team_id"] is not None:
                known_users.update(
                    int(row["user_id"])
                    for row in connection.execute(
                        """
                        SELECT user_id FROM quest_team_members
                        WHERE team_id = ? AND quest_id = ?
                        """,
                        (submission["team_id"], quest_id),
                    )
                )
        if quest["event_id"] is None:
            targets = connection.execute(
                """
                SELECT DISTINCT u.id, u.full_name
                FROM quest_classes qc
                JOIN class_members cm ON cm.class_id = qc.class_id
                JOIN users u ON u.id = cm.user_id
                WHERE qc.quest_id = ? AND u.role = 'student'
                  AND u.is_active = 1 AND u.approval_status = 'approved'
                ORDER BY u.full_name COLLATE NOCASE
                """,
                (quest_id,),
            ).fetchall()
        else:
            targets = connection.execute(
                """
                SELECT u.id, u.full_name
                FROM event_members em JOIN users u ON u.id = em.user_id
                WHERE em.event_id = ? AND u.role = 'student'
                  AND u.is_active = 1 AND u.approval_status = 'approved'
                ORDER BY u.full_name COLLATE NOCASE
                """,
                (quest["event_id"],),
            ).fetchall()
        overdue = bool(quest["due_at"] and quest["due_at"] < _now())
        for target in targets:
            user_id = int(target["id"])
            if user_id not in known_users:
                submissions.append(
                    {
                        "id": None,
                        "quest_id": quest_id,
                        "student_id": user_id,
                        "team_id": None,
                        "status": "overdue" if overdue else "unaccepted",
                        "submission_text": "",
                        "submission_url": "",
                        "accepted_at": None,
                        "submitted_at": None,
                        "score": None,
                        "feedback": "",
                        "reviewed_by": None,
                        "reviewed_at": None,
                        "completed_at": None,
                        "student_name": target["full_name"],
                        "team_name": None,
                        "participant_names": target["full_name"],
                    }
                )
        return submissions


def review_submission(
    actor_id: int,
    submission_id: int,
    approve: bool,
    score: float,
    feedback: str,
) -> list[sqlite3.Row]:
    if not isinstance(approve, bool):
        raise ValueError("A review decision is required.")
    if not isinstance(score, (int, float)) or isinstance(score, bool) or not 0 <= score <= 100:
        raise ValueError("Score must be between 0 and 100.")
    feedback = _validate_text(feedback, "Feedback", 3000)
    with database._write_connection() as connection:
        submission = connection.execute(
            """
            SELECT id, quest_id, student_id, team_id, status
            FROM quest_submissions WHERE id = ?
            """,
            (submission_id,),
        ).fetchone()
        if submission is None:
            raise LookupError("Submission does not exist.")
        _, quest = _require_quest_reviewer(
            connection, actor_id, int(submission["quest_id"])
        )
        if submission["status"] != "submitted":
            raise ValueError("Only submitted work can be reviewed.")
        if approve:
            connection.execute(
                """
                UPDATE quest_submissions
                SET status = 'completed', score = ?, feedback = ?, reviewed_by = ?,
                    reviewed_at = ?, completed_at = ?
                WHERE id = ?
                """,
                (score, feedback, actor_id, _now(), _now(), submission_id),
            )
            if submission["student_id"] is not None:
                recipient_ids = [int(submission["student_id"])]
            else:
                recipient_ids = [
                    int(row["user_id"])
                    for row in connection.execute(
                        """
                        SELECT user_id FROM quest_team_members
                        WHERE team_id = ? AND quest_id = ? ORDER BY user_id
                        """,
                        (
                            connection.execute(
                                "SELECT team_id FROM quest_submissions WHERE id = ?",
                                (submission_id,),
                            ).fetchone()["team_id"],
                            submission["quest_id"],
                        ),
                    )
                ]
            for user_id in recipient_ids:
                connection.execute(
                    """
                    INSERT INTO reward_transactions (
                        submission_id, user_id, xp_amount, gp_amount, granted_by
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        submission_id,
                        user_id,
                        quest["xp_reward"],
                        quest["gp_reward"],
                        actor_id,
                    ),
                )
                profile = connection.execute(
                    "SELECT total_xp, total_gp FROM player_profiles WHERE user_id = ?",
                    (user_id,),
                ).fetchone()
                old_xp = int(profile["total_xp"]) if profile else 0
                old_gp = int(profile["total_gp"]) if profile else 0
                total_xp = old_xp + int(quest["xp_reward"])
                total_gp = old_gp + int(quest["gp_reward"])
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
                    (user_id, total_xp, total_gp, total_xp // 100 + 1, _now()),
                )
                import achievement_service

                achievement_service.evaluate_player_achievements(
                    connection, user_id
                )
        else:
            connection.execute(
                """
                UPDATE quest_submissions
                SET status = 'in_progress', score = ?, feedback = ?, reviewed_by = ?,
                    reviewed_at = ?, completed_at = NULL
                WHERE id = ?
                """,
                (score, feedback, actor_id, _now(), submission_id),
            )
        return connection.execute(
            """
            SELECT rt.user_id, u.full_name, rt.xp_amount, rt.gp_amount
            FROM reward_transactions rt JOIN users u ON u.id = rt.user_id
            WHERE rt.submission_id = ? ORDER BY rt.user_id
            """,
            (submission_id,),
        ).fetchall()


def get_player_profile(user_id: int) -> dict[str, int]:
    with database.closing(database.get_connection()) as connection:
        _require_account(connection, user_id, ("administrator", "teacher", "activity_organizer", "student"))
        row = connection.execute(
            "SELECT total_xp, total_gp, level FROM player_profiles WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        if row is None:
            return {"total_xp": 0, "total_gp": 0, "level": 1}
        return dict(row)


def list_reward_transactions(user_id: int) -> list[sqlite3.Row]:
    with database.closing(database.get_connection()) as connection:
        _require_account(connection, user_id, ("administrator", "teacher", "activity_organizer", "student"))
        return connection.execute(
            """
            SELECT * FROM (
                SELECT rt.id, rt.submission_id, NULL AS attempt_id, rt.user_id,
                       rt.xp_amount, rt.gp_amount, rt.granted_by, rt.created_at,
                       'Quest' AS reward_type, q.title AS reward_title,
                       q.title AS quest_title,
                       u.full_name AS granted_by_name
                FROM reward_transactions rt
                JOIN quest_submissions s ON s.id = rt.submission_id
                JOIN quests q ON q.id = s.quest_id
                JOIN users u ON u.id = rt.granted_by
                WHERE rt.user_id = ?
                UNION ALL
                SELECT qr.id, NULL AS submission_id, qr.attempt_id, qr.user_id,
                       qr.xp_amount, qr.gp_amount, qr.granted_by, qr.created_at,
                       CASE q.game_type
                           WHEN 'memory_match' THEN 'Memory Match'
                           WHEN 'dungeon_challenge' THEN 'Dungeon Challenge'
                           ELSE 'Quiz Battle'
                       END AS reward_type,
                       q.title AS reward_title,
                       q.title AS quest_title,
                       grantor.full_name AS granted_by_name
                FROM quiz_reward_transactions qr
                JOIN quiz_attempts a ON a.id = qr.attempt_id
                JOIN quizzes q ON q.id = a.quiz_id
                JOIN users grantor ON grantor.id = qr.granted_by
                WHERE qr.user_id = ?
                UNION ALL
                SELECT kr.id, NULL AS submission_id, NULL AS attempt_id, kr.user_id,
                       kr.xp_amount, kr.gp_amount, kr.granted_by, kr.created_at,
                       'Kindness Journey' AS reward_type,
                       a.title AS reward_title,
                       a.title AS quest_title,
                       grantor.full_name AS granted_by_name
                FROM kindness_reward_transactions kr
                JOIN kindness_activity_registrations r ON r.id = kr.registration_id
                JOIN kindness_activities a ON a.id = r.activity_id
                JOIN users grantor ON grantor.id = kr.granted_by
                WHERE kr.user_id = ?
            )
            ORDER BY created_at DESC, id DESC LIMIT 50
            """,
            (user_id, user_id, user_id),
        ).fetchall()


def list_admin_reward_transactions(
    administrator_id: int,
) -> list[sqlite3.Row]:
    with database.closing(database.get_connection()) as connection:
        _require_account(connection, administrator_id, ("administrator",))
        return connection.execute(
            """
            SELECT * FROM (
                SELECT rt.id, 'Quest' AS reward_type, q.title AS reward_title,
                       q.title AS quest_title,
                       recipient.full_name AS recipient_name,
                       rt.xp_amount, rt.gp_amount,
                       grantor.full_name AS granted_by_name, rt.created_at
                FROM reward_transactions rt
                JOIN quest_submissions s ON s.id = rt.submission_id
                JOIN quests q ON q.id = s.quest_id
                JOIN users recipient ON recipient.id = rt.user_id
                JOIN users grantor ON grantor.id = rt.granted_by
                UNION ALL
                SELECT qr.id,
                       CASE q.game_type
                           WHEN 'memory_match' THEN 'Memory Match'
                           WHEN 'dungeon_challenge' THEN 'Dungeon Challenge'
                           ELSE 'Quiz Battle'
                       END AS reward_type,
                       q.title AS reward_title,
                       q.title AS quest_title,
                       recipient.full_name AS recipient_name,
                       qr.xp_amount, qr.gp_amount,
                       grantor.full_name AS granted_by_name, qr.created_at
                FROM quiz_reward_transactions qr
                JOIN quiz_attempts a ON a.id = qr.attempt_id
                JOIN quizzes q ON q.id = a.quiz_id
                JOIN users recipient ON recipient.id = qr.user_id
                JOIN users grantor ON grantor.id = qr.granted_by
                UNION ALL
                SELECT kr.id, 'Kindness Journey' AS reward_type,
                       a.title AS reward_title,
                       a.title AS quest_title,
                       recipient.full_name AS recipient_name,
                       kr.xp_amount, kr.gp_amount,
                       grantor.full_name AS granted_by_name, kr.created_at
                FROM kindness_reward_transactions kr
                JOIN kindness_activity_registrations r ON r.id = kr.registration_id
                JOIN kindness_activities a ON a.id = r.activity_id
                JOIN users recipient ON recipient.id = kr.user_id
                JOIN users grantor ON grantor.id = kr.granted_by
            )
            ORDER BY created_at DESC, id DESC LIMIT 200
            """
        ).fetchall()


def _validate_store_item_fields(
    name: str,
    description: str,
    cost_gp: int,
    category: str,
    rarity: str,
    stock_limit: int | None,
    is_unique: bool,
    is_active: bool,
    image_data: bytes | None,
) -> tuple[str, str, int, str, str, int | None, bool, bool, bytes | None]:
    name = _validate_text(name, "Item name", 120, required=True)
    description = _validate_text(description, "Item description", 2000)
    if not isinstance(cost_gp, int) or isinstance(cost_gp, bool) or cost_gp < 1:
        raise ValueError("Item price must be at least 1 GP.")
    if not isinstance(category, str) or category not in _STORE_CATEGORIES:
        raise ValueError("Choose a supported reward category.")
    if not isinstance(rarity, str) or rarity not in _STORE_RARITIES:
        raise ValueError("Choose a supported rarity.")
    if stock_limit is not None and (
        not isinstance(stock_limit, int)
        or isinstance(stock_limit, bool)
        or stock_limit < 0
    ):
        raise ValueError("Stock must be a non-negative number or unlimited.")
    if not isinstance(is_unique, bool) or not isinstance(is_active, bool):
        raise ValueError("Item ownership and sale status must be selected.")
    image_data = _validate_store_image(image_data)
    return (
        name,
        description,
        cost_gp,
        category,
        rarity,
        stock_limit,
        is_unique,
        is_active,
        image_data,
    )


def create_store_item(
    administrator_id: int,
    name: str,
    description: str,
    cost_gp: int,
    *,
    category: str = "badge",
    rarity: str = "common",
    image_data: bytes | None = None,
    stock_limit: int | None = None,
    is_unique: bool = True,
) -> int:
    (
        name,
        description,
        cost_gp,
        category,
        rarity,
        stock_limit,
        is_unique,
        _,
        image_data,
    ) = _validate_store_item_fields(
        name,
        description,
        cost_gp,
        category,
        rarity,
        stock_limit,
        is_unique,
        True,
        image_data,
    )
    with database._write_connection() as connection:
        _require_account(connection, administrator_id, ("administrator",))
        cursor = connection.execute(
            """
            INSERT INTO store_items (
                name, description, cost_gp, category, rarity, image_data,
                stock_limit, is_unique, created_by
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                name,
                description,
                cost_gp,
                category,
                rarity,
                image_data,
                stock_limit,
                int(is_unique),
                administrator_id,
            ),
        )
        return int(cursor.lastrowid)


def update_store_item(
    administrator_id: int,
    item_id: int,
    name: str,
    description: str,
    cost_gp: int,
    *,
    category: str,
    rarity: str,
    image_data: bytes | None = None,
    remove_image: bool = False,
    stock_limit: int | None = None,
    is_unique: bool = True,
    is_active: bool = True,
) -> bool:
    if not isinstance(remove_image, bool):
        raise ValueError("Image removal must be selected.")
    if remove_image and image_data is not None:
        raise ValueError("Upload an image or remove the current image, not both.")
    (
        name,
        description,
        cost_gp,
        category,
        rarity,
        stock_limit,
        is_unique,
        is_active,
        image_data,
    ) = _validate_store_item_fields(
        name,
        description,
        cost_gp,
        category,
        rarity,
        stock_limit,
        is_unique,
        is_active,
        image_data,
    )
    with database._write_connection() as connection:
        _require_account(connection, administrator_id, ("administrator",))
        existing_item = connection.execute(
            "SELECT category FROM store_items WHERE id = ?", (item_id,)
        ).fetchone()
        if existing_item is None:
            raise LookupError("Store item does not exist.")
        if existing_item["category"] != category:
            new_slot = _STORE_EQUIPMENT_SLOTS.get(category)
            equipped_rows = connection.execute(
                "SELECT user_id, slot FROM store_loadout WHERE item_id = ?",
                (item_id,),
            ).fetchall()
            for equipped in equipped_rows:
                if equipped["slot"] != new_slot:
                    connection.execute(
                        "DELETE FROM store_loadout WHERE user_id = ? AND slot = ?",
                        (equipped["user_id"], equipped["slot"]),
                    )
                    connection.execute(
                        """
                        INSERT INTO store_inventory_events (
                            actor_id, user_id, item_id, action
                        ) VALUES (?, ?, ?, 'unequip')
                        """,
                        (administrator_id, equipped["user_id"], item_id),
                    )
        image_clause = ""
        parameters: list[Any] = [
            name,
            description,
            cost_gp,
            category,
            rarity,
            stock_limit,
            int(is_unique),
            int(is_active),
            _now(),
        ]
        if image_data is not None or remove_image:
            image_clause = ", image_data = ?"
            parameters.append(None if remove_image else image_data)
        parameters.append(item_id)
        connection.execute(
            """
            UPDATE store_items SET
                name = ?, description = ?, cost_gp = ?, category = ?, rarity = ?,
                stock_limit = ?, is_unique = ?, is_active = ?, updated_at = ?
            """
            + image_clause
            + " WHERE id = ?",
            parameters,
        )
    return True


def delete_store_item(administrator_id: int, item_id: int) -> bool:
    with database._write_connection() as connection:
        _require_account(connection, administrator_id, ("administrator",))
        if connection.execute(
            "SELECT 1 FROM store_items WHERE id = ?", (item_id,)
        ).fetchone() is None:
            raise LookupError("Store item does not exist.")
        if connection.execute(
            "SELECT 1 FROM store_purchases WHERE item_id = ? LIMIT 1", (item_id,)
        ).fetchone():
            raise ValueError(
                "Items with transaction history cannot be deleted; hide them instead."
            )
        connection.execute("DELETE FROM store_items WHERE id = ?", (item_id,))
    return True


def set_store_item_active(
    administrator_id: int, item_id: int, is_active: bool
) -> bool:
    if not isinstance(is_active, bool):
        raise ValueError("Choose whether the item is available.")
    with database._write_connection() as connection:
        _require_account(connection, administrator_id, ("administrator",))
        cursor = connection.execute(
            "UPDATE store_items SET is_active = ?, updated_at = ? WHERE id = ?",
            (int(is_active), _now(), item_id),
        )
        if cursor.rowcount != 1:
            raise LookupError("Store item does not exist.")
    return True


def list_store_items(actor_id: int) -> list[sqlite3.Row]:
    with database.closing(database.get_connection()) as connection:
        actor = _require_account(connection, actor_id, ("administrator", "student"))
        return connection.execute(
            """
            SELECT i.*,
                   COALESCE(inv.quantity, 0) AS owned_count,
                   (SELECT COUNT(*) FROM store_purchases p
                    WHERE p.item_id = i.id) AS total_purchases,
                   CASE WHEN i.stock_limit IS NULL THEN NULL
                        ELSE MAX(0, i.stock_limit - (
                            SELECT COUNT(*) FROM store_purchases p
                            WHERE p.item_id = i.id
                        ))
                   END AS available_stock
            FROM store_items i
            LEFT JOIN store_inventory inv
                ON inv.item_id = i.id AND inv.user_id = ?
            """
            + " ORDER BY i.is_active DESC, i.name COLLATE NOCASE",
            (actor_id,),
        ).fetchall()


def purchase_store_item(
    student_id: int, item_id: int, request_key: str | None = None
) -> int:
    if request_key is not None and (
        not isinstance(request_key, str) or not 16 <= len(request_key) <= 128
    ):
        raise ValueError("Purchase request key is invalid.")
    with database._write_connection() as connection:
        _require_account(connection, student_id, ("student",))
        if request_key is not None:
            previous_purchase = connection.execute(
                """
                SELECT id, user_id, item_id
                FROM store_purchases WHERE request_key = ?
                """,
                (request_key,),
            ).fetchone()
            if previous_purchase is not None:
                if int(previous_purchase["user_id"]) != student_id:
                    raise PermissionError("Purchase request belongs to another account.")
                if int(previous_purchase["item_id"]) != item_id:
                    raise ValueError("Purchase request key has already been used.")
                return int(previous_purchase["id"])
        item = connection.execute(
            """
            SELECT id, name, cost_gp, stock_limit, is_unique, category
            FROM store_items WHERE id = ? AND is_active = 1
            """,
            (item_id,),
        ).fetchone()
        if item is None:
            raise LookupError("This store item is unavailable.")
        total_purchases = int(
            connection.execute(
                "SELECT COUNT(*) FROM store_purchases WHERE item_id = ?",
                (item_id,),
            ).fetchone()[0]
        )
        if item["stock_limit"] is not None and total_purchases >= item["stock_limit"]:
            raise ValueError("This reward is sold out.")
        profile = connection.execute(
            "SELECT total_gp FROM player_profiles WHERE user_id = ?",
            (student_id,),
        ).fetchone()
        balance = int(profile["total_gp"]) if profile else 0
        if balance < item["cost_gp"]:
            raise ValueError("Not enough GP to purchase this item.")
        inventory = connection.execute(
            """
            SELECT quantity FROM store_inventory
            WHERE user_id = ? AND item_id = ?
            """,
            (student_id, item_id),
        ).fetchone()
        if bool(item["is_unique"]) and inventory and int(inventory["quantity"]) > 0:
            raise ValueError("You already own this one-time reward.")
        updated = connection.execute(
            """
            UPDATE player_profiles
            SET total_gp = total_gp - ?, updated_at = ?
            WHERE user_id = ? AND total_gp >= ?
            """,
            (item["cost_gp"], _now(), student_id, item["cost_gp"]),
        )
        if updated.rowcount != 1:
            raise ValueError("Not enough GP to purchase this item.")
        cursor = connection.execute(
            """
            INSERT INTO store_purchases (
                item_id, user_id, cost_gp, item_name_snapshot, request_key
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (
                item_id,
                student_id,
                item["cost_gp"],
                item["name"],
                request_key,
            ),
        )
        connection.execute(
            """
            INSERT INTO store_inventory (user_id, item_id, quantity, acquired_at, updated_at)
            VALUES (?, ?, 1, ?, ?)
            ON CONFLICT(user_id, item_id) DO UPDATE SET
                quantity = store_inventory.quantity + 1,
                updated_at = excluded.updated_at
            """,
            (student_id, item_id, _now(), _now()),
        )
        return int(cursor.lastrowid)


def list_store_inventory(student_id: int) -> list[sqlite3.Row]:
    with database.closing(database.get_connection()) as connection:
        _require_account(connection, student_id, ("student",))
        return connection.execute(
            """
            SELECT i.*, inv.quantity, loadout.slot AS equipped_slot,
                   (SELECT p.cost_gp FROM store_purchases p
                    WHERE p.user_id = inv.user_id AND p.item_id = inv.item_id
                    ORDER BY p.id DESC LIMIT 1) AS last_paid_gp
            FROM store_inventory inv
            JOIN store_items i ON i.id = inv.item_id
            LEFT JOIN store_loadout loadout
              ON loadout.user_id = inv.user_id AND loadout.item_id = inv.item_id
            WHERE inv.user_id = ? AND inv.quantity > 0
            ORDER BY i.category, i.name COLLATE NOCASE
            """,
            (student_id,),
        ).fetchall()


def equip_store_item(student_id: int, item_id: int) -> bool:
    with database._write_connection() as connection:
        _require_account(connection, student_id, ("student",))
        item = connection.execute(
            """
            SELECT i.category FROM store_inventory inv
            JOIN store_items i ON i.id = inv.item_id
            WHERE inv.user_id = ? AND inv.item_id = ? AND inv.quantity > 0
            """,
            (student_id, item_id),
        ).fetchone()
        if item is None:
            raise PermissionError("You must own this reward before equipping it.")
        slot = _STORE_EQUIPMENT_SLOTS.get(item["category"])
        if slot is None:
            raise ValueError("This reward category cannot be equipped.")
        current = connection.execute(
            "SELECT item_id FROM store_loadout WHERE user_id = ? AND slot = ?",
            (student_id, slot),
        ).fetchone()
        if current and int(current["item_id"]) == item_id:
            return True
        if current:
            connection.execute(
                """
                INSERT INTO store_inventory_events (actor_id, user_id, item_id, action)
                VALUES (?, ?, ?, 'unequip')
                """,
                (student_id, student_id, current["item_id"]),
            )
        connection.execute(
            """
            INSERT INTO store_loadout (user_id, slot, item_id, equipped_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id, slot) DO UPDATE SET
                item_id = excluded.item_id,
                equipped_at = excluded.equipped_at
            """,
            (student_id, slot, item_id, _now()),
        )
        connection.execute(
            """
            INSERT INTO store_inventory_events (actor_id, user_id, item_id, action)
            VALUES (?, ?, ?, 'equip')
            """,
            (student_id, student_id, item_id),
        )
    return True


def unequip_store_item(student_id: int, slot: str) -> bool:
    if slot not in set(_STORE_EQUIPMENT_SLOTS.values()):
        raise ValueError("Choose a supported equipment slot.")
    with database._write_connection() as connection:
        _require_account(connection, student_id, ("student",))
        equipped = connection.execute(
            "SELECT item_id FROM store_loadout WHERE user_id = ? AND slot = ?",
            (student_id, slot),
        ).fetchone()
        if equipped is None:
            return False
        connection.execute(
            "DELETE FROM store_loadout WHERE user_id = ? AND slot = ?",
            (student_id, slot),
        )
        connection.execute(
            """
            INSERT INTO store_inventory_events (actor_id, user_id, item_id, action)
            VALUES (?, ?, ?, 'unequip')
            """,
            (student_id, student_id, equipped["item_id"]),
        )
    return True


def list_store_purchases(actor_id: int) -> list[sqlite3.Row]:
    with database.closing(database.get_connection()) as connection:
        actor = _require_account(connection, actor_id, ("administrator", "student"))
        where = "" if actor["role"] == "administrator" else "WHERE p.user_id = ?"
        parameters: tuple[Any, ...] = () if not where else (actor_id,)
        return connection.execute(
            """
            SELECT p.*, COALESCE(NULLIF(p.item_name_snapshot, ''), i.name) AS item_name,
                   i.category, u.full_name AS buyer_name
            FROM store_purchases p
            JOIN store_items i ON i.id = p.item_id
            JOIN users u ON u.id = p.user_id
            """
            + where
            + " ORDER BY p.purchased_at DESC, p.id DESC LIMIT 200",
            parameters,
        ).fetchall()


def list_store_inventory_events(student_id: int) -> list[sqlite3.Row]:
    with database.closing(database.get_connection()) as connection:
        _require_account(connection, student_id, ("student",))
        return connection.execute(
            """
            SELECT e.*, i.name AS item_name
            FROM store_inventory_events e
            JOIN store_items i ON i.id = e.item_id
            WHERE e.user_id = ?
            ORDER BY e.created_at DESC, e.id DESC LIMIT 100
            """,
            (student_id,),
        ).fetchall()


def list_admin_quest_overview(administrator_id: int) -> list[sqlite3.Row]:
    with database.closing(database.get_connection()) as connection:
        _require_account(connection, administrator_id, ("administrator",))
        return connection.execute(
            """
            SELECT q.id, q.title, q.status, q.quest_type, q.quest_kind, q.difficulty,
                   q.due_at, q.xp_reward, q.gp_reward, q.created_at, q.is_active,
                   u.full_name AS creator_name, u.role AS creator_role,
                   e.title AS event_title,
                   (SELECT GROUP_CONCAT(c.name, ', ')
                    FROM quest_classes qc JOIN classes c ON c.id = qc.class_id
                    WHERE qc.quest_id = q.id) AS class_names,
                   (SELECT COUNT(*) FROM quest_submissions s
                    WHERE s.quest_id = q.id) AS submission_count,
                   (SELECT COUNT(*) FROM quest_submissions s
                    WHERE s.quest_id = q.id AND s.status = 'completed') AS completed_count,
                   (SELECT COALESCE(SUM(rt.xp_amount), 0)
                    FROM reward_transactions rt
                    JOIN quest_submissions s ON s.id = rt.submission_id
                    WHERE s.quest_id = q.id) AS xp_awarded,
                   (SELECT COALESCE(SUM(rt.gp_amount), 0)
                    FROM reward_transactions rt
                    JOIN quest_submissions s ON s.id = rt.submission_id
                    WHERE s.quest_id = q.id) AS gp_awarded
            FROM quests q
            LEFT JOIN users u ON u.id = q.creator_id
            LEFT JOIN events e ON e.id = q.event_id
            ORDER BY q.created_at DESC, q.id DESC
            """
        ).fetchall()
