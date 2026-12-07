from __future__ import annotations

from typing import Any

import streamlit as st

import auth_service
import character_service
import character_ui
import dashboard_service
import quiz_service
import quest_service
from database import count_records, count_users
from pages.modules.visual_components import art_path


_WORLD_LOCATIONS = (
    ("classes", "Học viện", ":material/account_balance:", "Lớp học và cộng đồng"),
    ("rpg", "Xưởng nhân vật", ":material/shield:", "Nhân vật và trang bị"),
    ("quests", "Nhật ký phiêu lưu", ":material/menu_book:", "Nhiệm vụ và phần thưởng"),
    ("games", "Đấu trường", ":material/sports_esports:", "Memory Match và Dungeon"),
    ("quiz_battle", "Quiz Battle", ":material/swords:", "Thử thách kiến thức"),
    ("knowledge_store", "Thư viện cổ", ":material/auto_stories:", "Học liệu và vật phẩm"),
    ("kindness", "Hành trình sẻ chia", ":material/volunteer_activism:", "Hoạt động cộng đồng"),
    ("leaderboards", "Đại sảnh vinh danh", ":material/trophy:", "Thành tích trong lớp"),
)
_GAME_DESTINATIONS = (
    ("games", "Memory Match", ":material/grid_view:", "Ghép cặp và ghi nhớ"),
    ("games", "Dungeon Challenge", ":material/castle:", "Chinh phục thử thách"),
    ("quiz_battle", "Quiz Battle", ":material/swords:", "Đấu trường kiến thức"),
)
_NAVIGATION_KEY = "eduquest_home_navigation"


def configure_navigation_pages(pages: dict[str, Any]) -> None:
    st.session_state[_NAVIGATION_KEY] = dict(pages)


def _render_hero(user: Any | None, pages: dict[str, Any]) -> None:
    with st.container(key="world_hub_hero"):
        copy_column, art_column = st.columns(
            [1.05, 1.15],
            gap="large",
            vertical_alignment="center",
        )
        with copy_column:
            st.html('<div class="visual-kicker">EDUQUEST · THẾ GIỚI TRI THỨC</div>')
            if user is None:
                st.title("Cánh cổng phiêu lưu")
                st.write(
                    "Bước vào học viện, khám phá nhiệm vụ và xây dựng hành trình "
                    "của riêng bạn."
                )
                if "login" in pages:
                    st.page_link(
                        pages["login"],
                        label="Đăng nhập để bắt đầu",
                        icon=":material/login:",
                        width="stretch",
                    )
            else:
                st.title(f"Chào mừng trở lại, {user['full_name']}")
                st.write(
                    "Thế giới EDUQUEST đang chờ bạn. Tiếp tục hành trình học tập "
                    "và khám phá các khu vực."
                )
                st.caption(auth_service.ROLE_LABELS[user["role"]])
        with art_column:
            st.image(
                art_path("world_hub_pixel.png"),
                width="stretch",
                alt="Học viện fantasy phát sáng giữa núi rừng pixel-art ban đêm",
            )


def _render_student_progress(
    user_id: int, pages: dict[str, Any]
) -> list[dict[str, Any]]:
    character = character_service.get_player_character(user_id)
    quests = quest_service.list_student_quests(user_id)
    completed = sum(quest["display_status"] == "completed" for quest in quests)
    in_journey = sum(
        quest["display_status"] in {"in_progress", "submitted", "overdue"}
        for quest in quests
    )
    available = sum(quest["display_status"] == "unaccepted" for quest in quests)

    with st.container(key="home_character_panel"):
        avatar_column, details_column = st.columns(
            [0.7, 2.3],
            gap="medium",
            vertical_alignment="center",
        )
        with avatar_column:
            character_ui.render_avatar(character, width=128, stage=True)
        with details_column:
            st.html('<div class="visual-kicker">NHÂN VẬT CỦA BẠN</div>')
            st.subheader(
                f"{character_ui.player_title(character['level'])} · "
                f"Cấp {character['level']}"
            )
            st.progress(
                (character["total_xp"] % 100) / 100,
                text=f"{character['total_xp'] % 100} / 100 XP đến cấp tiếp theo",
            )
            metric_columns = st.columns(4)
            metric_columns[0].metric("Tổng XP", character["total_xp"])
            metric_columns[1].metric("GP", character["total_gp"])
            metric_columns[2].metric("Quest xong", completed)
            metric_columns[3].metric("Đang khám phá", in_journey)
            if pages.get("rpg") is not None:
                st.page_link(
                    pages["rpg"],
                    label="Mở Xưởng nhân vật",
                    icon=":material/shield:",
                )

    st.caption(f"{available} nhiệm vụ khả dụng trong lớp/sự kiện của bạn.")
    return quests


