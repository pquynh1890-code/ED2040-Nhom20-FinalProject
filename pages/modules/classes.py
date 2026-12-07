from __future__ import annotations

import sqlite3

import streamlit as st

import auth_service
import database
from pages.modules.visual_components import (
    render_page_banner,
    render_section_header,
)


_STATUS_LABELS = {"open": "Đang mở", "closed": "Đã đóng"}
_STATUS_FILTERS = {
    "Tất cả": "all",
    "Đang mở": "open",
    "Đã đóng": "closed",
}


def _notify_success(message: str) -> None:
    st.session_state["class_management_notice"] = message
    st.rerun()


def _render_notice() -> None:
    notice = st.session_state.pop("class_management_notice", None)
    if notice:
        st.success(notice)


def _require_user(roles: tuple[str, ...]) -> sqlite3.Row:
    user_id = st.session_state.get(auth_service.SESSION_USER_ID_KEY)
    user = auth_service.get_current_user(user_id)
    if user is None or user["role"] not in roles:
        st.error("Bạn không có quyền truy cập chức năng quản lý lớp học.")
        st.stop()
    return user


def _class_label(classroom: sqlite3.Row) -> str:
    return (
        f"{classroom['name']} · {classroom['class_code'] or 'Chưa có mã'} "
        f"· {_STATUS_LABELS.get(classroom['status'], 'Không xác định')}"
    )


def _render_class_list(classes: list[sqlite3.Row]) -> None:
    if not classes:
        return
    st.dataframe(
        [
            {
                "Tên lớp": classroom["name"],
                "Mã lớp": classroom["class_code"] or "—",
                "Môn học": classroom["subject"] or "—",
                "Năm học": classroom["school_year"] or "—",
                "Giáo viên": classroom["teacher_name"] or "Chưa xác định",
                "Sinh viên": classroom["student_count"],
                "Trạng thái": _STATUS_LABELS.get(
                    classroom["status"],
                    "Không xác định",
                ),
            }
            for classroom in classes
        ],
        alt="Danh sách lớp học, giáo viên phụ trách, số sinh viên và trạng thái",
        hide_index=True,
    )


def _render_members(
    classroom: sqlite3.Row,
    actor_id: int,
    can_remove_members: bool,
) -> None:
    st.subheader("Thành viên lớp")
    members = database.list_class_members(int(classroom["id"]), actor_id)
    if not members:
        st.info("Lớp chưa có sinh viên tham gia.")
        return

    st.dataframe(
        [
            {
                "Họ và tên": member["full_name"],
                "Email": member["email"],
                "Ngày tham gia": member["joined_at"],
            }
            for member in members
        ],
        alt=f"Danh sách {len(members)} sinh viên trong lớp {classroom['name']}",
        hide_index=True,
    )
    if not can_remove_members:
        return

    members_by_id = {int(member["id"]): member for member in members}
    member_id = st.selectbox(
        "Chọn sinh viên cần xóa khỏi lớp",
        options=list(members_by_id),
        format_func=lambda value: (
            f"{members_by_id[value]['full_name']} "
            f"({members_by_id[value]['email']})"
        ),
        key=f"class_remove_member_{classroom['id']}",
    )
    confirm_remove = st.checkbox(
        "Xác nhận xóa sinh viên khỏi lớp",
        key=f"class_confirm_remove_{classroom['id']}",
    )
    if st.button(
        "Xóa sinh viên khỏi lớp",
        key=f"class_remove_member_button_{classroom['id']}",
        disabled=not confirm_remove,
    ):
        try:
            database.remove_class_member(
                int(classroom["id"]),
                actor_id,
                member_id,
            )
        except (LookupError, PermissionError, ValueError) as error:
            st.error(str(error))
        else:
            _notify_success("Đã xóa sinh viên khỏi lớp.")


def _render_class_details(
    classroom: sqlite3.Row,
    actor: sqlite3.Row,
    can_manage: bool,
) -> None:
    st.subheader(classroom["name"])
    metric_columns = st.columns(3)
    metric_columns[0].metric("Sinh viên", classroom["student_count"])
    metric_columns[1].metric(
        "Trạng thái",
        _STATUS_LABELS.get(classroom["status"], "Không xác định"),
    )
    metric_columns[2].metric("Năm học", classroom["school_year"] or "—")

    details_column, teacher_column = st.columns(2)
    with details_column.container(border=True):
        st.markdown(f"**Mã lớp:** {classroom['class_code'] or 'Chưa có'}")
        st.markdown(f"**Môn học:** {classroom['subject'] or 'Chưa cập nhật'}")
        st.markdown(f"**Mô tả:** {classroom['description'] or 'Chưa có mô tả.'}")
    with teacher_column.container(border=True):
        st.markdown(f"**Giáo viên:** {classroom['teacher_name'] or 'Chưa xác định'}")
        if classroom["teacher_email"]:
            st.markdown(f"**Email giáo viên:** {classroom['teacher_email']}")
        if can_manage and classroom["join_code"]:
            st.markdown(f"**Mã tham gia:** `{classroom['join_code']}`")

    _render_members(classroom, int(actor["id"]), can_manage)
    if can_manage:
        _render_management(classroom, int(actor["id"]))


