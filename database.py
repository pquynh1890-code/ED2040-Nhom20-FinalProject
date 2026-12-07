from __future__ import annotations

from contextlib import closing, contextmanager
import os
import re
import secrets
import sqlite3
from pathlib import Path
from typing import Iterator


DATABASE_PATH = Path(
    os.getenv("EDUQUEST_DATABASE_PATH", str(Path(__file__).parent / "eduquest.db"))
).expanduser()
USER_ROLES = ("administrator", "teacher", "activity_organizer", "student")
PUBLIC_REGISTRATION_ROLES = ("student", "teacher", "activity_organizer")


def get_connection() -> sqlite3.Connection:
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


@contextmanager
def _write_connection() -> Iterator[sqlite3.Connection]:
    connection = get_connection()
    try:
        connection.execute("BEGIN IMMEDIATE")
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database() -> None:
    with closing(get_connection()) as connection:
        with connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS classes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    class_code TEXT,
                    description TEXT NOT NULL DEFAULT '',
                    subject TEXT NOT NULL DEFAULT '',
                    school_year TEXT NOT NULL DEFAULT '',
                    teacher_id INTEGER REFERENCES users(id) ON DELETE RESTRICT,
                    join_code TEXT,
                    status TEXT NOT NULL DEFAULT 'closed'
                        CHECK (status IN ('open', 'closed')),
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS characters (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    class_name TEXT NOT NULL DEFAULT '',
                    level INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS quests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'Chưa bắt đầu',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    email TEXT NOT NULL UNIQUE,
                    full_name TEXT NOT NULL,
                    username TEXT,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL CHECK (
                        role IN (
                            'administrator',
                            'teacher',
                            'activity_organizer',
                            'student'
                        )
                    ),
                    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
            existing_columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(users)").fetchall()
            }
            registration_columns = {
                "username": "TEXT",
                "approval_status": (
                    "TEXT NOT NULL DEFAULT 'approved' "
                    "CHECK (approval_status IN ('pending', 'approved', 'rejected'))"
                ),
                "student_number": "TEXT NOT NULL DEFAULT ''",
                "faculty": "TEXT NOT NULL DEFAULT ''",
                "teacher_number": "TEXT NOT NULL DEFAULT ''",
                "organization_name": "TEXT NOT NULL DEFAULT ''",
                "representative_name": "TEXT NOT NULL DEFAULT ''",
                "phone_number": "TEXT NOT NULL DEFAULT ''",
                "reviewed_at": "TEXT",
                "reviewed_by": "INTEGER",
            }
            for column, definition in registration_columns.items():
                if column not in existing_columns:
                    connection.execute(
                        f"ALTER TABLE users ADD COLUMN {column} {definition}"
                    )
            connection.execute(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS idx_users_username_unique
                ON users(username COLLATE NOCASE)
                WHERE username IS NOT NULL AND username != ''
                """
            )
            existing_class_columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(classes)").fetchall()
            }
            class_columns = {
                "class_code": "TEXT",
                "description": "TEXT NOT NULL DEFAULT ''",
                "school_year": "TEXT NOT NULL DEFAULT ''",
                "teacher_id": "INTEGER REFERENCES users(id) ON DELETE RESTRICT",
                "join_code": "TEXT",
                "status": (
                    "TEXT NOT NULL DEFAULT 'closed' "
                    "CHECK (status IN ('open', 'closed'))"
                ),
                "updated_at": "TEXT",
            }
            for column, definition in class_columns.items():
                if column not in existing_class_columns:
                    connection.execute(
                        f"ALTER TABLE classes ADD COLUMN {column} {definition}"
                    )
            connection.execute(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS idx_classes_class_code_unique
                ON classes(class_code COLLATE NOCASE)
                WHERE class_code IS NOT NULL AND class_code != ''
                """
            )
            connection.execute(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS idx_classes_join_code_unique
                ON classes(join_code COLLATE NOCASE)
                WHERE join_code IS NOT NULL AND join_code != ''
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_classes_teacher
                ON classes(teacher_id, created_at DESC)
                """
            )
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS class_members (
                    class_id INTEGER NOT NULL
                        REFERENCES classes(id) ON DELETE RESTRICT,
                    user_id INTEGER NOT NULL
                        REFERENCES users(id) ON DELETE RESTRICT,
                    joined_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (class_id, user_id)
                );
                CREATE INDEX IF NOT EXISTS idx_class_members_user
                    ON class_members(user_id, class_id);
                """
            )
            import quest_service

            quest_service.initialize_schema(connection)
            import kindness_service

            kindness_service.initialize_schema(connection)
            import quiz_service

            quiz_service.initialize_schema(connection)
            import character_service

            character_service.initialize_schema(connection)
            import achievement_service

            achievement_service.initialize_schema(connection)
            import leaderboard_service

            leaderboard_service.initialize_schema(connection)
            import knowledge_service

            knowledge_service.initialize_schema(connection)