def _render_role_progress(user: Any) -> None:
    role = user["role"]
    if role == "teacher":
        stats = dashboard_service.get_teacher_dashboard_stats(int(user["id"]))
        columns = st.columns(4)
        columns[0].metric("Lớp của tôi", stats["class_count"])
        columns[1].metric("Quest đang mở", stats["active_quest_count"])
        columns[2].metric("Bài quest đã duyệt", stats["completed_quest_submission_count"])
        columns[3].metric("Lượt game đã kết thúc", stats["completed_game_attempt_count"])
    elif role == "activity_organizer":
        stats = dashboard_service.get_organizer_dashboard_stats(int(user["id"]))
        columns = st.columns(4)
        columns[0].metric("Sự kiện được phân quyền", stats["event_count"])
        columns[1].metric("Lượt đăng ký", stats["registration_count"])
        columns[2].metric("Người đã tham gia", stats["participant_count"])
        columns[3].metric("Người hoàn thành", stats["completed_participant_count"])
    elif role == "administrator":
        columns = st.columns(3)
        columns[0].metric("Tài khoản đang hoạt động", count_users(active_only=True))
        columns[1].metric("Lớp học", count_records("classes"))
        columns[2].metric("Nhiệm vụ", count_records("quests"))


def _render_active_quests(
    quests: list[dict[str, Any]], pages: dict[str, Any]
) -> None:
    active = [
        quest
        for quest in quests
        if quest["display_status"] in {"in_progress", "submitted", "overdue"}
    ]
    st.subheader("Đang trên hành trình", icon=":material/flag:")
    if not active:
        st.caption("Chưa có nhiệm vụ đang thực hiện.")
        if pages.get("quests") is not None:
            st.page_link(
                pages["quests"],
                label=f"Khám phá {sum(q['display_status'] == 'unaccepted' for q in quests)} nhiệm vụ khả dụng",
                icon=":material/explore:",
            )
        return

    for quest in active[:3]:
        with st.container(key=f"home_active_quest_{quest['id']}"):
            title_column, reward_column = st.columns([3, 1], vertical_alignment="center")
            title_column.markdown(f"**{quest['title']}**")
            title_column.caption(
                f"{quest['quest_kind'].replace('_', ' ').title()} · "
                f"{quest['display_status'].replace('_', ' ').title()}"
            )
            reward_column.markdown(
                f"**{quest['xp_reward']} XP** · **{quest['gp_reward']} GP**"
            )
    if pages.get("quests") is not None:
        st.page_link(
            pages["quests"],
            label="Mở Nhật ký phiêu lưu",
            icon=":material/arrow_forward:",
        )