def _handle_class_write(action) -> bool:
    try:
        action()
    except sqlite3.IntegrityError as error:
        message = str(error).casefold()
        if "class_code" in message:
            st.error("Mã lớp này đã được sử dụng.")
        else:
            raise
    except (LookupError, PermissionError, ValueError) as error:
        st.error(str(error))
    else:
        _notify_success("Đã lưu thay đổi lớp học.")
    return False


def _render_management(classroom: sqlite3.Row, actor_id: int) -> None:
    class_id = int(classroom["id"])
    st.subheader("Quản lý lớp")
    with st.form(f"class_edit_form_{class_id}"):
        name = st.text_input(
            "Tên lớp",
            value=classroom["name"],
            max_chars=100,
            key=f"class_edit_name_{class_id}",
        )
        class_code = st.text_input(
            "Mã lớp",
            value=classroom["class_code"] or "",
            max_chars=32,
            key=f"class_edit_code_{class_id}",
        )
        subject = st.text_input(
            "Môn học",
            value=classroom["subject"] or "",
            max_chars=100,
            key=f"class_edit_subject_{class_id}",
        )
        school_year = st.text_input(
            "Năm học",
            value=classroom["school_year"] or "",
            max_chars=20,
            key=f"class_edit_year_{class_id}",
        )
        description = st.text_area(
            "Mô tả",
            value=classroom["description"] or "",
            max_chars=1000,
            key=f"class_edit_description_{class_id}",
        )
        save_submitted = st.form_submit_button("Lưu thông tin lớp")

    if save_submitted:
        _handle_class_write(
            lambda: database.update_class(
                class_id,
                actor_id,
                name,
                class_code,
                description,
                subject,
                school_year,
            )
        )

    status_label = "Đóng lớp" if classroom["status"] == "open" else "Mở lại lớp"
    if st.button(
        status_label,
        key=f"class_toggle_status_{class_id}",
        type="secondary",
    ):
        next_status = "closed" if classroom["status"] == "open" else "open"
        try:
            database.set_class_status(class_id, actor_id, next_status)
        except (LookupError, PermissionError, ValueError) as error:
            st.error(str(error))
        else:
            _notify_success(
                f"Đã cập nhật trạng thái: {_STATUS_LABELS[next_status]}."
            )

    can_delete = classroom["status"] == "closed" and classroom["student_count"] == 0
    if not can_delete:
        st.caption("Chỉ xóa được lớp đã đóng và không còn sinh viên.")
    confirm_delete = st.checkbox(
        "Tôi xác nhận xóa vĩnh viễn lớp này",
        key=f"class_confirm_delete_{class_id}",
        disabled=not can_delete,
    )
    if st.button(
        "Xóa lớp",
        key=f"class_delete_{class_id}",
        disabled=not can_delete or not confirm_delete,
    ):
        try:
            database.delete_class(class_id, actor_id)
        except (LookupError, PermissionError, ValueError) as error:
            st.error(str(error))
        else:
            _notify_success("Đã xóa lớp học.")


