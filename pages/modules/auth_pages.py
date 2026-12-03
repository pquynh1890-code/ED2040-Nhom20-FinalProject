import sqlite3

import streamlit as st

import auth_service
import database


def _auth_header(kicker: str, title: str, description: str) -> None:
    st.html(f'<div class="auth-kicker">{kicker}</div>')
    st.title(title)
    st.caption(description)


def render_login() -> None:
    form_column = st.columns([1, 1.7, 1])[1]
    with form_column:
        _auth_header(
            "✦ CHÀO MỪNG TRỞ LẠI ✦",
            "Đăng nhập EDUQUEST",
            "Tiếp tục hành trình học tập và khám phá của bạn.",
        )
        with st.form("eduquest_login_form", border=False):
            email = st.text_input("Email", max_chars=254, key="login_email")
            password = st.text_input(
                "Mật khẩu",
                type="password",
                max_chars=auth_service.PASSWORD_MAX_LENGTH,
                key="login_password",
            )
            submitted = st.form_submit_button(
                "Đăng nhập",
                type="primary",
                width="stretch",
            )

        if submitted:
            user, account_status = auth_service.authenticate_user_with_status(
                email,
                password,
            )
            if user is None:
                if account_status == "pending":
                    st.info("Tài khoản đang chờ quản trị viên phê duyệt.")
                elif account_status == "rejected":
                    st.error("Yêu cầu đăng ký đã bị từ chối. Vui lòng liên hệ quản trị viên.")
                else:
                    st.error("Email hoặc mật khẩu không chính xác.")
            else:
                st.session_state[auth_service.SESSION_USER_ID_KEY] = int(user["id"])
                st.rerun()

        st.caption("Chưa có tài khoản? Chọn “Đăng ký tài khoản” trong thanh điều hướng.")


def render_registration() -> None:
    form_column = st.columns([1, 1.7, 1])[1]
    with form_column:
        _auth_header(
            "✦ BẮT ĐẦU HÀNH TRÌNH ✦",
            "Đăng ký tài khoản",
            "Chọn loại tài khoản phù hợp để bắt đầu hành trình EDUQUEST.",
        )
        registration_types = (
            (
                "student",
                "🎓 Sinh viên",
                "Tham gia lớp học và khám phá hành trình RPG.",
            ),
            (
                "teacher",
                "📚 Giáo viên",
                "Tổ chức lớp học và dẫn dắt hoạt động học tập.",
            ),
            (
                "activity_organizer",
                "✦ Đơn vị tổ chức",
                "Kết nối cộng đồng qua sự kiện và thử thách.",
            ),
        )
        selected_role = st.session_state.get("registration_selected_role", "student")
        if selected_role not in database.PUBLIC_REGISTRATION_ROLES:
            selected_role = "student"
            st.session_state["registration_selected_role"] = selected_role

        st.subheader("Loại tài khoản")
        for column, (role, label, description) in zip(
            st.columns(3),
            registration_types,
        ):
            with column.container(
                border=True,
                key=f"registration_card_{role}",
            ):
                st.markdown(f"#### {label}")
                st.caption(description)
                is_selected = selected_role == role
                if st.button(
                    "Đang chọn" if is_selected else f"Chọn {label}",
                    key=f"registration_select_{role}",
                    type="primary" if is_selected else "secondary",
                    width="stretch",
                ):
                    if not is_selected:
                        st.session_state["registration_selected_role"] = role
                        st.rerun()

        role_key = selected_role
        with st.form("eduquest_registration_form", border=False):
            profile: dict[str, str] = {}
            if role_key == "student":
                profile["full_name"] = st.text_input(
                    "Họ và tên",
                    max_chars=100,
                    key="register_student_full_name",
                )
                email = st.text_input(
                    "Email",
                    max_chars=254,
                    key="register_student_email",
                )
                profile["student_number"] = st.text_input(
                    "Mã số sinh viên",
                    max_chars=64,
                    key="register_student_number",
                )
                profile["faculty"] = st.text_input(
                    "Trường/khoa",
                    max_chars=120,
                    key="register_student_faculty",
                )
            elif role_key == "teacher":
                profile["full_name"] = st.text_input(
                    "Họ và tên",
                    max_chars=100,
                    key="register_teacher_full_name",
                )
                email = st.text_input(
                    "Email",
                    max_chars=254,
                    key="register_teacher_email",
                )
                profile["teacher_number"] = st.text_input(
                    "Mã giảng viên",
                    max_chars=64,
                    key="register_teacher_number",
                )
                profile["faculty"] = st.text_input(
                    "Khoa/bộ môn",
                    max_chars=120,
                    key="register_teacher_faculty",
                )
            else:
                profile["organization_name"] = st.text_input(
                    "Tên đơn vị",
                    max_chars=100,
                    key="register_organizer_name",
                )
                profile["representative_name"] = st.text_input(
                    "Người đại diện",
                    max_chars=100,
                    key="register_organizer_representative",
                )
                email = st.text_input(
                    "Email",
                    max_chars=254,
                    key="register_organizer_email",
                )
                profile["phone_number"] = st.text_input(
                    "Số điện thoại",
                    max_chars=24,
                    key="register_organizer_phone",
                )

            password = st.text_input(
                "Mật khẩu",
                type="password",
                max_chars=auth_service.PASSWORD_MAX_LENGTH,
                key=f"register_{role_key}_password",
            )
            password_confirmation = st.text_input(
                "Xác nhận mật khẩu",
                type="password",
                max_chars=auth_service.PASSWORD_MAX_LENGTH,
                key=f"register_{role_key}_password_confirmation",
            )
            submitted = st.form_submit_button(
                "Tạo tài khoản",
                type="primary",
                width="stretch",
            )

        if selected_role == "student":
            st.info("Tài khoản sinh viên được kích hoạt ngay sau khi đăng ký.")
        else:
            st.info("Tài khoản chỉ được sử dụng sau khi quản trị viên phê duyệt.")

        if submitted:
            try:
                user_id = auth_service.register_public_account(
                    selected_role,
                    email,
                    password,
                    password_confirmation,
                    profile,
                )
            except ValueError as error:
                st.error(str(error))
                return
            except sqlite3.IntegrityError as error:
                if "unique constraint failed" not in str(error).casefold():
                    raise
                st.error("Email này đã được đăng ký.")
                return

            if selected_role == "student":
                st.session_state[auth_service.SESSION_USER_ID_KEY] = user_id
                st.rerun()
            st.success("Đã gửi yêu cầu đăng ký. Tài khoản đang chờ quản trị viên phê duyệt.")

        st.caption("Đã có tài khoản? Chọn “Đăng nhập” trong thanh điều hướng.")