_CLASS_CODE_PATTERN = re.compile(r"^[A-Za-z0-9._-]{2,32}$")
_JOIN_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_CLASS_SUMMARY_SELECT = """
    SELECT c.id, c.name, c.class_code, c.description, c.subject, c.school_year,
           c.teacher_id, c.join_code, c.status, c.created_at, c.updated_at,
           u.full_name AS teacher_name, u.email AS teacher_email,
           COUNT(cm.user_id) AS student_count
    FROM classes c
    LEFT JOIN users u ON u.id = c.teacher_id
    LEFT JOIN class_members cm ON cm.class_id = c.id
"""


def _require_account(
    connection: sqlite3.Connection,
    user_id: int,
    roles: tuple[str, ...],
) -> sqlite3.Row:
    if not isinstance(user_id, int) or isinstance(user_id, bool) or user_id < 1:
        raise PermissionError("An active account is required.")
    placeholders = ", ".join("?" for _ in roles)
    user = connection.execute(
        f"""
        SELECT id, role FROM users
        WHERE id = ? AND is_active = 1 AND approval_status = 'approved'
          AND role IN ({placeholders})
        """,
        (user_id, *roles),
    ).fetchone()
    if user is None:
        raise PermissionError("Your account does not have permission for this action.")
    return user


def _require_class_manager(
    connection: sqlite3.Connection,
    class_id: int,
    actor_id: int,
) -> sqlite3.Row:
    actor = _require_account(connection, actor_id, ("teacher", "administrator"))
    classroom = connection.execute(
        "SELECT id, teacher_id, status FROM classes WHERE id = ?",
        (class_id,),
    ).fetchone()
    if classroom is None:
        raise LookupError("Class does not exist.")
    if actor["role"] == "teacher" and classroom["teacher_id"] != actor_id:
        raise PermissionError("Teachers can only manage their own classes.")
    return classroom


def list_teacher_classes(teacher_id: int) -> list[sqlite3.Row]:
    with closing(get_connection()) as connection:
        _require_account(connection, teacher_id, ("teacher",))
        return connection.execute(
            _CLASS_SUMMARY_SELECT
            + """
            WHERE c.teacher_id = ?
            GROUP BY c.id
            ORDER BY c.created_at DESC, c.id DESC
            """,
            (teacher_id,),
        ).fetchall()


def list_student_classes(student_id: int) -> list[sqlite3.Row]:
    with closing(get_connection()) as connection:
        _require_account(connection, student_id, ("student",))
        return connection.execute(
            _CLASS_SUMMARY_SELECT
            + """
            JOIN class_members mine ON mine.class_id = c.id AND mine.user_id = ?
            WHERE 1 = 1
            GROUP BY c.id
            ORDER BY mine.joined_at DESC, c.id DESC
            """,
            (student_id,),
        ).fetchall()


