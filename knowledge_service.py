from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
import hashlib
import sqlite3
import unicodedata
import zipfile
from typing import Any

from PIL import Image, UnidentifiedImageError
from pypdf import PdfReader
from pypdf.errors import PdfReadError

import database


RESOURCE_TYPES = {
    "document",
    "slides",
    "worksheet",
    "reference",
    "image",
    "other",
}
ACCESS_TYPES = {"free", "xp", "gp"}
RESOURCE_STATUSES = {"draft", "published", "hidden"}
MAX_RESOURCE_BYTES = 20 * 1024 * 1024
MAX_IMAGE_PIXELS = 16_000_000

_MIME_BY_EXTENSION = {
    ".pdf": "application/pdf",
    ".docx": (
        "application/vnd.openxmlformats-officedocument."
        "wordprocessingml.document"
    ),
    ".pptx": (
        "application/vnd.openxmlformats-officedocument."
        "presentationml.presentation"
    ),
    ".xlsx": (
        "application/vnd.openxmlformats-officedocument."
        "spreadsheetml.sheet"
    ),
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}
_OFFICE_FORMATS = {
    ".docx": (
        "word/document.xml",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml",
    ),
    ".pptx": (
        "ppt/presentation.xml",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml",
    ),
    ".xlsx": (
        "xl/workbook.xml",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml",
    ),
}
_WINDOWS_RESERVED_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{number}" for number in range(1, 10)),
    *(f"LPT{number}" for number in range(1, 10)),
}


