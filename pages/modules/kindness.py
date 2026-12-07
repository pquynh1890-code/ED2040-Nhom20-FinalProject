from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
import sqlite3
from typing import Any, Callable

import streamlit as st

import auth_service
import database
import kindness_service
import quest_service
from pages.modules.visual_components import (
    render_mobile_tab_hint,
    render_page_banner,
)


_CATEGORY_ICONS = {
    "peer_support": ":material/group:",
    "environment": ":material/forest:",
    "campus_care": ":material/cleaning_services:",
    "knowledge_sharing": ":material/menu_book:",
    "volunteering": ":material/volunteer_activism:",
    "personal_growth": ":material/trending_up:",
    "community": ":material/diversity_3:",
}
_ACTIVITY_STATUS_LABELS = {
    "draft": "Bản nháp",
    "published": "Đang mở đăng ký",
    "paused": "Tạm dừng",
    "ended": "Đã kết thúc",
}
_REGISTRATION_STATUS_LABELS = {
    "pending": "Chờ duyệt",
    "approved": "Đã duyệt",
    "rejected": "Bị từ chối",
}
_ATTENDANCE_LABELS = {
    "not_checked": "Chưa điểm danh",
    "present": "Có mặt",
    "absent": "Vắng mặt",
}
_COMPLETION_STATUS_LABELS = {
    "not_submitted": "Chưa gửi minh chứng",
    "under_review": "Chờ xác nhận",
    "rejected": "Cần bổ sung minh chứng",
    "completed": "Đã hoàn thành",
}
_ACTIVITY_STATUS_COLORS = {
    "draft": "gray",
    "published": "green",
    "paused": "orange",
    "ended": "blue",
}
_REGISTRATION_STATUS_COLORS = {
    "pending": "orange",
    "approved": "green",
    "rejected": "red",
}
_COMPLETION_STATUS_COLORS = {
    "not_submitted": "gray",
    "under_review": "orange",
    "rejected": "red",
    "completed": "green",
}


def _require_user(
    roles: tuple[str, ...] = (
        "administrator",
        "teacher",
        "activity_organizer",
        "student",
    ),
) -> sqlite3.Row:
    user_id = st.session_state.get(auth_service.SESSION_USER_ID_KEY)
    user = auth_service.get_current_user(user_id)
    if user is None or user["role"] not in roles:
        st.error("Bạn không có quyền truy cập Kindness Journey.")
        st.stop()
    return user


def _handle(action: Callable[[], Any]) -> Any:
    try:
        result = action()
        return True if result is None else result
    except sqlite3.IntegrityError:
        st.error("Không thể lưu do dữ liệu đã tồn tại hoặc đang được sử dụng.")
    except (LookupError, PermissionError, ValueError, RuntimeError, OSError) as error:
        st.error(str(error))
    return None


def _notify(message: str) -> None:
    st.session_state["kindness_notice"] = message
    st.rerun()


def _render_notice() -> None:
    message = st.session_state.pop("kindness_notice", None)
    if message:
        st.success(message)


