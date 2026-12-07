from __future__ import annotations

from datetime import date, datetime, time, timezone
import sqlite3
from typing import Any

import streamlit as st

import auth_service
import character_ui
import quest_service
from pages.modules.visual_components import art_path, render_section_header


_TYPE_LABELS = {
    "individual": "Cá nhân",
    "group": "Nhóm",
    "assignment": "Bài tập",
    "quiz": "Câu đố",
    "challenge": "Thử thách",
}
_KIND_LABELS = {
    "daily": "Daily Quest",
    "weekly": "Weekly Quest",
    "team": "Team Quest",
    "challenge": "Challenge Quest",
    "treasure": "Treasure Quest",
}
_DIFFICULTY_LABELS = {
    "easy": "Dễ",
    "medium": "Trung bình",
    "hard": "Khó",
    "legendary": "Huyền thoại",
}
_STATUS_LABELS = {
    "unaccepted": "Chưa nhận",
    "in_progress": "Đang thực hiện",
    "submitted": "Đã nộp",
    "completed": "Đã hoàn thành",
    "overdue": "Quá hạn",
}
_QUEST_STATUS_COLORS = {
    "unaccepted": "gray",
    "in_progress": "blue",
    "submitted": "orange",
    "completed": "green",
    "overdue": "red",
}
_QUEST_KIND_ICONS = {
    "daily": ":material/today:",
    "weekly": ":material/date_range:",
    "team": ":material/groups:",
    "challenge": ":material/flag:",
    "treasure": ":material/diamond:",
}


def _require_user(roles: tuple[str, ...]) -> sqlite3.Row:
    user_id = st.session_state.get(auth_service.SESSION_USER_ID_KEY)
    user = auth_service.get_current_user(user_id)
    if user is None or user["role"] not in roles:
        st.error("Bạn không có quyền truy cập hệ thống nhiệm vụ.")
        st.stop()
    return user


def _notify(message: str) -> None:
    st.session_state["quest_notice"] = message
    st.rerun()


def _render_notice() -> None:
    message = st.session_state.pop("quest_notice", None)
    if message:
        st.success(message)


def _handle(action) -> Any:
    try:
        return action()
    except sqlite3.IntegrityError:
        st.error("Không thể lưu do dữ liệu đã tồn tại hoặc đang được sử dụng.")
    except (LookupError, PermissionError, ValueError) as error:
        st.error(str(error))
    return None


def _due_at(deadline: date) -> str:
    value = datetime.combine(deadline, time.max).replace(tzinfo=timezone.utc)
    return value.isoformat(timespec="seconds").replace("+00:00", "Z")


def _quest_meta(quest: sqlite3.Row | dict[str, Any]) -> str:
    return (
        f"{_TYPE_LABELS.get(quest['quest_type'], quest['quest_type'])} · "
        f"{_KIND_LABELS.get(quest['quest_kind'], quest['quest_kind'])} · "
        f"{_DIFFICULTY_LABELS.get(quest['difficulty'], quest['difficulty'])}"
    )


