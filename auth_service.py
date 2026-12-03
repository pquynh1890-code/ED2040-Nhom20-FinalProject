from __future__ import annotations

import hashlib
import hmac
import os
import re
import sqlite3
from collections.abc import Mapping

import database


PASSWORD_ITERATIONS = 600_000
PASSWORD_MIN_LENGTH = 12
PASSWORD_MAX_LENGTH = 128
PASSWORD_SALT_BYTES = 16
PASSWORD_DIGEST_BYTES = 32
SESSION_USER_ID_KEY = "eduquest_user_id"

ROLE_LABELS = {
    "administrator": "Administrator — Quản trị viên",
    "teacher": "Teacher — Giáo viên",
    "activity_organizer": "Activity Organizer — Đơn vị tổ chức",
    "student": "Student — Sinh viên",
}

_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_PHONE_PATTERN = re.compile(r"^[+()\d.\-\s]+$")
_USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9._-]{3,32}$")


def normalize_email(email: str) -> str:
    normalized = email.strip().casefold()
    if len(normalized) > 254 or not _EMAIL_PATTERN.fullmatch(normalized):
        raise ValueError("Vui lòng nhập địa chỉ email hợp lệ.")
    return normalized


def validate_full_name(full_name: str) -> str:
    normalized = full_name.strip()
    if not normalized or len(normalized) > 100:
        raise ValueError("Họ tên phải có từ 1 đến 100 ký tự.")
    return normalized


def validate_username(username: str) -> str:
    normalized = username.strip()
    if not _USERNAME_PATTERN.fullmatch(normalized):
        raise ValueError(
            "Username phải dài 3–32 ký tự và chỉ gồm chữ Latin, số, dấu chấm, "
            "gạch dưới hoặc gạch ngang."
        )
    return normalized


def validate_password(password: str) -> None:
    if len(password) < PASSWORD_MIN_LENGTH:
        raise ValueError(
            f"Mật khẩu phải có ít nhất {PASSWORD_MIN_LENGTH} ký tự."
        )
    if len(password) > PASSWORD_MAX_LENGTH:
        raise ValueError(
            f"Mật khẩu không được dài quá {PASSWORD_MAX_LENGTH} ký tự."
        )


def hash_password(password: str) -> str:
    validate_password(password)
    salt = os.urandom(PASSWORD_SALT_BYTES)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PASSWORD_ITERATIONS,
        dklen=PASSWORD_DIGEST_BYTES,
    )
    return (
        f"pbkdf2_sha256${PASSWORD_ITERATIONS}"
        f"${salt.hex()}${digest.hex()}"
    )


def verify_password(password: str, encoded_hash: str) -> bool:
    if len(password) > PASSWORD_MAX_LENGTH:
        return False
    try:
        algorithm, iterations_text, salt_hex, digest_hex = encoded_hash.split("$")
        iterations = int(iterations_text)
        salt = bytes.fromhex(salt_hex)
        expected_digest = bytes.fromhex(digest_hex)
    except (AttributeError, TypeError, ValueError):
        return False

    if (
        algorithm != "pbkdf2_sha256"
        or not 100_000 <= iterations <= 1_000_000
        or len(salt) != PASSWORD_SALT_BYTES
        or len(expected_digest) != PASSWORD_DIGEST_BYTES
    ):
        return False

    actual_digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        iterations,
        dklen=PASSWORD_DIGEST_BYTES,
    )
    return hmac.compare_digest(actual_digest, expected_digest)


def _validate_profile_field(
    profile: Mapping[str, str],
    field: str,
    label: str,
    max_length: int,
) -> str:
    value = profile.get(field, "")
    if not isinstance(value, str):
        raise ValueError(f"{label} không hợp lệ.")
    normalized = value.strip()
    if not normalized or len(normalized) > max_length:
        raise ValueError(f"{label} phải có từ 1 đến {max_length} ký tự.")
    return normalized