def search_all_classes(
    administrator_id: int,
    search: str = "",
    status: str = "all",
) -> list[sqlite3.Row]:
    if status not in {"all", "open", "closed"}:
        raise ValueError("Unsupported class status filter.")
    if not isinstance(search, str) or len(search) > 100:
        raise ValueError("Search text must be 100 characters or fewer.")

    with closing(get_connection()) as connection:
        _require_account(connection, administrator_id, ("administrator",))
        conditions = []
        parameters: list[object] = []
        if search.strip():
            pattern = f"%{search.strip()}%"
            conditions.append(
                """
                (c.name LIKE ? OR c.class_code LIKE ? OR
                 u.full_name LIKE ? OR u.email LIKE ?)
                """
            )
            parameters.extend([pattern] * 4)
        if status != "all":
            conditions.append("c.status = ?")
            parameters.append(status)
        where_clause = (
            f"WHERE {' AND '.join(conditions)}" if conditions else ""
        )
        return connection.execute(
            _CLASS_SUMMARY_SELECT
            + f"""
            {where_clause}
            GROUP BY c.id
            ORDER BY c.created_at DESC, c.id DESC
            """,
            parameters,
        ).fetchall()


def list_active_teachers(administrator_id: int) -> list[sqlite3.Row]:
    with closing(get_connection()) as connection:
        _require_account(connection, administrator_id, ("administrator",))
        return connection.execute(
            """
            SELECT id, full_name, email
            FROM users
            WHERE role = 'teacher' AND is_active = 1
              AND approval_status = 'approved'
            ORDER BY full_name COLLATE NOCASE, id
            """
        ).fetchall()