def _render_create_quest_form(
    actor: sqlite3.Row,
    classes: list[sqlite3.Row] | None = None,
    events: list[sqlite3.Row] | None = None,
) -> None:
    st.subheader("Tạo nhiệm vụ")
    role = actor["role"]
    class_options = {
        int(row["id"]): row for row in (classes or []) if row["status"] == "open"
    }
    event_options = {int(row["id"]): row for row in (events or [])}

    if role == "teacher" and not class_options:
        st.info("Bạn cần có ít nhất một lớp đang mở để giao nhiệm vụ.")
        return
    if role == "activity_organizer" and not event_options:
        st.info("Chưa có sự kiện được Administrator phân quyền cho tài khoản này.")
        return

    with st.form("quest_create_form"):
        title = st.text_input("Tên nhiệm vụ", max_chars=120)
        description = st.text_area("Mô tả", max_chars=3000)
        instructions = st.text_area("Hướng dẫn chi tiết", max_chars=5000)
        objectives = st.text_area("Mục tiêu cần đạt", max_chars=2000)
        type_values = list(_TYPE_LABELS)
        kind_values = list(_KIND_LABELS)
        difficulty_values = list(_DIFFICULTY_LABELS)
        first, second, third = st.columns(3)
        quest_type = first.selectbox(
            "Loại nhiệm vụ",
            type_values,
            format_func=lambda value: _TYPE_LABELS[value],
        )
        quest_kind = second.selectbox(
            "Phân loại Game Center",
            kind_values,
            format_func=lambda value: _KIND_LABELS[value],
        )
        difficulty = third.selectbox(
            "Độ khó",
            difficulty_values,
            format_func=lambda value: _DIFFICULTY_LABELS[value],
        )

        target_ids: list[int] = []
        event_id = None
        if role == "teacher":
            target_ids = st.multiselect(
                "Lớp nhận nhiệm vụ",
                options=list(class_options),
                format_func=lambda value: (
                    f"{class_options[value]['name']} · "
                    f"{class_options[value]['class_code'] or 'Chưa có mã'}"
                ),
            )
        else:
            event_id = st.selectbox(
                "Sự kiện được phân quyền",
                options=list(event_options),
                format_func=lambda value: (
                    f"{event_options[value]['title']} · "
                    f"{'được cấp thưởng' if event_options[value]['can_grant_rewards'] else 'không cấp thưởng'}"
                ),
            )

        deadline = st.date_input("Thời hạn hoàn thành", value=date.today())
        rewards_allowed = role == "teacher" or bool(
            event_options[event_id]["can_grant_rewards"]
        )
        reward_xp, reward_gp = st.columns(2)
        xp_reward = reward_xp.number_input(
            "Phần thưởng XP",
            min_value=0,
            max_value=100000,
            value=50 if rewards_allowed else 0,
            step=10,
            disabled=not rewards_allowed,
        )
        gp_reward = reward_gp.number_input(
            "Phần thưởng GP",
            min_value=0,
            max_value=100000,
            value=10 if rewards_allowed else 0,
            step=5,
            disabled=not rewards_allowed,
        )
        attachment_url = st.text_input(
            "Liên kết tài liệu / nội dung đính kèm (tùy chọn)",
            help="Chỉ chấp nhận liên kết http hoặc https; có thể để trống.",
        )
        submitted = st.form_submit_button("Tạo nhiệm vụ", type="primary")

    if submitted:
        result = _handle(
            lambda: quest_service.create_quest(
                actor_id=int(actor["id"]),
                title=title,
                description=description,
                instructions=instructions,
                objectives=objectives,
                quest_type=quest_type,
                quest_kind=quest_kind,
                difficulty=difficulty,
                due_at=_due_at(deadline),
                xp_reward=int(xp_reward),
                gp_reward=int(gp_reward),
                attachment_url=attachment_url,
                class_ids=target_ids,
                event_id=event_id,
            )
        )
        if result is not None:
            _notify("Đã tạo nhiệm vụ và lưu phạm vi phân công.")