def initialize_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS knowledge_resources (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            subject TEXT NOT NULL DEFAULT '',
            resource_type TEXT NOT NULL CHECK (
                resource_type IN (
                    'document', 'slides', 'worksheet', 'reference', 'image', 'other'
                )
            ),
            created_by INTEGER NOT NULL
                REFERENCES users(id) ON DELETE RESTRICT,
            class_id INTEGER REFERENCES classes(id) ON DELETE RESTRICT,
            original_filename TEXT NOT NULL,
            mime_type TEXT NOT NULL,
            file_size INTEGER NOT NULL CHECK (file_size > 0),
            file_sha256 TEXT NOT NULL,
            file_data BLOB NOT NULL,
            access_type TEXT NOT NULL CHECK (
                access_type IN ('free', 'xp', 'gp')
            ),
            required_xp INTEGER NOT NULL DEFAULT 0 CHECK (required_xp >= 0),
            gp_cost INTEGER NOT NULL DEFAULT 0 CHECK (gp_cost >= 0),
            status TEXT NOT NULL DEFAULT 'draft' CHECK (
                status IN ('draft', 'published', 'hidden')
            ),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            CHECK (
                (access_type = 'free' AND required_xp = 0 AND gp_cost = 0)
                OR (access_type = 'xp' AND required_xp > 0 AND gp_cost = 0)
                OR (access_type = 'gp' AND required_xp = 0 AND gp_cost > 0)
            )
        );
        CREATE INDEX IF NOT EXISTS idx_knowledge_resources_owner
            ON knowledge_resources(created_by, status, created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_knowledge_resources_class
            ON knowledge_resources(class_id, status);
        CREATE INDEX IF NOT EXISTS idx_knowledge_resources_subject
            ON knowledge_resources(subject, resource_type, access_type, status);

        CREATE TABLE IF NOT EXISTS knowledge_resource_unlocks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            resource_id INTEGER NOT NULL
                REFERENCES knowledge_resources(id) ON DELETE RESTRICT,
            student_id INTEGER NOT NULL
                REFERENCES users(id) ON DELETE RESTRICT,
            unlock_method TEXT NOT NULL CHECK (
                unlock_method IN ('free', 'xp', 'gp')
            ),
            required_xp INTEGER NOT NULL DEFAULT 0 CHECK (required_xp >= 0),
            gp_paid INTEGER NOT NULL DEFAULT 0 CHECK (gp_paid >= 0),
            unlocked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (resource_id, student_id),
            CHECK (
                (unlock_method = 'free' AND required_xp = 0 AND gp_paid = 0)
                OR (unlock_method = 'xp' AND required_xp > 0 AND gp_paid = 0)
                OR (unlock_method = 'gp' AND required_xp = 0 AND gp_paid > 0)
            )
        );
        CREATE INDEX IF NOT EXISTS idx_knowledge_unlocks_student
            ON knowledge_resource_unlocks(student_id, unlocked_at DESC);

        CREATE TABLE IF NOT EXISTS knowledge_resource_downloads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            resource_id INTEGER NOT NULL
                REFERENCES knowledge_resources(id) ON DELETE RESTRICT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            downloaded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_knowledge_downloads_resource
            ON knowledge_resource_downloads(resource_id, downloaded_at DESC);
        CREATE INDEX IF NOT EXISTS idx_knowledge_downloads_user
            ON knowledge_resource_downloads(user_id, downloaded_at DESC);
        """
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace(
        "+00:00", "Z"
    )


def _validate_id(value: int, label: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise ValueError(f"{label} must be a positive integer.")
    return value


def _validate_amount(value: int, label: str) -> int:
    if (
        not isinstance(value, int)
        or isinstance(value, bool)
        or value < 0
        or value > 1_000_000_000
    ):
        raise ValueError(f"{label} must be between 0 and 1,000,000,000.")
    return value


def _validate_text(
    value: str, label: str, maximum: int, required: bool = False
) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be text.")
    result = value.strip()
    if required and not result:
        raise ValueError(f"{label} is required.")
    if len(result) > maximum:
        raise ValueError(f"{label} must be {maximum} characters or fewer.")
    return result


def _safe_filename(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("A valid file name is required.")
    filename = unicodedata.normalize("NFC", value.strip())
    if (
        not filename
        or "/" in filename
        or "\\" in filename
        or filename in {".", ".."}
        or filename.startswith(".")
        or filename.endswith((".", " "))
        or any(unicodedata.category(character).startswith("C") for character in filename)
        or any(character in filename for character in '<>:"|?*')
    ):
        raise ValueError("The file name contains unsupported characters.")
    if len(filename.encode("utf-8")) > 255:
        raise ValueError("The file name must be 255 bytes or fewer.")
    name_without_extension = filename.rsplit(".", 1)[0].split(".", 1)[0].upper()
    if name_without_extension in _WINDOWS_RESERVED_NAMES:
        raise ValueError("The file name is reserved by the operating system.")
    if "." not in filename:
        raise ValueError("The file name must include a supported extension.")
    return filename


def _validate_uploaded_file(
    file_name: str, mime_type: str, file_data: bytes
) -> tuple[str, str, bytes]:
    safe_name = _safe_filename(file_name)
    if not isinstance(file_data, bytes) or not file_data:
        raise ValueError("The uploaded file is empty or invalid.")
    if len(file_data) > MAX_RESOURCE_BYTES:
        raise ValueError("Learning materials must be 20 MB or smaller.")

    extension = "." + safe_name.rsplit(".", 1)[1].lower()
    expected_mime = _MIME_BY_EXTENSION.get(extension)
    if expected_mime is None:
        raise ValueError("Use PDF, DOCX, PPTX, XLSX, PNG, JPEG, or WebP files.")
    if not isinstance(mime_type, str) or mime_type.strip().lower() != expected_mime:
        raise ValueError("The file MIME type does not match its extension.")

    if extension == ".pdf":
        if not file_data.startswith(b"%PDF-"):
            raise ValueError("The uploaded file is not a valid PDF document.")
        try:
            reader = PdfReader(BytesIO(file_data), strict=True)
            if reader.is_encrypted or not reader.pages:
                raise ValueError("The PDF must be readable and contain at least one page.")
        except (PdfReadError, OSError, EOFError, ValueError) as error:
            raise ValueError("The uploaded file is not a valid PDF document.") from error
    elif extension in _OFFICE_FORMATS:
        required_part, expected_content_type = _OFFICE_FORMATS[extension]
        try:
            with zipfile.ZipFile(BytesIO(file_data)) as archive:
                entries = archive.infolist()
                members = {entry.filename: entry for entry in entries}
                content_types = members.get("[Content_Types].xml")
                document_part = members.get(required_part)
                if (
                    len(entries) > 5_000
                    or content_types is None
                    or content_types.file_size > 65_536
                    or document_part is None
                    or document_part.file_size == 0
                    or any(entry.flag_bits & 0x1 for entry in entries)
                ):
                    raise ValueError("The uploaded Office document is incomplete or unsafe.")
                declared_types = archive.read("[Content_Types].xml")
                if expected_content_type.encode("ascii") not in declared_types:
                    raise ValueError("The Office document type does not match its extension.")
        except (zipfile.BadZipFile, OSError, RuntimeError, KeyError) as error:
            raise ValueError("The uploaded Office document is not a valid file.") from error
    else:
        expected_format = {
            ".png": "PNG",
            ".jpg": "JPEG",
            ".jpeg": "JPEG",
            ".webp": "WEBP",
        }[extension]
        try:
            with Image.open(BytesIO(file_data)) as image:
                if (
                    image.format != expected_format
                    or image.width * image.height > MAX_IMAGE_PIXELS
                    or getattr(image, "n_frames", 1) != 1
                ):
                    raise ValueError("The image format or dimensions are not supported.")
                image.verify()
        except (
            UnidentifiedImageError,
            OSError,
            ValueError,
            Image.DecompressionBombError,
        ) as error:
            raise ValueError("The uploaded image is not a valid supported image.") from error

    return safe_name, expected_mime, file_data


def _validate_resource_fields(
    title: str,
    description: str,
    subject: str,
    resource_type: str,
    access_type: str,
    required_xp: int,
    gp_cost: int,
    status: str,
) -> dict[str, Any]:
    title_value = _validate_text(title, "Title", 150, required=True)
    description_value = _validate_text(description, "Description", 4_000)
    subject_value = _validate_text(subject, "Subject", 120)
    if not isinstance(resource_type, str) or resource_type not in RESOURCE_TYPES:
        raise ValueError("Choose a supported learning material type.")
    if not isinstance(access_type, str) or access_type not in ACCESS_TYPES:
        raise ValueError("Choose a supported access type.")
    if not isinstance(status, str) or status not in RESOURCE_STATUSES:
        raise ValueError("Choose a valid learning material status.")

    xp_value = _validate_amount(required_xp, "XP requirement")
    gp_value = _validate_amount(gp_cost, "GP price")
    if access_type == "free" and (xp_value or gp_value):
        raise ValueError("Free materials cannot have an XP or GP requirement.")
    if access_type == "xp" and (xp_value < 1 or gp_value):
        raise ValueError("XP unlocks require a positive XP threshold only.")
    if access_type == "gp" and (gp_value < 1 or xp_value):
        raise ValueError("GP unlocks require a positive GP price only.")
    return {
        "title": title_value,
        "description": description_value,
        "subject": subject_value,
        "resource_type": resource_type,
        "access_type": access_type,
        "required_xp": xp_value,
        "gp_cost": gp_value,
        "status": status,
    }


def _validate_class_id(class_id: int | None) -> int | None:
    if class_id is None:
        return None
    return _validate_id(class_id, "Class ID")


def _require_manager(
    connection: sqlite3.Connection, actor_id: int, resource_id: int | None = None
) -> sqlite3.Row:
    actor = database._require_account(
        connection, actor_id, ("administrator", "teacher")
    )
    if resource_id is not None:
        resource = connection.execute(
            "SELECT id, created_by FROM knowledge_resources WHERE id = ?",
            (resource_id,),
        ).fetchone()
        if resource is None:
            raise LookupError("Learning material does not exist.")
        if actor["role"] == "teacher" and int(resource["created_by"]) != actor_id:
            raise PermissionError("Teachers can only manage their own materials.")
    return actor


def _validate_class_scope(
    connection: sqlite3.Connection,
    actor: sqlite3.Row,
    actor_id: int,
    class_id: int | None,
) -> None:
    if class_id is None:
        return
    classroom = connection.execute(
        "SELECT id, teacher_id FROM classes WHERE id = ?", (class_id,)
    ).fetchone()
    if classroom is None:
        raise LookupError("Class does not exist.")
    if actor["role"] == "teacher" and int(classroom["teacher_id"] or 0) != actor_id:
        raise PermissionError("Teachers can only share materials with their own classes.")


def list_manageable_classes(actor_id: int) -> list[sqlite3.Row]:
    with database.closing(database.get_connection()) as connection:
        actor = _require_manager(connection, actor_id)
        if actor["role"] == "teacher":
            return connection.execute(
                """
                SELECT id, name, class_code FROM classes
                WHERE teacher_id = ? ORDER BY name COLLATE NOCASE, id
                """,
                (actor_id,),
            ).fetchall()
        return connection.execute(
            "SELECT id, name, class_code FROM classes ORDER BY name COLLATE NOCASE, id"
        ).fetchall()


def create_resource(
    actor_id: int,
    title: str,
    description: str,
    subject: str,
    resource_type: str,
    file_name: str,
    mime_type: str,
    file_data: bytes,
    access_type: str = "free",
    required_xp: int = 0,
    gp_cost: int = 0,
    class_id: int | None = None,
    status: str = "draft",
) -> int:
    fields = _validate_resource_fields(
        title,
        description,
        subject,
        resource_type,
        access_type,
        required_xp,
        gp_cost,
        status,
    )
    safe_name, safe_mime, content = _validate_uploaded_file(
        file_name, mime_type, file_data
    )
    normalized_class_id = _validate_class_id(class_id)
    with database._write_connection() as connection:
        actor = _require_manager(connection, actor_id)
        _validate_class_scope(connection, actor, actor_id, normalized_class_id)
        cursor = connection.execute(
            """
            INSERT INTO knowledge_resources (
                title, description, subject, resource_type, created_by, class_id,
                original_filename, mime_type, file_size, file_sha256, file_data,
                access_type, required_xp, gp_cost, status, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                fields["title"],
                fields["description"],
                fields["subject"],
                fields["resource_type"],
                actor_id,
                normalized_class_id,
                safe_name,
                safe_mime,
                len(content),
                hashlib.sha256(content).hexdigest(),
                sqlite3.Binary(content),
                fields["access_type"],
                fields["required_xp"],
                fields["gp_cost"],
                fields["status"],
                _now(),
            ),
        )
        return int(cursor.lastrowid)