def assign_class_owner(
    class_id: int,
    administrator_id: int,
    teacher_id: int,
) -> None:
    with _write_connection() as connection:
        _require_account(connection, administrator_id, ("administrator",))
        teacher = _require_account(connection, teacher_id, ("teacher",))
        classroom = connection.execute(
            "SELECT id FROM classes WHERE id = ?",
            (class_id,),
        ).fetchone()
        if classroom is None:
            raise LookupError("Class does not exist.")
        connection.execute(
            """
            UPDATE classes
            SET teacher_id = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (teacher["id"], class_id),
        )


def get_class(class_id: int, actor_id: int) -> sqlite3.Row:
    with closing(get_connection()) as connection:
        actor = _require_account(
            connection,
            actor_id,
            ("teacher", "student", "administrator"),
        )
        classroom = connection.execute(
            _CLASS_SUMMARY_SELECT
            + "WHERE c.id = ? GROUP BY c.id",
            (class_id,),
        ).fetchone()
        if classroom is None:
            raise LookupError("Class does not exist.")
        if actor["role"] == "teacher" and classroom["teacher_id"] != actor_id:
            raise PermissionError("Teachers can only view their own classes.")
        if actor["role"] == "student":
            membership = connection.execute(
                """
                SELECT 1 FROM class_members
                WHERE class_id = ? AND user_id = ?
                """,
                (class_id, actor_id),
            ).fetchone()
            if membership is None:
                raise PermissionError("Join the class before viewing its details.")
        return classroom


def list_class_members(class_id: int, actor_id: int) -> list[sqlite3.Row]:
    get_class(class_id, actor_id)
    with closing(get_connection()) as connection:
        return connection.execute(
            """
            SELECT u.id, u.full_name, u.email, cm.joined_at
            FROM class_members cm
            JOIN users u ON u.id = cm.user_id
            WHERE cm.class_id = ?
            ORDER BY u.full_name COLLATE NOCASE, u.id
            """,
            (class_id,),
        ).fetchall()


def create_class(
    teacher_id: int,
    name: str,
    class_code: str,
    description: str,
    subject: str,
    school_year: str,
) -> int:
    if not all(
        isinstance(value, str)
        for value in (name, class_code, description, subject, school_year)
    ):
        raise ValueError("Class details must be text.")
    normalized_name = name.strip()
    normalized_code = class_code.strip().upper()
    normalized_description = description.strip()
    normalized_subject = subject.strip()
    normalized_school_year = school_year.strip()
    if not normalized_name or len(normalized_name) > 100:
        raise ValueError("Class name must be between 1 and 100 characters.")
    if not _CLASS_CODE_PATTERN.fullmatch(normalized_code):
        raise ValueError(
            "Class code must be 2–32 letters, numbers, dots, underscores or hyphens."
        )
    if len(normalized_description) > 1000:
        raise ValueError("Class description must be 1,000 characters or fewer.")
    if not normalized_subject or len(normalized_subject) > 100:
        raise ValueError("Subject must be between 1 and 100 characters.")
    if not normalized_school_year or len(normalized_school_year) > 20:
        raise ValueError("School year must be between 1 and 20 characters.")

    with _write_connection() as connection:
        _require_account(connection, teacher_id, ("teacher",))
        for _ in range(10):
            join_code = "".join(
                secrets.choice(_JOIN_CODE_ALPHABET) for _ in range(8)
            )
            exists = connection.execute(
                "SELECT 1 FROM classes WHERE join_code = ? COLLATE NOCASE",
                (join_code,),
            ).fetchone()
            if exists is None:
                break
        else:
            raise RuntimeError("Could not generate a unique class join code.")

        cursor = connection.execute(
            """
            INSERT INTO classes (
                name, class_code, description, subject, school_year, teacher_id,
                join_code, status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'open')
            """,
            (
                normalized_name,
                normalized_code,
                normalized_description,
                normalized_subject,
                normalized_school_year,
                teacher_id,
                join_code,
            ),
        )
        return int(cursor.lastrowid)


def update_class(
    class_id: int,
    actor_id: int,
    name: str,
    class_code: str,
    description: str,
    subject: str,
    school_year: str,
) -> None:
    values = (name, class_code, description, subject, school_year)
    if not all(isinstance(value, str) for value in values):
        raise ValueError("Class details must be text.")
    normalized_name = name.strip()
    normalized_code = class_code.strip().upper()
    normalized_description = description.strip()
    normalized_subject = subject.strip()
    normalized_school_year = school_year.strip()
    if not normalized_name or len(normalized_name) > 100:
        raise ValueError("Class name must be between 1 and 100 characters.")
    if not _CLASS_CODE_PATTERN.fullmatch(normalized_code):
        raise ValueError("Class code is invalid.")
    if len(normalized_description) > 1000:
        raise ValueError("Class description must be 1,000 characters or fewer.")
    if not normalized_subject or len(normalized_subject) > 100:
        raise ValueError("Subject must be between 1 and 100 characters.")
    if not normalized_school_year or len(normalized_school_year) > 20:
        raise ValueError("School year must be between 1 and 20 characters.")

    with _write_connection() as connection:
        _require_class_manager(connection, class_id, actor_id)
        connection.execute(
            """
            UPDATE classes
            SET name = ?, class_code = ?, description = ?, subject = ?,
                school_year = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (
                normalized_name,
                normalized_code,
                normalized_description,
                normalized_subject,
                normalized_school_year,
                class_id,
            ),
        )