def _render_creator_progress(actor: sqlite3.Row) -> None:
    quests = quest_service.list_creator_quests(int(actor["id"]))
    if actor["role"] == "activity_organizer":
        quests = [
            quest
            for quest in quests
            if quest["event_can_review"]
            and (
                not (quest["xp_reward"] or quest["gp_reward"])
                or quest["event_can_grant_rewards"]
            )
        ]
    st.subheader("Nhiệm vụ đã tạo và tiến độ")
    if not quests:
        if actor["role"] == "activity_organizer":
            st.info("Chưa có nhiệm vụ nào cần chấm trong phạm vi quyền sự kiện hiện tại.")
        else:
            st.info("Chưa có nhiệm vụ nào được tạo.")
        return
    quest_by_id = {int(row["id"]): row for row in quests}
    selected_id = st.selectbox(
        "Chọn nhiệm vụ để xem kết quả",
        options=list(quest_by_id),
        format_func=lambda value: (
            f"{quest_by_id[value]['title']} · "
            f"{quest_by_id[value]['completed_count']}/"
            f"{quest_by_id[value]['submission_count']} bài/nhóm hoàn thành"
        ),
    )
    selected = quest_by_id[selected_id]
    students = quest_service.list_quest_submissions(int(actor["id"]), selected_id)
    st.caption(_quest_meta(selected))
    if not students:
        st.info("Chưa có người học nhận nhiệm vụ.")
        return

    for submission in students:
        with st.container(border=True):
            st.markdown(
                f"**{submission['participant_names'] or submission['team_name'] or 'Người học'}**"
            )
            st.caption(_STATUS_LABELS.get(submission["status"], submission["status"]))
            if submission["submitted_at"]:
                st.caption(f"Đã nộp: {submission['submitted_at']}")
            if submission["submission_text"]:
                st.write(submission["submission_text"])
            if submission["submission_url"]:
                st.link_button("Mở bài nộp", submission["submission_url"])
            if submission["feedback"]:
                st.info(
                    f"Phản hồi: {submission['feedback']} "
                    f"· Điểm: {submission['score'] if submission['score'] is not None else '—'}"
                )
            if submission["status"] != "submitted":
                continue
            with st.form(f"quest_review_{submission['id']}"):
                score = st.number_input(
                    "Điểm (0–100)", min_value=0.0, max_value=100.0,
                    value=100.0, step=1.0, key=f"quest_score_{submission['id']}",
                )
                feedback = st.text_area(
                    "Nhận xét / hướng dẫn sửa",
                    key=f"quest_feedback_{submission['id']}",
                )
                approve_col, revise_col = st.columns(2)
                approve = approve_col.form_submit_button(
                    "Xác nhận hoàn thành & cấp thưởng", type="primary"
                )
                revise = revise_col.form_submit_button("Yêu cầu chỉnh sửa")
            if approve or revise:
                awarded = _handle(
                    lambda: quest_service.review_submission(
                        int(actor["id"]),
                        int(submission["id"]),
                        approve=approve,
                        score=score,
                        feedback=feedback,
                    )
                )
                if awarded is not None:
                    if approve:
                        names = ", ".join(row["full_name"] for row in awarded)
                        _notify(
                            f"Đã xác nhận hoàn thành. Thưởng một lần cho: {names or 'người học'}."
                        )
                    else:
                        _notify("Đã gửi lại bài cho người học chỉnh sửa.")


def _render_teacher(actor: sqlite3.Row) -> None:
    classes = quest_service.list_teacher_classes_for_quests(int(actor["id"]))
    _render_create_quest_form(actor, classes=classes)
    st.divider()
    _render_creator_progress(actor)


def _render_organizer(actor: sqlite3.Row) -> None:
    assigned_events = quest_service.list_events(int(actor["id"]))
    events = [
        event
        for event in assigned_events
        if event["can_manage_quests"] and event["status"] == "open"
    ]
    st.subheader("Sự kiện được phân quyền")
    if not assigned_events:
        st.warning(
            "Chưa có sự kiện được gán cho tài khoản. Administrator cần tạo sự kiện "
            "và cấp quyền trước khi bạn có thể tạo nhiệm vụ."
        )
    else:
        st.dataframe(
            [
                {
                    "Sự kiện": event["title"],
                    "Mã tham gia": event["join_code"],
                    "Người tham gia": event["participant_count"],
                    "Quản lý nhiệm vụ": "Có" if event["can_manage_quests"] else "Không",
                    "Chấm bài": "Có" if event["can_review"] else "Không",
                    "Cấp XP/GP": "Có" if event["can_grant_rewards"] else "Không",
                    "Xem nhân vật": "Có" if event["can_view_characters"] else "Không",
                    "Trạng thái": "Đang mở" if event["status"] == "open" else "Đã đóng",
                }
                for event in assigned_events
            ],
            hide_index=True,
        )
    _render_create_quest_form(actor, events=events)
    st.divider()
    _render_creator_progress(actor)