def update_resource(
    actor_id: int,
    resource_id: int,
    title: str,
    description: str,
    subject: str,
    resource_type: str,
    access_type: str,
    required_xp: int,
    gp_cost: int,
    class_id: int | None,
    status: str,
    file_name: str | None = None,
    mime_type: str | None = None,
    file_data: bytes | None = None,
) -> None:
    resource_id = _validate_id(resource_id, "Resource ID")
    fields = _validate_resource_fields(
        title,
        description,
        subject,
        resource_type,
        access_type,
        required_xp,
        gp_cost,
        status,
    )
    normalized_class_id = _validate_class_id(class_id)
    supplied_file_values = (file_name, mime_type, file_data)
    replacement: tuple[str, str, bytes] | None = None
    if any(value is not None for value in supplied_file_values):
        if file_name is None or mime_type is None or file_data is None:
            raise ValueError("File name, MIME type, and file content must be supplied together.")
        replacement = _validate_uploaded_file(
            file_name, mime_type, file_data
        )

    with database._write_connection() as connection:
        actor = _require_manager(connection, actor_id, resource_id)
        _validate_class_scope(connection, actor, actor_id, normalized_class_id)
        if replacement is None:
            connection.execute(
                """
                UPDATE knowledge_resources
                SET title = ?, description = ?, subject = ?, resource_type = ?,
                    class_id = ?, access_type = ?, required_xp = ?, gp_cost = ?,
                    status = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    fields["title"],
                    fields["description"],
                    fields["subject"],
                    fields["resource_type"],
                    normalized_class_id,
                    fields["access_type"],
                    fields["required_xp"],
                    fields["gp_cost"],
                    fields["status"],
                    _now(),
                    resource_id,
                ),
            )
        else:
            safe_name, safe_mime, content = replacement
            connection.execute(
                """
                UPDATE knowledge_resources
                SET title = ?, description = ?, subject = ?, resource_type = ?,
                    class_id = ?, original_filename = ?, mime_type = ?, file_size = ?,
                    file_sha256 = ?, file_data = ?, access_type = ?, required_xp = ?,
                    gp_cost = ?, status = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    fields["title"],
                    fields["description"],
                    fields["subject"],
                    fields["resource_type"],
                    normalized_class_id,
                    safe_name,
                    safe_mime,
                    len(content),
                    hashlib.sha256(content).hexdigest(),
                    sqlite3.Binary(content),
                    fields["access_type"],
                    fields["required_xp"],
                    fields["gp_cost"],
                    fields["status"],
                    _now(),
                    resource_id,
                ),
            )