def set_class_status(class_id: int, actor_id: int, status: str) -> None:
    if status not in {"open", "closed"}:
        raise ValueError("Unsupported class status.")
    with _write_connection() as connection:
        classroom = _require_class_manager(connection, class_id, actor_id)
        if status == "open" and classroom["teacher_id"] is None:
            raise ValueError("Assign an active teacher before opening this class.")
        connection.execute(
            """
            UPDATE classes
            SET status = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (status, class_id),
        )


def delete_class(class_id: int, actor_id: int) -> None:
    with _write_connection() as connection:
        classroom = _require_class_manager(connection, class_id, actor_id)
        if classroom["status"] != "closed":
            raise ValueError("Close the class before deleting it.")
        member_count = connection.execute(
            "SELECT COUNT(*) FROM class_members WHERE class_id = ?",
            (class_id,),
        ).fetchone()[0]
        if member_count:
            raise ValueError("Remove all students before deleting the class.")
        connection.execute("DELETE FROM classes WHERE id = ?", (class_id,))


def join_class(student_id: int, join_code: str) -> int:
    if not isinstance(join_code, str) or not join_code.strip():
        raise ValueError("Enter a class join code.")
    normalized_code = join_code.strip().upper()
    if not re.fullmatch(r"[A-Z0-9]{8}", normalized_code):
        raise LookupError("Class join code is invalid.")
    with _write_connection() as connection:
        _require_account(connection, student_id, ("student",))
        classroom = connection.execute(
            """
            SELECT id, status, teacher_id FROM classes
            WHERE join_code = ? COLLATE NOCASE
            """,
            (normalized_code,),
        ).fetchone()
        if classroom is None:
            raise LookupError("Class join code is invalid.")
        if classroom["status"] != "open":
            raise ValueError("This class is closed and cannot accept students.")
        if classroom["teacher_id"] is None:
            raise ValueError("This class does not yet have an assigned teacher.")
        existing_membership = connection.execute(
            """
            SELECT 1 FROM class_members
            WHERE class_id = ? AND user_id = ?
            """,
            (classroom["id"], student_id),
        ).fetchone()
        if existing_membership is not None:
            raise ValueError("You have already joined this class.")
        connection.execute(
            "INSERT INTO class_members (class_id, user_id) VALUES (?, ?)",
            (classroom["id"], student_id),
        )
        return int(classroom["id"])


def leave_class(class_id: int, student_id: int) -> None:
    with _write_connection() as connection:
        _require_account(connection, student_id, ("student",))
        classroom = connection.execute(
            "SELECT status FROM classes WHERE id = ?",
            (class_id,),
        ).fetchone()
        if classroom is None:
            raise LookupError("Class does not exist.")
        if classroom["status"] != "open":
            raise ValueError("You can only leave an open class.")
        cursor = connection.execute(
            """
            DELETE FROM class_members
            WHERE class_id = ? AND user_id = ?
            """,
            (class_id, student_id),
        )
        if cursor.rowcount == 0:
            raise LookupError("You are not a member of this class.")


def remove_class_member(class_id: int, actor_id: int, student_id: int) -> None:
    with _write_connection() as connection:
        _require_class_manager(connection, class_id, actor_id)
        student = connection.execute(
            "SELECT id, role FROM users WHERE id = ?",
            (student_id,),
        ).fetchone()
        if student is None or student["role"] != "student":
            raise LookupError("Student account does not exist.")
        cursor = connection.execute(
            """
            DELETE FROM class_members
            WHERE class_id = ? AND user_id = ?
            """,
            (class_id, student["id"]),
        )
        if cursor.rowcount == 0:
            raise LookupError("Student is not a member of this class.")


def count_records(table: str) -> int:
    allowed_tables = {"classes", "characters", "quests", "users"}
    if table not in allowed_tables:
        raise ValueError(f"Unsupported table: {table}")
    with closing(get_connection()) as connection:
        row = connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()
        return int(row[0])


def create_user(
    administrator_id: int,
    email: str,
    full_name: str,
    password_hash: str,
    role: str,
) -> int:
    if role not in USER_ROLES:
        raise ValueError("Unsupported user role.")
    normalized_email = email.strip().casefold()
    normalized_name = full_name.strip()
    if not normalized_email or not normalized_name or not password_hash:
        raise ValueError("Email, full name, and password hash are required.")

    with _write_connection() as connection:
        _require_account(connection, administrator_id, ("administrator",))
        cursor = connection.execute(
            """
            INSERT INTO users (email, full_name, password_hash, role)
            VALUES (?, ?, ?, ?)
            """,
            (normalized_email, normalized_name, password_hash, role),
        )
        return int(cursor.lastrowid)


def create_first_administrator(
    username: str,
    email: str,
    password_hash: str,
) -> int | None:
    normalized_username = username.strip()
    normalized_email = email.strip().casefold()
    if not normalized_username or not normalized_email or not password_hash:
        raise ValueError("Username, email, and password hash are required.")

    with _write_connection() as connection:
        existing_admin = connection.execute(
            "SELECT 1 FROM users WHERE role = 'administrator' LIMIT 1"
        ).fetchone()
        if existing_admin is not None:
            return None

        cursor = connection.execute(
            """
            INSERT INTO users (email, full_name, username, password_hash, role)
            VALUES (?, ?, ?, ?, 'administrator')
            """,
            (
                normalized_email,
                normalized_username,
                normalized_username,
                password_hash,
            ),
        )
        return int(cursor.lastrowid)


def create_registration_request(
    email: str,
    full_name: str,
    password_hash: str,
    role: str,
    profile: dict[str, str],
) -> int:
    if role not in PUBLIC_REGISTRATION_ROLES:
        raise ValueError("This role cannot be registered publicly.")
    if not all(isinstance(value, str) for value in (email, full_name, password_hash)):
        raise ValueError("Email, name, and password hash must be text.")
    normalized_email = email.strip().casefold()
    normalized_name = full_name.strip()
    if not normalized_email or not normalized_name or not password_hash:
        raise ValueError("Email, name, and password hash are required.")
    if not isinstance(profile, dict):
        raise ValueError("Registration profile must be a mapping.")
    if role == "student":
        approval_status = "approved"
        is_active = 1
    else:
        approval_status = "pending"
        is_active = 0

    profile_columns = {
        "student_number",
        "faculty",
        "teacher_number",
        "organization_name",
        "representative_name",
        "phone_number",
    }
    if set(profile) - profile_columns:
        raise ValueError("Unsupported registration profile field.")
    values = {column: profile.get(column, "") for column in profile_columns}
    if any(not isinstance(value, str) for value in values.values()):
        raise ValueError("Registration profile values must be text.")
    required_fields = {
        "student": ("student_number", "faculty"),
        "teacher": ("teacher_number", "faculty"),
        "activity_organizer": (
            "organization_name",
            "representative_name",
            "phone_number",
        ),
    }[role]
    if any(not values[field].strip() for field in required_fields):
        raise ValueError("Required registration profile information is missing.")
    if role == "activity_organizer" and (
        normalized_name != values["organization_name"].strip()
    ):
        raise ValueError("Organization name must match the registration name.")

    with _write_connection() as connection:
        cursor = connection.execute(
            """
            INSERT INTO users (
                email, full_name, password_hash, role, is_active, approval_status,
                student_number, faculty, teacher_number, organization_name,
                representative_name, phone_number
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                normalized_email,
                normalized_name,
                password_hash,
                role,
                is_active,
                approval_status,
                values["student_number"],
                values["faculty"],
                values["teacher_number"],
                values["organization_name"],
                values["representative_name"],
                values["phone_number"],
            ),
        )
        return int(cursor.lastrowid)