def _render_recent_activity(user_id: int, role: str) -> None:
    st.subheader("Hoạt động gần đây", icon=":material/history:")
    activity_rows: list[tuple[str, str, str, str]] = []
    if role == "student":
        game_statuses = {
            "active": "Đang chơi",
            "submitted": "Đã hoàn thành",
            "expired": "Hết giờ",
        }
        for attempt in quiz_service.list_student_attempts(user_id):
            status = game_statuses.get(attempt["status"], str(attempt["status"]))
            score = (
                f"Điểm {attempt['score']} / {attempt['max_score']}"
                if attempt["status"] != "active"
                else "Lượt chơi đang diễn ra"
            )
            activity_rows.append(
                (
                    str(attempt["finished_at"] or attempt["started_at"] or ""),
                    f"game_{attempt['id']}",
                    f"{attempt['title']} · {status}",
                    f"{attempt['game_type'].replace('_', ' ').title()} · {score}",
                )
            )

    transactions = quest_service.list_reward_transactions(user_id)
    for transaction in transactions:
        activity_rows.append(
            (
                str(transaction["created_at"] or ""),
                f"reward_{transaction['reward_type']}_{transaction['id']}",
                f"{transaction['reward_type']} · {transaction['reward_title']}",
                f"+{transaction['xp_amount']} XP · "
                f"+{transaction['gp_amount']} GP · {transaction['created_at']}",
            )
        )

    if not activity_rows:
        st.caption("Chưa có lượt chơi hoặc phần thưởng nào được ghi nhận.")
        return
    activity_rows.sort(key=lambda activity: activity[0], reverse=True)
    for _, key, title, detail in activity_rows[:5]:
        with st.container(key=f"home_activity_{key}"):
            st.markdown(f"**{title}**")
            st.caption(detail)


def _render_world_map(pages: dict[str, Any]) -> None:
    st.html('<div class="visual-kicker">BẢN ĐỒ THẾ GIỚI</div>')
    st.header("Chọn điểm đến", icon=":material/explore:")
    available_locations = [
        location for location in _WORLD_LOCATIONS if location[0] in pages
    ]
    if not available_locations:
        st.caption("Đăng nhập để mở các khu vực trong thế giới EDUQUEST.")
        return

    with st.grid("auto", min_column_width=215, gap="small"):
        for key, title, icon, description in available_locations:
            with st.container(key=f"world_location_{key}"):
                st.subheader(title, icon=icon)
                st.caption(description)
                st.page_link(
                    pages[key],
                    label="Đi đến địa điểm",
                    icon=":material/arrow_forward:",
                    width="stretch",
                )


def _render_game_exploration(pages: dict[str, Any]) -> None:
    destinations = [
        destination
        for destination in _GAME_DESTINATIONS
        if destination[0] in pages
    ]
    if not destinations:
        return
    st.html('<div class="visual-kicker">KHU THỬ THÁCH</div>')
    st.header("Khám phá trò chơi", icon=":material/sports_esports:")
    with st.grid("auto", min_column_width=225, gap="small"):
        for page_key, title, icon, description in destinations:
            with st.container(key=f"game_destination_{title.lower().replace(' ', '_')}"):
                st.subheader(title, icon=icon)
                st.caption(description)
                st.page_link(
                    pages[page_key],
                    label="Vào khu trò chơi",
                    icon=":material/play_arrow:",
                )


def render() -> None:
    pages = st.session_state.get(_NAVIGATION_KEY, {})
    user_id = st.session_state.get(auth_service.SESSION_USER_ID_KEY)
    user = auth_service.get_current_user(user_id)
    _render_hero(user, pages)

    if user is not None and user["role"] == "student":
        student_quests = _render_student_progress(int(user["id"]), pages)
        quest_column, activity_column = st.columns([1.2, 0.8], gap="large")
        with quest_column:
            _render_active_quests(student_quests, pages)
        with activity_column:
            _render_recent_activity(int(user["id"]), str(user["role"]))
    elif user is not None:
        _render_role_progress(user)
        _render_recent_activity(int(user["id"]), str(user["role"]))
    else:
        st.info(
            "Hãy đăng nhập để lưu tiến trình, mở nhiệm vụ và sử dụng nhân vật của bạn.",
            icon=":material/key:",
        )

    _render_world_map(pages)
    _render_game_exploration(pages)
