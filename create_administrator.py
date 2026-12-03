from __future__ import annotations

import getpass
import sqlite3

import auth_service
import database


def main() -> int:
    database.initialize_database()
    if database.has_administrator():
        print("SQLite đã có tài khoản Administrator; không tạo tài khoản mới.")
        return 0

    username = input("Tên đăng nhập: ")
    email = input("Email: ")
    password = getpass.getpass("Mật khẩu: ")
    password_confirmation = getpass.getpass("Xác nhận mật khẩu: ")
    if password != password_confirmation:
        print("Mật khẩu xác nhận chưa khớp.")
        return 1

    try:
        user_id = auth_service.create_first_administrator(
            username,
            email,
            password,
        )
    except ValueError as error:
        print(f"Không thể tạo Administrator: {error}")
        return 1
    except sqlite3.IntegrityError as error:
        if "unique constraint failed" not in str(error).casefold():
            raise
        print("Username hoặc email này đã được sử dụng.")
        return 1

    if user_id is None:
        print("Một Administrator đã được tạo; không tạo tài khoản mới.")
        return 0

    print(f"Đã tạo Administrator '{username.strip()}' ({email.strip()}).")
    print("Đăng nhập EDUQUEST bằng email và mật khẩu vừa khởi tạo.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