def get_user_by_email(email: str) -> sqlite3.Row | None:
    normalized_email = email.strip().casefold()
    with closing(get_connection()) as connection:
        return connection.execute(
            """
            SELECT id, email, full_name, username, password_hash, role, is_active,
                   approval_status, student_number, faculty, teacher_number,
                   organization_name, representative_name, phone_number,
                   created_at
            FROM users
            WHERE email = ?
            """,
            (normalized_email,),
        ).fetchone()


def get_active_user(user_id: int) -> sqlite3.Row | None:
    with closing(get_connection()) as connection:
        return connection.execute(
            """
            SELECT id, email, full_name, username, role, is_active,
                   approval_status, created_at
            FROM users
            WHERE id = ? AND is_active = 1 AND approval_status = 'approved'
            """,
            (user_id,),
        ).fetchone()


def has_administrator() -> bool:
    with closing(get_connection()) as connection:
        row = connection.execute(
            "SELECT 1 FROM users WHERE role = 'administrator' LIMIT 1"
        ).fetchone()
        return row is not None


def count_users(role: str | None = None, active_only: bool = False) -> int:
    if role is not None and role not in USER_ROLES:
        raise ValueError("Unsupported user role.")

    conditions = []
    parameters: list[str] = []
    if role is not None:
        conditions.append("role = ?")
        parameters.append(role)
    if active_only:
        conditions.append("is_active = 1")
        conditions.append("approval_status = 'approved'")
    where_clause = f" WHERE {' AND '.join(conditions)}" if conditions else ""

    with closing(get_connection()) as connection:
        row = connection.execute(
            f"SELECT COUNT(*) FROM users{where_clause}", parameters
        ).fetchone()
        return int(row[0])