def _render_teacher(user: sqlite3.Row) -> None:
    teacher_id = int(user["id"])
    render_page_banner(
        key="teacher_classes",
        eyebrow="Quản lý giảng dạy",
        title="Quản lý lớp học",
        description="Tạo lớp, theo dõi thành viên và quản lý thông tin giảng dạy.",
        image="academy_classroom_pixel.png",
        image_alt="Lớp học pixel-art với bảng giảng dạy và bàn học",
        pixel_art=True,
    )

    classes = database.list_teacher_classes(teacher_id)
    with st.container(horizontal=True):
        st.metric("Lớp phụ trách", len(classes), border=True)
        st.metric(
            "Lớp đang mở",
            sum(classroom["status"] == "open" for classroom in classes),
            border=True,
        )
        st.metric(
            "Lượt thành viên",
            sum(int(classroom["student_count"]) for classroom in classes),
            border=True,
        )
    render_section_header(
        key="teacher_class_roster",
        eyebrow="Sổ lớp học",
        title="Các lớp của tôi",
        description="Theo dõi danh sách, sĩ số và trạng thái lớp học.",
        icon=":material/class:",
    )

    with st.expander("Tạo lớp học mới", expanded=False):
        with st.form("create_class_form", clear_on_submit=True):
            name = st.text_input("Tên lớp", max_chars=100)
            class_code = st.text_input(
                "Mã lớp",
                max_chars=32,
                help="Mã định danh do giáo viên chọn; phải là duy nhất.",
            )
            subject = st.text_input("Môn học", max_chars=100)
            school_year = st.text_input(
                "Năm học",
                max_chars=20,
                placeholder="Ví dụ: 2026–2027",
            )
            description = st.text_area("Mô tả", max_chars=1000)
            submitted = st.form_submit_button(
                "Tạo lớp và sinh mã tham gia",
                type="primary",
                width="stretch",
            )
        if submitted:
            try:
                database.create_class(
                    teacher_id,
                    name,
                    class_code,
                    description,
                    subject,
                    school_year,
                )
            except sqlite3.IntegrityError as error:
                if "class_code" not in str(error).casefold():
                    raise
                st.error("Mã lớp này đã được sử dụng.")
            except (PermissionError, ValueError) as error:
                st.error(str(error))
            else:
                _notify_success("Đã tạo lớp. Mã tham gia được sinh tự động.")

    if not classes:
        st.info("Bạn chưa quản lý lớp nào. Tạo lớp đầu tiên để bắt đầu.")
        return

    filters = st.columns([2, 1])
    search = filters[0].text_input(
        "Tìm lớp",
        placeholder="Tên lớp, mã lớp hoặc môn học",
        key="teacher_class_search",
    ).strip().casefold()
    status_label = filters[1].selectbox(
        "Trạng thái",
        options=tuple(_STATUS_FILTERS),
        key="teacher_class_status_filter",
    )
    filtered_classes = [
        classroom
        for classroom in classes
        if (
            _STATUS_FILTERS[status_label] == "all"
            or classroom["status"] == _STATUS_FILTERS[status_label]
        )
        and (
            not search
            or any(
                search in str(classroom[field] or "").casefold()
                for field in ("name", "class_code", "subject", "school_year")
            )
        )
    ]
    st.caption(f"{len(filtered_classes)} / {len(classes)} lớp")
    _render_class_list(filtered_classes)
    if not filtered_classes:
        st.info("Không tìm thấy lớp phù hợp.")
        return

    selected_id = st.selectbox(
        "Chọn lớp để xem hoặc chỉnh sửa",
        options=[int(classroom["id"]) for classroom in filtered_classes],
        format_func=lambda class_id: _class_label(
            next(item for item in filtered_classes if item["id"] == class_id)
        ),
        key="teacher_selected_class",
    )
    classroom = database.get_class(selected_id, teacher_id)
    _render_class_details(classroom, user, can_manage=True)


def _render_student(user: sqlite3.Row) -> None:
    student_id = int(user["id"])
    render_page_banner(
        key="student_classes",
        eyebrow="Cộng đồng học tập",
        title="Lớp học của tôi",
        description=(
            "Tham gia lớp bằng mã do giáo viên cung cấp và theo dõi các thành viên."
        ),
        image="academy_classroom_pixel.png",
        image_alt="Không gian lớp học nơi sinh viên tham gia hành trình học tập",
        pixel_art=True,
    )

    with st.form("join_class_form", clear_on_submit=True):
        join_code = st.text_input(
            "Mã tham gia lớp",
            max_chars=8,
            placeholder="Nhập mã 8 ký tự",
        )
        join_submitted = st.form_submit_button(
            "Tham gia lớp",
            type="primary",
        )
    if join_submitted:
        try:
            database.join_class(student_id, join_code)
        except (LookupError, PermissionError, ValueError) as error:
            st.error(str(error))
        else:
            _notify_success("Bạn đã tham gia lớp.")

    classes = database.list_student_classes(student_id)
    with st.container(horizontal=True):
        st.metric("Lớp đã tham gia", len(classes), border=True)
        st.metric(
            "Lớp đang mở",
            sum(classroom["status"] == "open" for classroom in classes),
            border=True,
        )
    if not classes:
        st.info("Bạn chưa tham gia lớp nào.")
        return

    render_section_header(
        key="student_class_roster",
        eyebrow="Cộng đồng học tập",
        title="Danh sách lớp học",
        description="Mở một lớp để xem thông tin và thành viên.",
        icon=":material/groups:",
    )
    _render_class_list(classes)
    selected_id = st.selectbox(
        "Chọn lớp để xem thông tin",
        options=[int(classroom["id"]) for classroom in classes],
        format_func=lambda class_id: _class_label(
            next(item for item in classes if item["id"] == class_id)
        ),
        key="student_selected_class",
    )
    classroom = database.get_class(selected_id, student_id)
    _render_class_details(classroom, user, can_manage=False)

    if classroom["status"] == "open":
        confirm_leave = st.checkbox(
            "Tôi xác nhận rời khỏi lớp",
            key=f"class_confirm_leave_{selected_id}",
        )
        if st.button(
            "Rời khỏi lớp",
            key=f"class_leave_{selected_id}",
            disabled=not confirm_leave,
        ):
            try:
                database.leave_class(selected_id, student_id)
            except (LookupError, PermissionError, ValueError) as error:
                st.error(str(error))
            else:
                _notify_success("Bạn đã rời khỏi lớp.")
    else:
        st.caption("Lớp đã đóng; thành viên không thể tự rời lớp.")