def set_resource_status(actor_id: int, resource_id: int, status: str) -> None:
    if not isinstance(status, str) or status not in RESOURCE_STATUSES:
        raise ValueError("Choose a valid learning material status.")
    resource_id = _validate_id(resource_id, "Resource ID")
    with database._write_connection() as connection:
        _require_manager(connection, actor_id, resource_id)
        connection.execute(
            "UPDATE knowledge_resources SET status = ?, updated_at = ? WHERE id = ?",
            (status, _now(), resource_id),
        )


def delete_resource(administrator_id: int, resource_id: int) -> None:
    resource_id = _validate_id(resource_id, "Resource ID")
    with database._write_connection() as connection:
        database._require_account(connection, administrator_id, ("administrator",))
        resource = connection.execute(
            "SELECT id FROM knowledge_resources WHERE id = ?", (resource_id,)
        ).fetchone()
        if resource is None:
            raise LookupError("Learning material does not exist.")
        history = connection.execute(
            """
            SELECT
                EXISTS (
                    SELECT 1 FROM knowledge_resource_unlocks WHERE resource_id = ?
                ) OR EXISTS (
                    SELECT 1 FROM knowledge_resource_downloads WHERE resource_id = ?
                ) AS has_history
            """,
            (resource_id, resource_id),
        ).fetchone()
        if bool(history["has_history"]):
            raise ValueError("Materials with unlock or download history can only be hidden.")
        connection.execute(
            "DELETE FROM knowledge_resources WHERE id = ?", (resource_id,)
        )