def _render_admin(actor: sqlite3.Row) -> None:
    st.subheader("Phân quyền sự kiện cho Đơn vị tổ chức")
    organizers = quest_service.list_approved_organizers(int(actor["id"]))
    if not organizers:
        st.info("Chưa có tài khoản Đơn vị tổ chức đã được phê duyệt.")
    else:
        organizer_options = {int(row["id"]): row for row in organizers}
        with st.form("quest_admin_event_form"):
            title = st.text_input("Tên sự kiện", max_chars=120)
            description = st.text_area("Mô tả sự kiện", max_chars=2000)
            organizer_id = st.selectbox(
                "Đơn vị tổ chức phụ trách",
                options=list(organizer_options),
                format_func=lambda value: (
                    f"{organizer_options[value]['full_name']} "
                    f"({organizer_options[value]['email']})"
                ),
            )
            can_manage = st.checkbox("Được tạo nhiệm vụ cho sự kiện", value=True)
            can_review = st.checkbox("Được theo dõi và chấm kết quả", value=True)
            can_reward = st.checkbox("Được cấp XP/GP sau khi chấm", value=False)
            can_view_characters = st.checkbox(
                "Được xem nhân vật của người tham gia", value=False
            )
            create_event = st.form_submit_button("Tạo và phân quyền sự kiện")
        if create_event:
            result = _handle(
                lambda: quest_service.create_event(
                    int(actor["id"]),
                    title,
                    description,
                    organizer_id,
                    can_manage,
                    can_review,
                    can_reward,
                    can_view_characters,
                )
            )
            if result is not None:
                _notify("Đã tạo sự kiện và phân quyền cho Đơn vị tổ chức.")

    events = quest_service.list_events(int(actor["id"]))
    if events:
        st.subheader("Sự kiện và quyền đang cấp")
        st.dataframe(
            [
                {
                    "Sự kiện": row["title"],
                    "Đơn vị tổ chức": row["organizer_name"],
                    "Mã tham gia": row["join_code"],
                    "Người tham gia": row["participant_count"],
                    "Tạo nhiệm vụ": "Có" if row["can_manage_quests"] else "Không",
                    "Chấm bài": "Có" if row["can_review"] else "Không",
                    "Cấp thưởng": "Có" if row["can_grant_rewards"] else "Không",
                    "Xem nhân vật": "Có" if row["can_view_characters"] else "Không",
                    "Trạng thái": "Đang mở" if row["status"] == "open" else "Đã đóng",
                }
                for row in events
            ],
            hide_index=True,
        )
        event_options = {int(row["id"]): row for row in events}
        with st.form("quest_admin_event_permissions_form"):
            selected_event_id = st.selectbox(
                "Sửa quyền / trạng thái sự kiện",
                options=list(event_options),
                format_func=lambda value: event_options[value]["title"],
            )
            selected_event = event_options[selected_event_id]
            can_manage = st.checkbox(
                "Được tạo nhiệm vụ",
                value=bool(selected_event["can_manage_quests"]),
            )
            can_review = st.checkbox(
                "Được chấm kết quả",
                value=bool(selected_event["can_review"]),
            )
            can_reward = st.checkbox(
                "Được cấp XP/GP",
                value=bool(selected_event["can_grant_rewards"]),
            )
            can_view_characters = st.checkbox(
                "Được xem nhân vật của người tham gia",
                value=bool(selected_event["can_view_characters"]),
            )
            event_status = st.selectbox(
                "Trạng thái sự kiện",
                ["open", "closed"],
                index=0 if selected_event["status"] == "open" else 1,
                format_func=lambda value: "Đang mở" if value == "open" else "Đã đóng",
            )
            update_event = st.form_submit_button("Cập nhật quyền sự kiện")
        if update_event:
            result = _handle(
                lambda: quest_service.update_event_permissions(
                    int(actor["id"]),
                    selected_event_id,
                    can_manage,
                    can_review,
                    can_reward,
                    event_status,
                    can_view_characters,
                )
            )
            if result is not None:
                _notify("Đã cập nhật quyền và trạng thái sự kiện.")

    st.divider()
    st.subheader("Giám sát nhiệm vụ và sổ thưởng")
    quests = quest_service.list_admin_quest_overview(int(actor["id"]))
    if not quests:
        st.info("Chưa có nhiệm vụ nào trong hệ thống.")
        return
    search = st.text_input("Tìm nhiệm vụ theo tên, lớp, sự kiện hoặc người tạo")
    normalized_search = search.casefold().strip()
    visible = [
        row
        for row in quests
        if not normalized_search
        or normalized_search
        in " ".join(
            str(row[key] or "")
            for key in ("title", "class_names", "event_title", "creator_name")
        ).casefold()
    ]
    st.dataframe(
        [
            {
                "Nhiệm vụ": row["title"],
                "Người tạo": row["creator_name"] or "Dữ liệu cũ",
                "Vai trò": row["creator_role"] or "—",
                "Phạm vi": row["class_names"] or row["event_title"] or "—",
                "Loại": _TYPE_LABELS.get(row["quest_type"], row["quest_type"]),
                "Phân loại": _KIND_LABELS.get(row["quest_kind"], row["quest_kind"]),
                "Hạn": row["due_at"] or "—",
                "Đã nộp": row["submission_count"],
                "Hoàn thành": row["completed_count"],
                "XP đã cấp": row["xp_awarded"],
                "GP đã cấp": row["gp_awarded"],
                "Hoạt động": "Có" if row["is_active"] else "Không",
            }
            for row in visible
        ],
        hide_index=True,
    )
    rewards = quest_service.list_admin_reward_transactions(int(actor["id"]))
    st.subheader("Giao dịch XP/GP gần đây")
    if rewards:
        st.dataframe(
            [
                {
                    "Nguồn": row["reward_type"],
                    "Hoạt động": row["reward_title"],
                    "Người nhận": row["recipient_name"],
                    "XP": row["xp_amount"],
                    "GP": row["gp_amount"],
                    "Người xác nhận": row["granted_by_name"],
                    "Thời gian": row["created_at"],
                }
                for row in rewards
            ],
            alt="Các giao dịch XP và GP gần đây từ Quest và Quiz Battle",
            hide_index=True,
        )
    else:
        st.info("Chưa có giao dịch thưởng nào.")
    quest_options = {int(row["id"]): row for row in quests}
    selected_quest_id = st.selectbox(
        "Quản lý trạng thái nhiệm vụ",
        options=list(quest_options),
        format_func=lambda value: (
            f"{quest_options[value]['title']} · "
            f"{'Đang hoạt động' if quest_options[value]['is_active'] else 'Đã lưu trữ'}"
        ),
    )
    selected_quest = quest_options[selected_quest_id]
    if st.button(
        "Lưu trữ nhiệm vụ" if selected_quest["is_active"] else "Mở lại nhiệm vụ",
        key="quest_admin_toggle_active",
    ):
        result = _handle(
            lambda: quest_service.set_quest_active(
                int(actor["id"]),
                selected_quest_id,
                not bool(selected_quest["is_active"]),
            )
        )
        if result is not None:
            _notify("Đã cập nhật trạng thái nhiệm vụ.")