def _render_administrator(user: sqlite3.Row) -> None:
    administrator_id = int(user["id"])
    render_page_banner(
        key="administrator_classes",
        eyebrow="Giám sát hệ thống",
        title="Quản lý tất cả lớp học",
        description="Tìm kiếm, kiểm tra sĩ số và xử lý lớp học trên toàn hệ thống.",
        image="admin_tower_pixel.png",
        image_alt="Tháp quản trị EDUQUEST nhìn ra thành phố học tập",
        pixel_art=True,
    )

    filters = st.columns([2, 1])
    search = filters[0].text_input(
        "Tìm theo tên lớp, mã lớp hoặc giáo viên",
        key="administrator_class_search",
    )
    status_label = filters[1].selectbox(
        "Trạng thái",
        options=tuple(_STATUS_FILTERS),
        key="administrator_class_status_filter",
    )
    classes = database.search_all_classes(
        administrator_id,
        search,
        _STATUS_FILTERS[status_label],
    )
    with st.container(horizontal=True):
        st.metric("Lớp phù hợp", len(classes), border=True)
        st.metric(
            "Đang mở",
            sum(classroom["status"] == "open" for classroom in classes),
            border=True,
        )
        st.metric(
            "Lượt ghi danh",
            sum(int(classroom["student_count"]) for classroom in classes),
            border=True,
        )
    if not classes:
        st.info("Không có lớp học phù hợp với bộ lọc.")
        return

    _render_class_list(classes)
    selected_id = st.selectbox(
        "Chọn lớp cần xem hoặc xử lý",
        options=[int(classroom["id"]) for classroom in classes],
        format_func=lambda class_id: _class_label(
            next(item for item in classes if item["id"] == class_id)
        ),
        key="administrator_selected_class",
    )
    classroom = database.get_class(selected_id, administrator_id)
    teachers = database.list_active_teachers(administrator_id)
    if teachers:
        teachers_by_id = {int(teacher["id"]): teacher for teacher in teachers}
        current_owner_id = classroom["teacher_id"]
        default_owner_index = (
            list(teachers_by_id).index(current_owner_id)
            if current_owner_id in teachers_by_id
            else 0
        )
        selected_teacher_id = st.selectbox(
            "Giáo viên phụ trách",
            options=list(teachers_by_id),
            index=default_owner_index,
            format_func=lambda teacher_id: (
                f"{teachers_by_id[teacher_id]['full_name']} "
                f"({teachers_by_id[teacher_id]['email']})"
            ),
            key=f"administrator_class_owner_{selected_id}",
        )
        if st.button(
            "Gán giáo viên phụ trách",
            key=f"administrator_assign_owner_{selected_id}",
        ):
            try:
                database.assign_class_owner(
                    selected_id,
                    administrator_id,
                    selected_teacher_id,
                )
            except (LookupError, PermissionError, ValueError) as error:
                st.error(str(error))
            else:
                _notify_success("Đã cập nhật giáo viên phụ trách.")
    else:
        st.warning(
            "Chưa có giáo viên đang hoạt động để phụ trách lớp. "
            "Tạo hoặc phê duyệt tài khoản Teacher trước."
        )
    _render_class_details(classroom, user, can_manage=True)


def render() -> None:
    _render_notice()
    user = _require_user(("teacher", "student", "administrator"))
    if user["role"] == "teacher":
        _render_teacher(user)
    elif user["role"] == "student":
        _render_student(user)
    else:
        _render_administrator(user)