def _escape_like(value: str) -> str:
    return value.replace("!", "!!").replace("%", "!%").replace("_", "!_")


def list_resources(
    actor_id: int,
    search: str = "",
    subject: str = "",
    resource_type: str = "",
    uploader: str = "",
    access_type: str = "",
    status: str = "all",
) -> list[sqlite3.Row]:
    search_value = _validate_text(search, "Search", 100)
    subject_value = _validate_text(subject, "Subject filter", 120)
    uploader_value = _validate_text(uploader, "Uploader filter", 100)
    if resource_type and (
        not isinstance(resource_type, str) or resource_type not in RESOURCE_TYPES
    ):
        raise ValueError("Choose a supported learning material type.")
    if access_type and (
        not isinstance(access_type, str) or access_type not in ACCESS_TYPES
    ):
        raise ValueError("Choose a supported access type.")
    if status != "all" and (
        not isinstance(status, str) or status not in RESOURCE_STATUSES
    ):
        raise ValueError("Choose a valid learning material status.")

    with database.closing(database.get_connection()) as connection:
        actor = database._require_account(
            connection,
            actor_id,
            ("administrator", "teacher", "student"),
        )
        where: list[str] = []
        parameters: list[Any] = [actor_id, actor_id]
        if actor["role"] == "student":
            if status not in {"all", "published"}:
                raise PermissionError("Students can only view published materials.")
            where.extend(
                [
                    "r.status = 'published'",
                    "(r.class_id IS NULL OR EXISTS ("
                    "SELECT 1 FROM class_members cm "
                    "WHERE cm.class_id = r.class_id AND cm.user_id = ?))",
                ]
            )
            parameters.append(actor_id)
        elif actor["role"] == "teacher":
            where.append("r.created_by = ?")
            parameters.append(actor_id)
        if status != "all" and actor["role"] != "student":
            where.append("r.status = ?")
            parameters.append(status)
        if search_value:
            needle = f"%{_escape_like(search_value)}%"
            where.append(
                "(r.title LIKE ? ESCAPE '!' OR r.description LIKE ? ESCAPE '!' "
                "OR r.subject LIKE ? ESCAPE '!' OR uploader.full_name LIKE ? ESCAPE '!')"
            )
            parameters.extend([needle] * 4)
        if subject_value:
            where.append("r.subject LIKE ? ESCAPE '!'")
            parameters.append(f"%{_escape_like(subject_value)}%")
        if resource_type:
            where.append("r.resource_type = ?")
            parameters.append(resource_type)
        if uploader_value:
            where.append("uploader.full_name LIKE ? ESCAPE '!'")
            parameters.append(f"%{_escape_like(uploader_value)}%")
        if access_type:
            where.append("r.access_type = ?")
            parameters.append(access_type)

        return connection.execute(
            f"""
            SELECT r.id, r.title, r.description, r.subject, r.resource_type,
                   r.created_by, uploader.full_name AS uploader_name,
                   r.class_id, c.name AS class_name, r.original_filename,
                   r.mime_type, r.file_size, r.file_sha256, r.access_type,
                   r.required_xp, r.gp_cost, r.status, r.created_at, r.updated_at,
                   CASE WHEN own_unlock.id IS NULL THEN 0 ELSE 1 END AS is_unlocked,
                   COALESCE(profile.total_xp, 0) AS viewer_total_xp,
                   COALESCE(profile.total_gp, 0) AS viewer_total_gp,
                   (SELECT COUNT(*) FROM knowledge_resource_downloads d
                    WHERE d.resource_id = r.id) AS download_count,
                   (SELECT COUNT(*) FROM knowledge_resource_unlocks u
                    WHERE u.resource_id = r.id) AS unlock_count
            FROM knowledge_resources r
            JOIN users uploader ON uploader.id = r.created_by
            LEFT JOIN classes c ON c.id = r.class_id
            LEFT JOIN player_profiles profile ON profile.user_id = ?
            LEFT JOIN knowledge_resource_unlocks own_unlock
              ON own_unlock.resource_id = r.id AND own_unlock.student_id = ?
            WHERE {" AND ".join(where) if where else "1 = 1"}
            ORDER BY r.updated_at DESC, r.id DESC
            """,
            parameters,
        ).fetchall()