def _render_student(actor: sqlite3.Row) -> None:
    st.subheader("Tham gia sự kiện")
    with st.form("event_join_form"):
        event_code = st.text_input("Mã sự kiện do Đơn vị tổ chức cung cấp")
        join_event = st.form_submit_button("Tham gia sự kiện")
    if join_event:
        result = _handle(lambda: quest_service.join_event(int(actor["id"]), event_code))
        if result is not None:
            _notify("Đã tham gia sự kiện.")

    st.subheader("Adventure Journal", icon=":material/menu_book:")
    character_ui.render_student_summary(int(actor["id"]), compact=True)
    quests = quest_service.list_student_quests(int(actor["id"]))
    completed_count = sum(
        quest["display_status"] == "completed" for quest in quests
    )
    active_count = sum(
        quest["display_status"] in {"in_progress", "submitted", "overdue"}
        for quest in quests
    )
    available_count = sum(
        quest["display_status"] == "unaccepted" for quest in quests
    )
    with st.container(key="adventure_journal_overview"):
        journal_art, journey_stats = st.columns(
            [1.1, 1.5],
            gap="large",
            vertical_alignment="center",
        )
        with journal_art:
            st.image(
                art_path("adventure_journal_pixel.png"),
                width="stretch",
                alt="Nhật ký phiêu lưu mở trên bàn gỗ cùng bản đồ pixel-art",
            )
        with journey_stats:
            st.html('<div class="visual-kicker">TIẾN TRÌNH CỦA BẠN</div>')
            progress = completed_count / len(quests) if quests else 0
            st.progress(
                progress,
                text=f"{completed_count} / {len(quests)} nhiệm vụ hoàn thành",
            )
            status_columns = st.columns(3)
            status_columns[0].metric("Đang thực hiện", active_count)
            status_columns[1].metric("Khả dụng", available_count)
            status_columns[2].metric("Hoàn thành", completed_count)

    if not quests:
        st.info("Chưa có nhiệm vụ khả dụng. Hãy tham gia lớp học hoặc sự kiện bằng mã hợp lệ.")
        return

    filter_col, status_col = st.columns(2)
    selected_kind = filter_col.selectbox(
        "Lọc theo Game Center",
        ["Tất cả", *_KIND_LABELS.keys()],
        format_func=lambda value: (
            value if value == "Tất cả" else _KIND_LABELS[value]
        ),
    )
    status_filter = status_col.selectbox(
        "Lọc theo trạng thái",
        ["Tất cả", *_STATUS_LABELS.keys()],
        format_func=lambda value: (
            value if value == "Tất cả" else _STATUS_LABELS[value]
        ),
    )

    for quest in quests:
        if selected_kind != "Tất cả" and quest["quest_kind"] != selected_kind:
            continue

        if status_filter != "Tất cả" and quest["display_status"] != status_filter:
            continue
        with st.container(
            key=f"quest_journal_entry_{quest['id']}_{quest['display_status']}"
        ):
            headline, reward = st.columns([3, 2])
            headline.subheader(
                quest["title"],
                icon=_QUEST_KIND_ICONS.get(
                    quest["quest_kind"], ":material/flag:"
                ),
            )
            with reward:
                xp_reward, gp_reward = st.columns(2)
                xp_reward.metric("XP", quest["xp_reward"])
                gp_reward.metric("GP", quest["gp_reward"])
            st.badge(
                _STATUS_LABELS[quest["display_status"]],
                icon=(
                    ":material/check_circle:"
                    if quest["display_status"] == "completed"
                    else ":material/schedule:"
                    if quest["display_status"] in {"submitted", "in_progress"}
                    else ":material/flag:"
                ),
                color=_QUEST_STATUS_COLORS[quest["display_status"]],
            )
            st.caption(_quest_meta(quest))
            st.write(quest["description"])
            if quest["objectives"]:
                st.markdown("**Mục tiêu:**")
                st.write(quest["objectives"])
            if quest["instructions"]:
                with st.expander("Hướng dẫn"):
                    st.write(quest["instructions"])
            if quest["attachment_url"]:
                st.link_button(
                    "Mở tài liệu / nội dung đính kèm",
                    quest["attachment_url"],
                    key=f"quest_resource_{quest['id']}",
                )
            target = quest["class_names"] or quest["event_title"] or "—"
            st.caption(
                f"Phạm vi: {target} · Hạn (UTC): {quest['due_at'] or 'Không giới hạn'}"
            )
            quest_id = int(quest["id"])
            status = quest["display_status"]
            submission = None
            if quest["submission_id"] is not None:
                submission = quest_service.get_student_submission_detail(
                    int(actor["id"]), quest_id
                )
                if status in {"in_progress", "overdue"} and submission["feedback"]:
                    st.warning(f"Yêu cầu chỉnh sửa: {submission['feedback']}")

            if quest["quest_type"] == "group":
                if status in {"unaccepted", "overdue"} and quest["submission_id"] is None:
                    targets = quest_service.list_student_quest_targets(
                        int(actor["id"]), quest_id
                    )
                    if targets:
                        target_options = {
                            (row["target_type"], int(row["id"])): row for row in targets
                        }
                        st.markdown("**Tham gia theo nhóm**")
                        with st.form(f"quest_team_create_{quest_id}"):
                            target_key = st.selectbox(
                                "Lớp / sự kiện của nhóm",
                                options=list(target_options),
                                format_func=lambda value: target_options[value]["name"],
                                key=f"quest_team_target_{quest_id}",
                            )
                            team_name = st.text_input(
                                "Tên nhóm", max_chars=80, key=f"quest_team_name_{quest_id}"
                            )
                            create_team = st.form_submit_button("Tạo nhóm")
                        if create_team:
                            result = _handle(
                                lambda: quest_service.create_quest_team(
                                    int(actor["id"]),
                                    quest_id,
                                    target_key[0],
                                    target_key[1],
                                    team_name,
                                )
                            )
                            if result is not None:
                                _notify(
                                    f"Đã tạo nhóm. Mã mời thành viên: {result[1]}"
                                )
                    with st.form(f"quest_team_join_{quest_id}"):
                        team_code = st.text_input(
                            "Hoặc nhập mã mời nhóm", key=f"quest_team_code_{quest_id}"
                        )
                        join_team = st.form_submit_button("Tham gia nhóm")
                    if join_team:
                        result = _handle(
                            lambda: quest_service.join_quest_team(
                                int(actor["id"]), quest_id, team_code
                            )
                        )
                        if result is not None:
                            _notify("Đã tham gia nhóm nhiệm vụ.")
                    continue
                if quest.get("team_name"):
                    st.caption(f"Nhóm: {quest['team_name']}")
                    if quest.get("team_join_code"):
                        st.caption(f"Mã mời nhóm: `{quest['team_join_code']}`")
            elif status in {"unaccepted", "overdue"} and quest["submission_id"] is None:
                if st.button(
                    "Nhận nhiệm vụ quá hạn" if status == "overdue" else "Nhận nhiệm vụ",
                    key=f"quest_accept_{quest_id}",
                    type="primary",
                ):
                    result = _handle(
                        lambda: quest_service.accept_individual_quest(
                            int(actor["id"]), quest_id
                        )
                    )
                    if result is not None:
                        _notify("Đã nhận nhiệm vụ. Hãy gửi bài khi hoàn thành.")
                continue

            if status in {"in_progress", "overdue"}:
                with st.form(f"quest_submission_form_{quest_id}"):
                    submission_text = st.text_area(
                        "Câu trả lời / nội dung hoàn thành",
                        key=f"quest_submission_text_{quest_id}",
                    )
                    submission_url = st.text_input(
                        "Liên kết bài làm (tùy chọn)",
                        key=f"quest_submission_url_{quest_id}",
                    )
                    submit_work = st.form_submit_button("Nộp nhiệm vụ")
                if submit_work:
                    result = _handle(
                        lambda: quest_service.submit_quest(
                            int(actor["id"]),
                            quest_id,
                            submission_text,
                            submission_url,
                        )
                    )
                    if result is not None:
                        _notify("Đã nộp nhiệm vụ để giáo viên / đơn vị tổ chức xem xét.")
            if status in {"submitted", "completed"}:
                if submission is None:
                    st.error("Không tìm thấy bài nộp của nhiệm vụ này.")
                    continue
                if submission["submission_text"]:
                    st.markdown("**Bài đã nộp:**")
                    st.write(submission["submission_text"])
                if submission["submission_url"]:
                    st.link_button(
                        "Mở bài đã nộp",
                        submission["submission_url"],
                        key=f"quest_submission_link_{quest_id}",
                    )
                if submission["status"] == "submitted":
                    st.info("Bài đang chờ người phụ trách chấm.")
                elif submission["status"] == "completed":
                    st.success(
                        f"Đã hoàn thành · Điểm: "
                        f"{submission['score'] if submission['score'] is not None else '—'}"
                    )
                if submission["feedback"]:
                    st.caption(f"Nhận xét: {submission['feedback']}")


def render() -> None:
    actor = _require_user(
        ("administrator", "teacher", "activity_organizer", "student")
    )
    _render_notice()
    render_section_header(
        key="quest_board",
        eyebrow="ADVENTURE JOURNAL · NHẬT KÝ PHIÊU LƯU",
        title="Nhiệm vụ",
        description=(
            "Chinh phục thử thách, theo dõi tiến độ và nhận XP/GP sau khi kết quả "
            "được xác nhận."
        ),
        icon=":material/menu_book:",
    )
    if actor["role"] == "administrator":
        _render_admin(actor)
    elif actor["role"] == "teacher":
        _render_teacher(actor)
    elif actor["role"] == "activity_organizer":
        _render_organizer(actor)
    else:
        _render_student(actor)
