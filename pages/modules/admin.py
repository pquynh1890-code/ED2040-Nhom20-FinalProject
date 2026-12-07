from __future__ import annotations

import sqlite3

import streamlit as st

import auth_service
import database
from pages.modules.visual_components import render_page_banner


def _require_administrator() -> sqlite3.Row:
    user_id = st.session_state.get(auth_service.SESSION_USER_ID_KEY)
    user = auth_service.get_current_user(user_id)
    if user is None or user["role"] != "administrator":
        st.error("Chỉ quản trị viên mới có thể quản lý tài khoản.")
        st.stop()
    return user


def render_registration_requests() -> None:
    administrator = _require_administrator()
    render_page_banner(
        key="registration_requests",
        eyebrow="Quản trị tài khoản",
        title="Yêu cầu đăng ký",
        description="Xem thông tin và phê duyệt tài khoản Giáo viên hoặc Đơn vị tổ chức.",
        image="admin_tower_pixel.png",
        image_alt="Tháp quản trị EDUQUEST nhìn ra thành phố học tập",
        pixel_art=True,
    )

    notice = st.session_state.get("admin_request_notice")
    if notice:
        st.success(notice)
        del st.session_state["admin_request_notice"]

    requests = database.list_pending_registration_requests()
    if not requests:
        st.info("Hiện không có yêu cầu đăng ký nào đang chờ duyệt.")
        return

    request_by_id = {int(request["id"]): request for request in requests}
    st.dataframe(
        [
            {
                "Tên đăng ký": request["full_name"],
                "Email": request["email"],
                "Loại tài khoản": auth_service.ROLE_LABELS[request["role"]],
                "Ngày gửi": request["created_at"],
            }
            for request in requests
        ],
        alt="Danh sách yêu cầu đăng ký đang chờ quản trị viên xem xét",
        hide_index=True,
    )
    selected_id = st.selectbox(
        "Chọn yêu cầu cần xem xét",
        options=list(request_by_id),
        format_func=lambda user_id: (
            f"{request_by_id[user_id]['full_name']} "
            f"({request_by_id[user_id]['email']})"
        ),
        key="admin_selected_registration_request",
    )
    request = request_by_id[selected_id]
    with st.container(border=True):
        st.subheader(request["full_name"])
        st.write(f"**Email:** {request['email']}")
        st.write(
            f"**Loại tài khoản:** {auth_service.ROLE_LABELS[request['role']]}"
        )
        if request["role"] == "teacher":
            st.write(f"**Mã giảng viên:** {request['teacher_number']}")
            st.write(f"**Khoa/bộ môn:** {request['faculty']}")
        else:
            st.write(f"**Người đại diện:** {request['representative_name']}")
            st.write(f"**Số điện thoại:** {request['phone_number']}")
        st.caption(f"Thời gian gửi: {request['created_at']}")

    with st.form(f"review_registration_request_{selected_id}"):
        approve_column, reject_column = st.columns(2)
        approve_submitted = approve_column.form_submit_button(
            "Phê duyệt",
            type="primary",
            width="stretch",
        )
        reject_submitted = reject_column.form_submit_button(
            "Từ chối yêu cầu",
            width="stretch",
        )

    decision = (
        "approve"
        if approve_submitted
        else "reject"
        if reject_submitted
        else None
    )
    if decision is not None:
        try:
            database.review_registration_request(
                selected_id,
                decision,
                int(administrator["id"]),
            )
        except (LookupError, PermissionError, ValueError) as error:
            st.error(str(error))
        else:
            st.session_state["admin_request_notice"] = (
                "Đã phê duyệt tài khoản."
                if decision == "approve"
                else "Đã từ chối yêu cầu đăng ký."
            )
            st.rerun()