def _student_resource(
    connection: sqlite3.Connection, student_id: int, resource_id: int
) -> sqlite3.Row:
    database._require_account(connection, student_id, ("student",))
    resource = connection.execute(
        """
        SELECT id, class_id, status, access_type, required_xp, gp_cost
        FROM knowledge_resources WHERE id = ?
        """,
        (resource_id,),
    ).fetchone()
    if resource is None or resource["status"] != "published":
        raise LookupError("Learning material is unavailable.")
    if resource["class_id"] is not None:
        member = connection.execute(
            """
            SELECT 1 FROM class_members
            WHERE class_id = ? AND user_id = ?
            """,
            (resource["class_id"], student_id),
        ).fetchone()
        if member is None:
            raise PermissionError("This material is restricted to its class members.")
    return resource


def get_resource_access_status(student_id: int, resource_id: int) -> dict[str, Any]:
    resource_id = _validate_id(resource_id, "Resource ID")
    with database.closing(database.get_connection()) as connection:
        resource = _student_resource(connection, student_id, resource_id)
        profile = connection.execute(
            "SELECT total_xp, total_gp FROM player_profiles WHERE user_id = ?",
            (student_id,),
        ).fetchone()
        total_xp = int(profile["total_xp"]) if profile else 0
        total_gp = int(profile["total_gp"]) if profile else 0
        unlock = connection.execute(
            """
            SELECT id, unlock_method, required_xp, gp_paid, unlocked_at
            FROM knowledge_resource_unlocks
            WHERE resource_id = ? AND student_id = ?
            """,
            (resource_id, student_id),
        ).fetchone()
        can_unlock = unlock is not None or resource["access_type"] == "free"
        if resource["access_type"] == "xp":
            can_unlock = unlock is not None or total_xp >= int(resource["required_xp"])
        elif resource["access_type"] == "gp":
            can_unlock = unlock is not None or total_gp >= int(resource["gp_cost"])
        return {
            "resource_id": resource_id,
            "access_type": resource["access_type"],
            "required_xp": int(resource["required_xp"]),
            "gp_cost": int(resource["gp_cost"]),
            "total_xp": total_xp,
            "total_gp": total_gp,
            "is_unlocked": unlock is not None,
            "can_unlock": bool(can_unlock),
            "unlock": unlock,
        }