def register_public_account(
    role: str,
    email: str,
    password: str,
    password_confirmation: str,
    profile: Mapping[str, str],
) -> int:
    if role not in database.PUBLIC_REGISTRATION_ROLES:
        raise ValueError("Loại tài khoản đăng ký không hợp lệ.")
    if password != password_confirmation:
        raise ValueError("Mật khẩu xác nhận chưa khớp.")
    if not isinstance(profile, Mapping):
        raise ValueError("Thông tin đăng ký không hợp lệ.")

    profile_fields = {
        "student": {"full_name", "student_number", "faculty"},
        "teacher": {"full_name", "teacher_number", "faculty"},
        "activity_organizer": {
            "organization_name",
            "representative_name",
            "phone_number",
        },
    }[role]
    if set(profile) != profile_fields:
        raise ValueError("Vui lòng cung cấp đầy đủ thông tin đăng ký.")

    registration_profile = {
        "student_number": "",
        "faculty": "",
        "teacher_number": "",
        "organization_name": "",
        "representative_name": "",
        "phone_number": "",
    }
    if role == "student":
        full_name = _validate_profile_field(profile, "full_name", "Họ và tên", 100)
        registration_profile["student_number"] = _validate_profile_field(
            profile, "student_number", "Mã số sinh viên", 64
        )
        registration_profile["faculty"] = _validate_profile_field(
            profile, "faculty", "Trường/khoa", 120
        )
    elif role == "teacher":
        full_name = _validate_profile_field(profile, "full_name", "Họ và tên", 100)
        registration_profile["teacher_number"] = _validate_profile_field(
            profile, "teacher_number", "Mã giảng viên", 64
        )
        registration_profile["faculty"] = _validate_profile_field(
            profile, "faculty", "Khoa/bộ môn", 120
        )
    else:
        full_name = _validate_profile_field(
            profile, "organization_name", "Tên đơn vị", 100
        )
        registration_profile["organization_name"] = full_name
        registration_profile["representative_name"] = _validate_profile_field(
            profile, "representative_name", "Người đại diện", 100
        )
        phone_number = _validate_profile_field(
            profile, "phone_number", "Số điện thoại", 24
        )
        digits = re.sub(r"\D", "", phone_number)
        if not _PHONE_PATTERN.fullmatch(phone_number) or not 7 <= len(digits) <= 15:
            raise ValueError("Vui lòng nhập số điện thoại hợp lệ.")
        registration_profile["phone_number"] = phone_number

    normalized_email = normalize_email(email)
    password_hash = hash_password(password)
    return database.create_registration_request(
        normalized_email,
        full_name,
        password_hash,
        role,
        registration_profile,
    )


def authenticate_user_with_status(
    email: str,
    password: str,
) -> tuple[sqlite3.Row | None, str | None]:
    try:
        normalized_email = normalize_email(email)
    except ValueError:
        return None, None

    user = database.get_user_by_email(normalized_email)
    if user is None or not verify_password(password, user["password_hash"]):
        return None, None
    if user["approval_status"] == "pending":
        return None, "pending"
    if user["approval_status"] == "rejected":
        return None, "rejected"
    if not user["is_active"]:
        return None, "inactive"
    return user, None


def authenticate_user(email: str, password: str) -> sqlite3.Row | None:
    user, _ = authenticate_user_with_status(email, password)
    return user


def get_current_user(user_id: object) -> sqlite3.Row | None:
    if not isinstance(user_id, int) or isinstance(user_id, bool) or user_id < 1:
        return None
    return database.get_active_user(user_id)


def create_first_administrator(
    username: str,
    email: str,
    password: str,
) -> int | None:
    normalized_username = validate_username(username)
    normalized_email = normalize_email(email)
    password_hash = hash_password(password)
    return database.create_first_administrator(
        normalized_username,
        normalized_email,
        password_hash,
    )