def list_users() -> list[sqlite3.Row]:
    with closing(get_connection()) as connection:
        return connection.execute(
            """
            SELECT id, email, full_name, username, role, is_active,
                   approval_status, created_at
            FROM users
            ORDER BY created_at DESC, id DESC
            """
        ).fetchall()


def list_pending_registration_requests() -> list[sqlite3.Row]:
    with closing(get_connection()) as connection:
        return connection.execute(
            """
            SELECT id, email, full_name, role, approval_status, student_number,
                   faculty, teacher_number, organization_name, representative_name,
                   phone_number, created_at
            FROM users
            WHERE approval_status = 'pending'
            ORDER BY created_at ASC, id ASC
            """
        ).fetchall()


def review_registration_request(
    user_id: int,
    decision: str,
    administrator_id: int,
) -> None:
    if decision not in {"approve", "reject"}:
        raise ValueError("Unsupported registration decision.")

    with _write_connection() as connection:
        administrator = connection.execute(
            """
            SELECT 1 FROM users
            WHERE id = ? AND role = 'administrator' AND is_active = 1
              AND approval_status = 'approved'
            """,
            (administrator_id,),
        ).fetchone()
        if administrator is None:
            raise PermissionError("An active administrator must review requests.")

        request = connection.execute(
            """
            SELECT role, approval_status FROM users WHERE id = ?
            """,
            (user_id,),
        ).fetchone()
        if (
            request is None
            or request["role"] not in {"teacher", "activity_organizer"}
            or request["approval_status"] != "pending"
        ):
            raise LookupError("The registration request is no longer pending.")

        approval_status = "approved" if decision == "approve" else "rejected"
        is_active = int(decision == "approve")
        connection.execute(
            """
            UPDATE users
            SET approval_status = ?, is_active = ?, reviewed_at = CURRENT_TIMESTAMP,
                reviewed_by = ?
            WHERE id = ?
            """,
            (approval_status, is_active, administrator_id, user_id),
        )


def update_user_access(
    administrator_id: int, user_id: int, role: str, is_active: bool
) -> None:
    if role not in USER_ROLES:
        raise ValueError("Unsupported user role.")
    if not isinstance(is_active, bool):
        raise ValueError("Account status must be a boolean.")

    with _write_connection() as connection:
        _require_account(connection, administrator_id, ("administrator",))
        current_user = connection.execute(
            "SELECT role, is_active, approval_status FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        if current_user is None:
            raise LookupError("User account does not exist.")
        if (
            current_user["approval_status"] == "pending"
            and role != current_user["role"]
        ):
            raise ValueError(
                "Pending account roles are fixed; use the request review page."
            )
        if current_user["approval_status"] != "approved" and is_active:
            raise ValueError(
                "Registration requests must be approved from the review page."
            )

        removing_active_admin = (
            current_user["role"] == "administrator"
            and current_user["is_active"]
            and (role != "administrator" or not is_active)
        )
        if removing_active_admin:
            active_admins = connection.execute(
                """
                SELECT COUNT(*) FROM users
                WHERE role = 'administrator' AND is_active = 1 AND id != ?
                """,
                (user_id,),
            ).fetchone()[0]
            if active_admins == 0:
                raise ValueError("The last active administrator cannot be removed.")

        connection.execute(
            "UPDATE users SET role = ?, is_active = ? WHERE id = ?",
            (role, int(is_active), user_id),
        )