def _datetime_utc(day: date, clock: time) -> str:
    return (
        datetime.combine(day, clock)
        .replace(tzinfo=timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )


def _activity_datetime(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(
        timezone.utc
    )


def _render_create_activity(actor: sqlite3.Row) -> None:
    role = actor["role"]
    if role == "teacher":
        scopes = {
            int(row["id"]): row
            for row in database.list_teacher_classes(int(actor["id"]))
            if row["status"] == "open"
        }
        if not scopes:
            st.info("Bạn cần có lớp đang mở để tạo hoạt động Kindness Journey.")
            return
        events: dict[int, sqlite3.Row] = {}
    else:
        events = {
            int(row["id"]): row
            for row in quest_service.list_events(int(actor["id"]))
            if row["status"] == "open" and row["can_manage_quests"]
        }
        if not events:
            st.info(
                "Chưa có sự kiện đang mở được Administrator phân quyền quản lý cho bạn."
            )
            return
        scopes = {}

    st.subheader("Tạo hoạt động")
    start_default = datetime.now(timezone.utc).date() + timedelta(days=1)
    end_default = start_default + timedelta(days=1)
    with st.form("kindness_activity_create_form"):
        title = st.text_input("Tên hoạt động", max_chars=120)
        description = st.text_area("Mô tả hoạt động", max_chars=3000)
        categories = list(kindness_service.ACTIVITY_CATEGORIES)
        category = st.selectbox(
            "Nhóm hoạt động",
            categories,
            format_func=lambda value: kindness_service.ACTIVITY_CATEGORIES[value],
        )
        if role == "teacher":
            class_id = st.selectbox(
                "Lớp phụ trách",
                list(scopes),
                format_func=lambda value: (
                    f"{scopes[value]['name']} · "
                    f"{scopes[value]['class_code'] or 'Chưa có mã'}"
                ),
            )
            event_id = None
            rewards_allowed = True
        else:
            event_id = st.selectbox(
                "Sự kiện được phân quyền",
                list(events),
                format_func=lambda value: events[value]["title"],
            )
            class_id = None
            rewards_allowed = bool(events[event_id]["can_grant_rewards"])

        start_col, end_col = st.columns(2)
        start_day = start_col.date_input("Ngày bắt đầu", value=start_default)
        start_clock = start_col.time_input("Giờ bắt đầu", value=time(9, 0))
        end_day = end_col.date_input("Ngày kết thúc", value=end_default)
        end_clock = end_col.time_input("Giờ kết thúc", value=time(17, 0))
        location = st.text_input("Địa điểm", max_chars=250)
        eligibility = st.text_area(
            "Điều kiện tham gia (không bắt buộc)", max_chars=1000
        )
        has_capacity = st.checkbox("Giới hạn số người tham gia")
        capacity = (
            st.number_input("Số lượng tối đa", min_value=1, max_value=5000, value=40)
            if has_capacity
            else None
        )
        xp_col, gp_col = st.columns(2)
        xp_reward = xp_col.number_input(
            "Thưởng XP sau khi xác nhận",
            min_value=0,
            max_value=10000,
            value=50 if rewards_allowed else 0,
            step=10,
            disabled=not rewards_allowed,
        )
        gp_reward = gp_col.number_input(
            "Thưởng GP sau khi xác nhận",
            min_value=0,
            max_value=10000,
            value=10 if rewards_allowed else 0,
            step=5,
            disabled=not rewards_allowed,
        )
        requires_certificate = st.checkbox("Cấp chứng nhận điện tử khi hoàn thành")
        st.caption(
            "Chứng nhận EDUQUEST là hồ sơ điện tử của nền tảng, "
            "không thay thế xác nhận chính thức của nhà trường."
        )
        submitted = st.form_submit_button("Lưu bản nháp", type="primary")

    if submitted:
        result = _handle(
            lambda: kindness_service.create_activity(
                actor_id=int(actor["id"]),
                title=title,
                description=description,
                category=category,
                starts_at=_datetime_utc(start_day, start_clock),
                ends_at=_datetime_utc(end_day, end_clock),
                location=location,
                capacity=int(capacity) if capacity is not None else None,
                eligibility=eligibility,
                xp_reward=int(xp_reward),
                gp_reward=int(gp_reward),
                requires_certificate=requires_certificate,
                event_id=event_id,
                class_id=class_id,
            )
        )
        if result is not None:
            _notify("Đã lưu hoạt động dưới dạng bản nháp.")


def _render_edit_activity(actor_id: int, activity: sqlite3.Row) -> None:
    if activity["status"] == "ended":
        return
    start = _activity_datetime(activity["starts_at"])
    end = _activity_datetime(activity["ends_at"])
    with st.expander("Chỉnh sửa thông tin hoạt động"):
        with st.form(f"kindness_activity_edit_{activity['id']}"):
            title = st.text_input(
                "Tên hoạt động", value=activity["title"], max_chars=120
            )
            description = st.text_area(
                "Mô tả hoạt động", value=activity["description"], max_chars=3000
            )
            categories = list(kindness_service.ACTIVITY_CATEGORIES)
            category = st.selectbox(
                "Nhóm hoạt động",
                categories,
                index=categories.index(activity["category"]),
                format_func=lambda value: kindness_service.ACTIVITY_CATEGORIES[value],
            )
            start_col, end_col = st.columns(2)
            start_day = start_col.date_input(
                "Ngày bắt đầu", value=start.date(), key=f"kindness_start_day_{activity['id']}"
            )
            start_clock = start_col.time_input(
                "Giờ bắt đầu",
                value=start.time().replace(tzinfo=None),
                key=f"kindness_start_time_{activity['id']}",
            )
            end_day = end_col.date_input(
                "Ngày kết thúc", value=end.date(), key=f"kindness_end_day_{activity['id']}"
            )
            end_clock = end_col.time_input(
                "Giờ kết thúc",
                value=end.time().replace(tzinfo=None),
                key=f"kindness_end_time_{activity['id']}",
            )
            location = st.text_input(
                "Địa điểm", value=activity["location"], max_chars=250
            )
            eligibility = st.text_area(
                "Điều kiện tham gia",
                value=activity["eligibility"],
                max_chars=1000,
            )
            limited = st.checkbox(
                "Giới hạn số người tham gia",
                value=activity["capacity"] is not None,
            )
            capacity = (
                st.number_input(
                    "Số lượng tối đa",
                    min_value=1,
                    max_value=5000,
                    value=max(1, int(activity["capacity"] or 1)),
                )
                if limited
                else None
            )
            rewards_allowed = (
                actor_id == int(activity["created_by"])
                and (
                    activity["event_id"] is None
                    or bool(activity["event_can_grant_rewards"])
                )
            )
            if not rewards_allowed and (
                activity["xp_reward"] or activity["gp_reward"]
            ):
                st.caption(
                    "Sự kiện không cấp quyền thưởng; phần thưởng hiện có được giữ nguyên."
                )
                xp_reward = int(activity["xp_reward"])
                gp_reward = int(activity["gp_reward"])
            else:
                reward_col, gp_col = st.columns(2)
                xp_reward = reward_col.number_input(
                    "Thưởng XP", min_value=0, max_value=10000,
                    value=int(activity["xp_reward"]), step=10,
                    disabled=not rewards_allowed,
                )
                gp_reward = gp_col.number_input(
                    "Thưởng GP", min_value=0, max_value=10000,
                    value=int(activity["gp_reward"]), step=5,
                    disabled=not rewards_allowed,
                )
            requires_certificate = st.checkbox(
                "Cấp chứng nhận điện tử",
                value=bool(activity["requires_certificate"]),
            )
            submitted = st.form_submit_button("Lưu thay đổi")
        if submitted:
            result = _handle(
                lambda: kindness_service.update_activity(
                    actor_id=actor_id,
                    activity_id=int(activity["id"]),
                    title=title,
                    description=description,
                    category=category,
                    starts_at=_datetime_utc(start_day, start_clock),
                    ends_at=_datetime_utc(end_day, end_clock),
                    location=location,
                    capacity=int(capacity) if capacity is not None else None,
                    eligibility=eligibility,
                    xp_reward=int(xp_reward),
                    gp_reward=int(gp_reward),
                    requires_certificate=requires_certificate,
                )
            )
            if result is not None:
                _notify("Đã cập nhật hoạt động.")


def _render_activity_status_controls(
    actor: sqlite3.Row, activity: sqlite3.Row
) -> None:
    if (
        actor["role"] == "activity_organizer"
        and activity["event_id"] is not None
        and not activity["event_can_manage_quests"]
    ):
        st.caption("Sự kiện hiện không cấp quyền quản lý trạng thái hoạt động.")
        return
    status = activity["status"]
    st.badge(
        _ACTIVITY_STATUS_LABELS[status],
        icon=(
            ":material/check_circle:"
            if status == "published"
            else ":material/schedule:"
        ),
        color=_ACTIVITY_STATUS_COLORS[status],
    )
    options = {
        "draft": (("published", "Xuất bản"), ("ended", "Kết thúc")),
        "published": (("paused", "Tạm dừng"), ("ended", "Kết thúc")),
        "paused": (("published", "Tiếp tục"), ("ended", "Kết thúc")),
        "ended": (),
    }[status]
    if options:
        buttons = st.columns(len(options))
        for column, (next_status, label) in zip(buttons, options):
            if column.button(
                label,
                key=f"kindness_status_{activity['id']}_{next_status}",
                type="primary" if next_status == "published" else "secondary",
            ):
                result = _handle(
                    lambda next_status=next_status: kindness_service.set_activity_status(
                        int(actor["id"]), int(activity["id"]), next_status
                    )
                )
                if result is not None:
                    _notify(f"Đã chuyển hoạt động sang trạng thái {_ACTIVITY_STATUS_LABELS[next_status]}.")


def _render_registration(actor: sqlite3.Row, activity: sqlite3.Row, registration: sqlite3.Row) -> None:
    st.markdown(f"**{registration['student_name']}**")
    first, second, third = st.columns(3)
    registration_status = (
        "Đã hủy"
        if registration["cancelled_at"]
        else _REGISTRATION_STATUS_LABELS[registration["status"]]
    )
    first.caption(f"Đăng ký: {registration_status}")
    second.caption(f"Điểm danh: {_ATTENDANCE_LABELS[registration['attendance_status']]}")
    third.caption(
        f"Minh chứng: {_COMPLETION_STATUS_LABELS[registration['completion_status']]}"
    )
    if registration["status"] == "rejected":
        st.caption(f"Lý do: {registration['rejection_reason']}")

    can_manage = actor["role"] != "activity_organizer" or bool(
        activity["event_can_manage_quests"]
    )
    if (
        registration["status"] == "pending"
        and not registration["cancelled_at"]
        and can_manage
    ):
        reason = st.text_input(
            "Lý do từ chối (bắt buộc nếu từ chối)",
            key=f"kindness_registration_reason_{registration['id']}",
            max_chars=1000,
        )
        approve_col, reject_col = st.columns(2)
        if approve_col.button(
            "Duyệt đăng ký",
            key=f"kindness_registration_approve_{registration['id']}",
        ):
            result = _handle(
                lambda: kindness_service.review_activity_registration(
                    int(actor["id"]), int(registration["id"]), True
                )
            )
            if result is not None:
                _notify("Đã duyệt đăng ký.")
        if reject_col.button(
            "Từ chối đăng ký",
            key=f"kindness_registration_reject_{registration['id']}",
        ):
            result = _handle(
                lambda: kindness_service.review_activity_registration(
                    int(actor["id"]),
                    int(registration["id"]),
                    False,
                    reason,
                )
            )
            if result is not None:
                _notify("Đã từ chối đăng ký và lưu lý do.")
    elif (
        registration["status"] == "approved"
        and not registration["cancelled_at"]
        and registration["attendance_status"] == "not_checked"
        and can_manage
    ):
        present_col, absent_col = st.columns(2)
        if present_col.button(
            "Điểm danh có mặt",
            key=f"kindness_present_{registration['id']}",
        ):
            result = _handle(
                lambda: kindness_service.mark_activity_attendance(
                    int(actor["id"]), int(registration["id"]), True
                )
            )
            if result is not None:
                _notify("Đã ghi nhận có mặt.")
        if absent_col.button(
            "Ghi nhận vắng",
            key=f"kindness_absent_{registration['id']}",
        ):
            result = _handle(
                lambda: kindness_service.mark_activity_attendance(
                    int(actor["id"]), int(registration["id"]), False
                )
            )
            if result is not None:
                _notify("Đã ghi nhận vắng mặt.")

    if registration["completion_status"] == "under_review":
        can_review = actor["role"] != "activity_organizer" or bool(
            activity["event_can_review"]
        )
        if not can_review:
            st.info("Sự kiện chưa cấp quyền xem xét minh chứng.")
            return
        evidence = _handle(
            lambda: kindness_service.get_activity_evidence(
                int(actor["id"]), int(registration["id"])
            )
        )
        if not isinstance(evidence, dict):
            return
        st.write(evidence["description"])
        if evidence["mime_type"].startswith("image/"):
            st.image(
                evidence["data"],
                caption=evidence["file_name"],
                alt=f"Minh chứng hình ảnh do {registration['student_name']} gửi",
            )
        st.download_button(
            "Tải minh chứng",
            data=evidence["data"],
            file_name=evidence["file_name"],
            mime=evidence["mime_type"],
            key=f"kindness_evidence_download_{registration['id']}",
        )
        reason = st.text_input(
            "Ghi chú xác nhận / lý do từ chối",
            key=f"kindness_evidence_reason_{registration['id']}",
            max_chars=1000,
        )
        approve_col, reject_col = st.columns(2)
        can_grant_rewards = actor["role"] != "activity_organizer" or bool(
            activity["event_can_grant_rewards"]
        )
        can_approve = can_grant_rewards or not (
            activity["xp_reward"] or activity["gp_reward"]
        )
        if approve_col.button(
            "Xác nhận hoàn thành",
            key=f"kindness_evidence_approve_{registration['id']}",
            type="primary",
            disabled=not can_approve,
        ):
            result = _handle(
                lambda: kindness_service.review_activity_evidence(
                    int(actor["id"]),
                    int(registration["id"]),
                    True,
                    reason,
                )
            )
            if isinstance(result, dict):
                message = (
                    f"Đã xác nhận hoàn thành và cộng "
                    f"{result['xp_awarded']} XP, {result['gp_awarded']} GP."
                )
                if result["certificate_code"]:
                    message += f" Mã chứng nhận: {result['certificate_code']}"
                _notify(message)
        if reject_col.button(
            "Từ chối minh chứng",
            key=f"kindness_evidence_reject_{registration['id']}",
        ):
            result = _handle(
                lambda: kindness_service.review_activity_evidence(
                    int(actor["id"]),
                    int(registration["id"]),
                    False,
                    reason,
                )
            )
            if result is not None:
                _notify("Đã từ chối minh chứng và lưu lý do.")
        if not can_approve:
            st.info(
                "Bạn có thể xem hoặc từ chối minh chứng, nhưng sự kiện chưa cấp "
                "quyền XP/GP để xác nhận hoạt động có thưởng."
            )
    elif (
        not can_manage
        and registration["status"] in {"pending", "approved"}
        and (
            registration["status"] == "pending"
            or registration["attendance_status"] == "not_checked"
        )
    ):
        st.info("Sự kiện chưa cấp quyền duyệt đăng ký hoặc điểm danh.")


def _render_manage_activity(actor: sqlite3.Row) -> None:
    activities = kindness_service.list_managed_activities(int(actor["id"]))
    stats = kindness_service.get_activity_dashboard_stats(int(actor["id"]))
    metric_cols = st.columns(3)
    metric_cols[0].metric("Hoạt động", stats["activity_count"], border=True)
    metric_cols[1].metric("Lượt đăng ký", stats["registration_count"], border=True)
    metric_cols[2].metric(
        "Đã điểm danh", stats["attended_participant_count"], border=True
    )
    review_cols = st.columns(3)
    review_cols[0].metric(
        "Đăng ký chờ duyệt", stats["pending_registration_count"], border=True
    )
    review_cols[1].metric(
        "Minh chứng chờ", stats["pending_evidence_count"], border=True
    )
    review_cols[2].metric(
        "Người hoàn thành", stats["completed_participant_count"], border=True
    )

    can_create = actor["role"] in {"teacher", "activity_organizer"}
    if can_create:
        with st.expander("Tạo hoạt động Kindness Journey"):
            _render_create_activity(actor)
    st.subheader("Hoạt động trong phạm vi quản lý")
    if not activities:
        st.info("Chưa có hoạt động nào trong phạm vi được phân quyền.")
        return

    activity_by_id = {int(row["id"]): row for row in activities}
    activity_id = st.selectbox(
        "Chọn hoạt động",
        list(activity_by_id),
        format_func=lambda value: (
            f"{activity_by_id[value]['title']} · "
            f"{_ACTIVITY_STATUS_LABELS[activity_by_id[value]['status']]}"
        ),
    )
    activity = activity_by_id[activity_id]
    icon_col, title_col = st.columns([0.08, 0.92])
    icon_col.markdown(_CATEGORY_ICONS[activity["category"]])
    title_col.subheader(activity["title"])
    st.write(activity["description"])
    st.caption(
        f"{activity['location']} · {activity['starts_at']} — {activity['ends_at']}"
    )
    if activity["class_id"] is not None:
        st.caption(f"Lớp: {activity['class_name']}")
    elif activity["event_id"] is not None:
        st.caption(f"Sự kiện: {activity['event_title']}")
    st.caption(
        f"Thưởng khi hoàn thành: {activity['xp_reward']} XP · "
        f"{activity['gp_reward']} GP"
    )
    _render_activity_status_controls(actor, activity)

    if actor["role"] in {"teacher", "activity_organizer"} and (
        actor["role"] != "activity_organizer"
        or bool(activity["event_can_manage_quests"])
    ):
        _render_edit_activity(int(actor["id"]), activity)

    if activity["status"] != "draft":
        with st.expander("Danh sách đăng ký, điểm danh và minh chứng", expanded=True):
            registrations = kindness_service.list_activity_registrations(
                int(actor["id"]), int(activity_id)
            )
            if not registrations:
                st.info("Chưa có sinh viên đăng ký hoạt động này.")
            else:
                if any(
                    row["completion_status"] == "completed"
                    for row in registrations
                ):
                    export_data = _handle(
                        lambda: kindness_service.export_completed_participants_csv(
                            int(actor["id"]), int(activity_id)
                        )
                    )
                    if isinstance(export_data, bytes):
                        st.download_button(
                            "Xuất danh sách người hoàn thành (CSV)",
                            data=export_data,
                            file_name=f"kindness_activity_{activity_id}_completed.csv",
                            mime="text/csv",
                            key=f"kindness_completed_export_{activity_id}",
                        )
                for registration in registrations:
                    with st.container(border=True):
                        _render_registration(actor, activity, registration)


def _render_evidence_submission(
    student_id: int, registration_id: int, activity_title: str
) -> None:
    st.markdown(f"**Gửi minh chứng cho: {activity_title}**")
    with st.form(f"kindness_evidence_submit_{registration_id}"):
        description = st.text_area(
            "Mô tả minh chứng", max_chars=3000, key=f"kindness_desc_{registration_id}"
        )
        uploaded_file = st.file_uploader(
            "Ảnh hoặc PDF minh chứng",
            type=["png", "jpg", "jpeg", "webp", "pdf"],
            max_upload_size=5,
            key=f"kindness_upload_{registration_id}",
            help="Tối đa 5 MB. Tệp được kiểm tra nội dung trước khi lưu.",
        )
        submitted = st.form_submit_button("Gửi minh chứng")
    if submitted:
        if uploaded_file is None:
            st.error("Vui lòng chọn tệp minh chứng.")
            return
        result = _handle(
            lambda: kindness_service.submit_activity_evidence(
                student_id,
                registration_id,
                description,
                uploaded_file.name,
                uploaded_file.getvalue(),
            )
        )
        if result is not None:
            _notify("Đã gửi minh chứng để Organizer hoặc Giáo viên xác nhận.")


def _render_student_activities(student_id: int) -> None:
    activities = kindness_service.list_student_activities(student_id)
    search_col, category_col = st.columns([2, 1])
    search = search_col.text_input("Tìm hoạt động", key="kindness_activity_search")
    categories = list(kindness_service.ACTIVITY_CATEGORIES)
    category = category_col.selectbox(
        "Lọc theo nhóm",
        ["all", *categories],
        format_func=lambda value: (
            "Tất cả nhóm"
            if value == "all"
            else kindness_service.ACTIVITY_CATEGORIES[value]
        ),
    )
    search_term = search.casefold().strip()
    activities = [
        row
        for row in activities
        if (category == "all" or row["category"] == category)
        and (
            not search_term
            or search_term in row["title"].casefold()
            or search_term in row["description"].casefold()
            or search_term in row["location"].casefold()
        )
    ]
    if not activities:
        st.info("Chưa có hoạt động phù hợp. Hãy quay lại sau hoặc thử bộ lọc khác.")
        return

    for activity in activities:
        with st.container(border=True):
            icon_col, title_col = st.columns([0.08, 0.92])
            icon_col.markdown(_CATEGORY_ICONS[activity["category"]])
            title_col.subheader(activity["title"])
            st.caption(kindness_service.ACTIVITY_CATEGORIES[activity["category"]])
            st.badge(
                _ACTIVITY_STATUS_LABELS[activity["status"]],
                icon=(
                    ":material/check_circle:"
                    if activity["status"] == "published"
                    else ":material/schedule:"
                ),
                color=_ACTIVITY_STATUS_COLORS[activity["status"]],
            )
            st.write(activity["description"])
            scope_name = activity["event_title"] or activity["class_name"]
            if scope_name:
                st.caption(f"Hoạt động: {scope_name}")
            st.caption(
                f"{activity['location']} · {activity['starts_at']} — {activity['ends_at']}"
            )
            if activity["eligibility"]:
                st.info(f"Điều kiện: {activity['eligibility']}")
            count_text = f"{activity['registered_count']} lượt đăng ký"
            if activity["capacity"] is not None:
                count_text += f" / {activity['capacity']} chỗ"
                st.progress(
                    min(
                        1.0,
                        int(activity["registered_count"]) / int(activity["capacity"]),
                    ),
                    text=count_text,
                )
            else:
                st.caption(count_text)
            st.caption(
                f"Phần thưởng sau khi được xác nhận: {activity['xp_reward']} XP · "
                f"{activity['gp_reward']} GP"
            )

            registration_id = activity["registration_id"]
            if registration_id is None:
                now = datetime.now(timezone.utc)
                has_started = now >= _activity_datetime(activity["starts_at"])
                scope_is_open = (
                    activity["event_status"] == "open"
                    if activity["event_id"] is not None
                    else activity["class_status"] == "open"
                )
                capacity_reached = (
                    activity["capacity"] is not None
                    and int(activity["registered_count"]) >= int(activity["capacity"])
                )
                can_register = (
                    activity["status"] == "published"
                    and scope_is_open
                    and not has_started
                    and not capacity_reached
                )
                if activity["status"] == "published":
                    if st.button(
                        "Đăng ký tham gia",
                        key=f"kindness_register_{activity['id']}",
                        type="primary",
                        disabled=not can_register,
                    ):
                        result = _handle(
                            lambda: kindness_service.register_for_activity(
                                student_id, int(activity["id"])
                            )
                        )
                        if result is not None:
                            _notify("Đã gửi đăng ký tham gia để chờ xét duyệt.")
                    if capacity_reached:
                        st.caption("Hoạt động đã đạt số lượng đăng ký tối đa.")
                    elif has_started:
                        st.caption("Hoạt động đã bắt đầu; không nhận đăng ký mới.")
                    elif not scope_is_open:
                        st.caption("Lớp hoặc sự kiện được gắn với hoạt động đã đóng.")
                else:
                    st.caption("Hoạt động hiện không nhận đăng ký mới.")
                continue

            registration_status = (
                "Đã hủy"
                if activity["cancelled_at"]
                else _REGISTRATION_STATUS_LABELS[activity["registration_status"]]
            )
            registration_color = (
                "gray"
                if activity["cancelled_at"]
                else _REGISTRATION_STATUS_COLORS[activity["registration_status"]]
            )
            st.badge(
                f"Đăng ký: {registration_status}",
                icon=(
                    ":material/person_check:"
                    if registration_status == "Đã duyệt"
                    else ":material/schedule:"
                ),
                color=registration_color,
            )
            if activity["cancelled_at"]:
                now = datetime.now(timezone.utc)
                has_started = now >= _activity_datetime(activity["starts_at"])
                scope_is_open = (
                    activity["event_status"] == "open"
                    if activity["event_id"] is not None
                    else activity["class_status"] == "open"
                )
                capacity_reached = (
                    activity["capacity"] is not None
                    and int(activity["registered_count"]) >= int(activity["capacity"])
                )
                can_register_again = (
                    activity["status"] == "published"
                    and scope_is_open
                    and not has_started
                    and not capacity_reached
                )
                if st.button(
                    "Đăng ký lại",
                    key=f"kindness_reregister_{registration_id}",
                    disabled=not can_register_again,
                ):
                    result = _handle(
                        lambda: kindness_service.register_for_activity(
                            student_id, int(activity["id"])
                        )
                    )
                    if result is not None:
                        _notify("Đã gửi lại đăng ký để chờ xét duyệt.")
                if not can_register_again:
                    if capacity_reached:
                        st.caption("Hoạt động đã đạt số lượng đăng ký tối đa.")
                    elif has_started or activity["status"] == "ended":
                        st.caption("Không thể đăng ký lại sau khi hoạt động bắt đầu.")
                    elif not scope_is_open:
                        st.caption("Lớp hoặc sự kiện được gắn với hoạt động đã đóng.")
                    else:
                        st.caption("Hoạt động hiện không nhận đăng ký lại.")
                continue
            if activity["registration_status"] == "rejected":
                st.warning(f"Lý do: {activity['rejection_reason']}")
            if (
                activity["registration_status"] in {"pending", "approved"}
                and activity["attendance_status"] == "not_checked"
                and activity["completion_status"] == "not_submitted"
                and activity["status"] != "ended"
                and datetime.now(timezone.utc)
                < _activity_datetime(activity["starts_at"])
            ):
                if st.button(
                    "Hủy đăng ký",
                    key=f"kindness_cancel_{registration_id}",
                    type="secondary",
                ):
                    result = _handle(
                        lambda: kindness_service.cancel_activity_registration(
                            student_id, int(registration_id)
                        )
                    )
                    if result is not None:
                        _notify("Đã hủy đăng ký tham gia.")
            if activity["registration_status"] != "approved":
                continue
            attendance_color = (
                "green"
                if activity["attendance_status"] == "present"
                else "gray"
                if activity["attendance_status"] == "not_checked"
                else "red"
            )
            attendance_col, evidence_col = st.columns(2)
            attendance_col.badge(
                f"Điểm danh: {_ATTENDANCE_LABELS[activity['attendance_status']]}",
                icon=":material/event_available:",
                color=attendance_color,
            )
            evidence_col.badge(
                f"Minh chứng: {_COMPLETION_STATUS_LABELS[activity['completion_status']]}",
                icon=":material/verified:",
                color=_COMPLETION_STATUS_COLORS[activity["completion_status"]],
            )
            if activity["review_reason"]:
                (st.success if activity["completion_status"] == "completed" else st.warning)(
                    activity["review_reason"]
                )
            if activity["evidence_file_name"] and activity["completion_status"] in {
                "under_review",
                "rejected",
                "completed",
            }:
                evidence = _handle(
                    lambda: kindness_service.get_activity_evidence(
                        student_id, int(registration_id)
                    )
                )
                if isinstance(evidence, dict):
                    st.download_button(
                        "Tải minh chứng đã gửi",
                        data=evidence["data"],
                        file_name=evidence["file_name"],
                        mime=evidence["mime_type"],
                        key=f"kindness_student_evidence_{registration_id}",
                    )
            if activity["completion_status"] == "rejected":
                _render_evidence_submission(
                    student_id, int(registration_id), activity["title"]
                )
            elif activity["attendance_status"] == "present" and activity[
                "completion_status"
            ] == "not_submitted":
                _render_evidence_submission(
                    student_id, int(registration_id), activity["title"]
                )


def _render_student_history(student_id: int) -> None:
    rows = kindness_service.list_student_activity_history(student_id)
    if not rows:
        st.info("Lịch sử hoạt động của bạn đang trống.")
        return
    status_history: dict[int, list[sqlite3.Row]] = {}
    for event in kindness_service.list_student_registration_status_history(student_id):
        status_history.setdefault(int(event["registration_id"]), []).append(event)
    event_labels = {
        "registered": "Đăng ký",
        "cancelled": "Hủy đăng ký",
        "re_registered": "Đăng ký lại",
    }
    for row in rows:
        with st.container(border=True):
            st.markdown(f"**{row['title']}**")
            registration_status = (
                "Đã hủy"
                if row["cancelled_at"]
                else _REGISTRATION_STATUS_LABELS[row["status"]]
            )
            st.badge(
                f"{registration_status} · "
                f"{_COMPLETION_STATUS_LABELS[row['completion_status']]}",
                icon=(
                    ":material/check_circle:"
                    if row["completion_status"] == "completed"
                    else ":material/history:"
                ),
                color=(
                    "gray"
                    if row["cancelled_at"]
                    else _COMPLETION_STATUS_COLORS[row["completion_status"]]
                ),
            )
            st.caption(
                f"{kindness_service.ACTIVITY_CATEGORIES[row['category']]} · "
                f"{_ATTENDANCE_LABELS[row['attendance_status']]}"
            )
            st.caption(f"Địa điểm: {row['location']}")
            events = status_history.get(int(row["id"]), [])
            if events:
                st.caption(
                    "Lịch sử trạng thái: "
                    + " → ".join(
                        f"{event_labels[event['event_type']]} ({event['occurred_at']})"
                        for event in events
                    )
                )
            if row["review_reason"]:
                st.write(row["review_reason"])
            if row["certificate_id"]:
                pdf_data = _handle(
                    lambda row=row: kindness_service.get_certificate_pdf(
                        student_id, int(row["certificate_id"])
                    )
                )
                if isinstance(pdf_data, bytes):
                    st.download_button(
                        "Tải chứng nhận PDF",
                        data=pdf_data,
                        file_name=f"eduquest_certificate_{row['certificate_id']}.pdf",
                        mime="application/pdf",
                        key=f"kindness_certificate_download_{row['certificate_id']}",
                    )
                st.caption(f"Mã xác thực: {row['verification_code']}")


def _render_certificate_verification() -> None:
    st.subheader("Kiểm tra chứng nhận EDUQUEST")
    with st.form("kindness_certificate_verify_form"):
        code = st.text_input("Mã xác thực chứng nhận", max_chars=100)
        submitted = st.form_submit_button("Kiểm tra")
    if submitted:
        result = kindness_service.verify_certificate(code)
        if result is None:
            st.error("Không tìm thấy chứng nhận hợp lệ với mã này.")
        else:
            st.success("Mã hợp lệ — chứng nhận ghi nhận hoạt động đã hoàn thành.")
            st.write(f"**Người nhận:** {result['recipient_name']}")
            st.write(f"**Hoạt động:** {result['activity_title']}")
            st.write(f"**Nhóm:** {result['category']}")
            st.write(f"**Hoàn thành lúc:** {result['completed_at']}")
            st.caption(
                "Đây là chứng nhận điện tử của EDUQUEST, không phải giấy xác nhận "
                "chính thức của nhà trường."
            )


def render_certificate_verification() -> None:
    render_page_banner(
        key="certificate_verification",
        eyebrow="Chứng nhận EDUQUEST",
        title="Xác thực chứng nhận",
        description="Kiểm tra mã xác thực của chứng nhận hoạt động đã hoàn thành.",
        image="registration_crest_pixel.png",
        image_alt="Huy hiệu pixel-art của chứng nhận EDUQUEST",
        pixel_art=True,
    )
    _render_certificate_verification()


def render() -> None:
    actor = _require_user()
    _render_notice()
    render_page_banner(
        key="kindness_journey",
        eyebrow="Hành trình tử tế",
        title="Kindness Journey",
        description=(
            "Ghi nhận những đóng góp cho cộng đồng; XP, GP và chứng nhận chỉ được "
            "cấp sau khi minh chứng được xác nhận."
        ),
        image="kindness_garden_pixel.png",
        image_alt="Khu vườn pixel-art tượng trưng cho hành trình đóng góp cộng đồng",
        pixel_art=True,
    )
    if actor["role"] == "student":
        render_mobile_tab_hint()
        activity_tab, history_tab, verify_tab = st.tabs(
            ["Khám phá hoạt động", "Lịch sử & chứng nhận", "Xác thực chứng nhận"]
        )
        with activity_tab:
            _render_student_activities(int(actor["id"]))
        with history_tab:
            _render_student_history(int(actor["id"]))
        with verify_tab:
            _render_certificate_verification()
        return

    _render_manage_activity(actor)
    with st.expander("Xác thực chứng nhận"):
        _render_certificate_verification()