def unlock_resource(student_id: int, resource_id: int) -> int:
    resource_id = _validate_id(resource_id, "Resource ID")
    with database._write_connection() as connection:
        resource = _student_resource(connection, student_id, resource_id)
        existing = connection.execute(
            """
            SELECT id FROM knowledge_resource_unlocks
            WHERE resource_id = ? AND student_id = ?
            """,
            (resource_id, student_id),
        ).fetchone()
        if existing is not None:
            return int(existing["id"])

        access_type = str(resource["access_type"])
        required_xp = int(resource["required_xp"])
        gp_cost = int(resource["gp_cost"])
        gp_paid = 0
        if access_type == "xp":
            profile = connection.execute(
                "SELECT total_xp FROM player_profiles WHERE user_id = ?",
                (student_id,),
            ).fetchone()
            total_xp = int(profile["total_xp"]) if profile else 0
            if total_xp < required_xp:
                raise PermissionError("You do not meet the XP requirement.")
        elif access_type == "gp":
            updated = connection.execute(
                """
                UPDATE player_profiles
                SET total_gp = total_gp - ?, updated_at = ?
                WHERE user_id = ? AND total_gp >= ?
                """,
                (gp_cost, _now(), student_id, gp_cost),
            )
            if updated.rowcount != 1:
                raise PermissionError("You do not have enough GP to unlock this material.")
            gp_paid = gp_cost

        cursor = connection.execute(
            """
            INSERT INTO knowledge_resource_unlocks (
                resource_id, student_id, unlock_method, required_xp, gp_paid
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (
                resource_id,
                student_id,
                access_type,
                required_xp if access_type == "xp" else 0,
                gp_paid,
            ),
        )
        return int(cursor.lastrowid)


def _require_download_access(
    connection: sqlite3.Connection, user_id: int, resource_id: int
) -> sqlite3.Row:
    actor = database._require_account(
        connection, user_id, ("administrator", "teacher", "student")
    )
    resource = connection.execute(
        "SELECT * FROM knowledge_resources WHERE id = ?", (resource_id,)
    ).fetchone()
    if resource is None:
        raise LookupError("Learning material does not exist.")
    if actor["role"] == "teacher":
        if int(resource["created_by"]) != user_id:
            raise PermissionError("Teachers can only download their own materials.")
    elif actor["role"] == "student":
        _student_resource(connection, user_id, resource_id)
        unlock = connection.execute(
            """
            SELECT 1 FROM knowledge_resource_unlocks
            WHERE resource_id = ? AND student_id = ?
            """,
            (resource_id, user_id),
        ).fetchone()
        if unlock is None:
            raise PermissionError("Unlock this learning material before downloading it.")
    return resource


def get_resource_download(user_id: int, resource_id: int) -> dict[str, Any]:
    resource_id = _validate_id(resource_id, "Resource ID")
    with database.closing(database.get_connection()) as connection:
        resource = _require_download_access(connection, user_id, resource_id)
        return {
            "file_name": str(resource["original_filename"]),
            "mime_type": str(resource["mime_type"]),
            "file_size": int(resource["file_size"]),
            "data": bytes(resource["file_data"]),
        }


def record_resource_download(user_id: int, resource_id: int) -> None:
    resource_id = _validate_id(resource_id, "Resource ID")
    with database._write_connection() as connection:
        _require_download_access(connection, user_id, resource_id)
        connection.execute(
            """
            INSERT INTO knowledge_resource_downloads (resource_id, user_id)
            VALUES (?, ?)
            """,
            (resource_id, user_id),
        )


def list_student_resource_unlocks(student_id: int) -> list[sqlite3.Row]:
    with database.closing(database.get_connection()) as connection:
        database._require_account(connection, student_id, ("student",))
        return connection.execute(
            """
            SELECT u.id, u.resource_id, u.unlock_method, u.required_xp, u.gp_paid,
                   u.unlocked_at, r.title, r.subject, r.original_filename, r.status
            FROM knowledge_resource_unlocks u
            JOIN knowledge_resources r ON r.id = u.resource_id
            WHERE u.student_id = ?
            ORDER BY u.unlocked_at DESC, u.id DESC
            """,
            (student_id,),
        ).fetchall()


def get_resource_stats(administrator_id: int) -> dict[str, int]:
    with database.closing(database.get_connection()) as connection:
        database._require_account(connection, administrator_id, ("administrator",))
        row = connection.execute(
            """
            SELECT COUNT(*) AS resource_count,
                   COALESCE(SUM(status = 'published'), 0) AS published_count,
                   COALESCE(SUM(status = 'draft'), 0) AS draft_count,
                   COALESCE(SUM(status = 'hidden'), 0) AS hidden_count,
                   (SELECT COUNT(*) FROM knowledge_resource_downloads)
                       AS download_count,
                   (SELECT COUNT(*) FROM knowledge_resource_unlocks)
                       AS unlock_count
            FROM knowledge_resources
            """
        ).fetchone()
        if row is None:
            raise RuntimeError("Learning material statistics could not be loaded.")
        return {key: int(row[key]) for key in row.keys()}