def render_user_management() -> None:
    administrator = _require_administrator()
    render_page_banner(
        key="user_management",
        eyebrow="Quản trị tài khoản",
        title="Quản lý tài khoản",
        description="Tạo tài khoản, phân vai trò và tạm ngưng quyền truy cập.",
        image="admin_tower_pixel.png",
        image_alt="Tháp quản trị EDUQUEST nhìn ra thành phố học tập",
        pixel_art=True,
    )

    st.subheader("Tạo tài khoản")
    with st.form("admin_create_user", clear_on_submit=True):
        full_name = st.text_input("Họ và tên", max_chars=100)
        email = st.text_input("Email", max_chars=254)
        role = st.selectbox(
            "Vai trò",
            options=database.USER_ROLES,
            format_func=lambda value: auth_service.ROLE_LABELS[value],
        )
        password = st.text_input(
            "Mật khẩu tạm thời",
            type="password",
            max_chars=auth_service.PASSWORD_MAX_LENGTH,
        )
        confirmation = st.text_input(
            "Xác nhận mật khẩu",
            type="password",
            max_chars=auth_service.PASSWORD_MAX_LENGTH,
        )
        create_submitted = st.form_submit_button("Tạo tài khoản", type="primary")

    if create_submitted:
        if role not in database.USER_ROLES:
            st.error("Vai trò không hợp lệ.")
        elif password != confirmation:
            st.error("Mật khẩu xác nhận chưa khớp.")
        else:
            try:
                normalized_email = auth_service.normalize_email(email)
                normalized_name = auth_service.validate_full_name(full_name)
                password_hash = auth_service.hash_password(password)
                database.create_user(
                    int(administrator["id"]),
                    normalized_email,
                    normalized_name,
                    password_hash,
                    role,
                )
            except ValueError as error:
                st.error(str(error))
            except sqlite3.IntegrityError as error:
                if "unique constraint failed" not in str(error).casefold():
                    raise
                st.error("Email này đã được đăng ký.")
            else:
                st.session_state["admin_account_notice"] = "Đã tạo tài khoản mới."
                st.rerun()

    notice = st.session_state.get("admin_account_notice")
    if notice:
        st.success(notice)
        del st.session_state["admin_account_notice"]

    st.subheader("Tài khoản hiện có")
    users = database.list_users()
    if not users:
        st.info("Chưa có tài khoản.")
        return

    st.dataframe(
        [
            {
                "Họ và tên": user["full_name"],
                "Email": user["email"],
                "Vai trò": auth_service.ROLE_LABELS[user["role"]],
                "Trạng thái": (
                    "Chờ duyệt"
                    if user["approval_status"] == "pending"
                    else "Đã từ chối"
                    if user["approval_status"] == "rejected"
                    else "Đang hoạt động"
                    if user["is_active"]
                    else "Đã tạm ngưng"
                ),
                "Ngày tạo": user["created_at"],
            }
            for user in users
        ],
        alt="Danh sách tài khoản, vai trò và trạng thái hoạt động",
        hide_index=True,
    )

    user_by_id = {int(user["id"]): user for user in users}
    selected_id = st.selectbox(
        "Chọn tài khoản cần cập nhật",
        options=list(user_by_id),
        format_func=lambda user_id: (
            f"{user_by_id[user_id]['full_name']} "
            f"({user_by_id[user_id]['email']})"
        ),
        key="admin_selected_user_id",
    )
    selected_user = user_by_id[selected_id]
    with st.form(f"admin_update_user_{selected_id}"):
        updated_role = st.selectbox(
            "Vai trò mới",
            options=database.USER_ROLES,
            index=database.USER_ROLES.index(selected_user["role"]),
            format_func=lambda value: auth_service.ROLE_LABELS[value],
            key=f"admin_user_role_{selected_id}",
        )
        is_active = st.checkbox(
            "Tài khoản đang hoạt động",
            value=bool(selected_user["is_active"]),
            key=f"admin_user_active_{selected_id}",
        )
        update_submitted = st.form_submit_button("Lưu thay đổi")

    if update_submitted:
        if updated_role not in database.USER_ROLES:
            st.error("Vai trò không hợp lệ.")
        else:
            try:
                database.update_user_access(
                    int(administrator["id"]),
                    selected_id,
                    updated_role,
                    is_active,
                )
            except (LookupError, ValueError) as error:
                st.error(str(error))
            else:
                st.session_state["admin_account_notice"] = "Đã cập nhật quyền tài khoản."
                st.rerun()
