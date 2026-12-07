from __future__ import annotations

from datetime import date
import sqlite3
from typing import Any

import streamlit as st

import auth_service
import database
import leaderboard_service
import quest_service
from pages.modules.visual_components import art_path, render_section_header


_METRIC_OPTIONS = {
    "XP": "xp",
    "GP": "gp",
    "Nhiệm vụ hoàn thành": "quests",
    "Điểm trò chơi": "games",
    "Huy hiệu thành tích": "achievements",
}
_EVENT_METRIC_OPTIONS = {
    "XP từ sự kiện": "xp",
    "GP từ sự kiện": "gp",
    "Nhiệm vụ hoàn thành": "quests",
}
_PERIOD_OPTIONS = {
    "Toàn thời gian": "all",
    "Tuần này": "week",
    "Tháng này": "month",
    "Học kỳ / mùa (chọn ngày)": "custom",
}
_ACHIEVEMENT_NAMES = {
    "quest_first": "Bước chân tiên phong",
    "quest_10": "Nhà chinh phục nhiệm vụ",
    "quest_50": "Huyền thoại nhiệm vụ",
    "game_first": "Nhập cuộc",
    "game_10": "Tay chơi bền bỉ",
    "game_50": "Bậc thầy đấu trường",
    "perfect_score": "Tri thức hoàn hảo",
    "dungeon_cleared": "Kẻ chinh phục hầm ngục",
    "boss_slayer": "Thành tích trò chơi đặc biệt",
}
_TOP_TITLES = {1: "Quán quân", 2: "Á quân", 3: "Hạng ba"}
_TOP_COLORS = {1: "yellow", 2: "gray", 3: "orange"}


def _current_user() -> sqlite3.Row | None:
    user_id = st.session_state.get(auth_service.SESSION_USER_ID_KEY)
    return auth_service.get_current_user(user_id)


def _format_score(score: int | float) -> str:
    if isinstance(score, float) and not score.is_integer():
        return f"{score:,.1f}"
    return f"{int(score):,}"


def _render_top_three(rows: list[dict[str, Any]], metric_label: str) -> None:
    if not rows:
        return
    ranked = {int(row["rank"]): row for row in rows[:3]}
    podium_columns = st.columns(
        [1, 1.18, 1],
        gap="medium",
        vertical_alignment="bottom",
    )
    podium_order = (
        (podium_columns[0], ranked.get(2)),
        (podium_columns[1], ranked.get(1)),
        (podium_columns[2], ranked.get(3)),
    )
    for column, row in podium_order:
        if row is None:
            continue
        rank = int(row["rank"])
        with column.container(key=f"podium_rank_{rank}"):
            with st.container(key=f"podium_award_rank_{rank}"):
                st.badge(
                    f"HẠNG {rank} · {_TOP_TITLES[rank]}",
                    icon=":material/trophy:",
                    color=_TOP_COLORS[rank],
                )
            st.subheader(row["name"])
            st.metric(metric_label, _format_score(row["score"]))
            details = []
            if row["level"] is not None:
                details.append(f"Cấp {row['level']}")
            if row["class_names"]:
                details.append(row["class_names"])
            if details:
                st.caption(" · ".join(details))


def _render_profile(
    actor_id: int,
    student_id: int,
    scope: str,
    class_id: int | None,
    event_id: int | None,
) -> None:
    profile = leaderboard_service.get_student_profile(
        actor_id,
        student_id,
        scope,
        class_id=class_id,
        event_id=event_id,
    )
    st.subheader(f"Hồ sơ thành tích · {profile['name']}")
    if scope == "event":
        with st.container(horizontal=True):
            st.metric("XP từ sự kiện", _format_score(profile["event_xp_earned"]))
            st.metric("GP từ sự kiện", _format_score(profile["event_gp_earned"]))
            st.metric("Nhiệm vụ hoàn thành", profile["completed_quests"])
        return

    with st.grid(3, gap="small"):
        st.metric("Cấp độ", profile["level"])
        st.metric("Tổng XP", _format_score(profile["total_xp"]))
        st.metric("GP hiện có", _format_score(profile["total_gp"]))
        st.metric("Nhiệm vụ hoàn thành", profile["completed_quests"])
        st.metric("Trò chơi đã tham gia", profile["games_played"])
        st.metric(
            "Điểm trung bình trò chơi",
            (
                _format_score(profile["average_game_score"])
                if profile["games_played"]
                else "—"
            ),
        )
    if profile["class_names"]:
        st.caption(f"Lớp: {profile['class_names']}")

    st.markdown("**Huy hiệu và thành tích**")
    if profile["achievements"]:
        st.dataframe(
            [
                {
                    "Thành tích": _ACHIEVEMENT_NAMES.get(
                        item["achievement_key"], item["achievement_key"]
                    ),
                    "Ngày đạt": item["awarded_at"],
                }
                for item in profile["achievements"]
            ],
            alt=f"Lịch sử huy hiệu và thành tích của {profile['name']}",
            hide_index=True,
        )
    else:
        st.caption("Chưa có huy hiệu được ghi nhận.")


def _available_classes(role: str, user_id: int) -> list[sqlite3.Row]:
    if role == "administrator":
        return database.search_all_classes(user_id)
    if role == "teacher":
        return database.list_teacher_classes(user_id)
    if role == "student":
        return database.list_student_classes(user_id)
    return []


def render() -> None:
    user = _current_user()
    if user is None:
        st.error("Vui lòng đăng nhập để xem bảng xếp hạng.")
        st.stop()
    role = str(user["role"])
    user_id = int(user["id"])
    if role not in {
        "administrator",
        "teacher",
        "activity_organizer",
        "student",
    }:
        st.error("Bạn không có quyền truy cập trang này.")
        st.stop()

    render_section_header(
        key="leaderboard",
        eyebrow="HALL OF FAME · ĐẠI SẢNH VINH DANH",
        title="Leaderboard · Bảng xếp hạng",
        description=(
            "Thi đua theo XP, GP, nhiệm vụ, trò chơi và huy hiệu. "
            "Điểm được đọc từ SQLite; bảng xếp hạng không tự cộng XP hoặc GP."
        ),
        icon=":material/trophy:",
    )
    with st.container(key="hall_of_fame_art"):
        image_column, copy_column = st.columns(
            [1.1, 1.9],
            gap="large",
            vertical_alignment="center",
        )
        with image_column:
            st.image(
                art_path("hall_of_fame_pixel.png"),
                width="stretch",
                alt="Đại sảnh pixel-art với cúp và ba bục vinh danh",
            )
        with copy_column:
            st.html('<div class="visual-kicker">VINH DANH NỖ LỰC</div>')
            st.subheader("Thành tích được ghi nhận, không dựng sẵn")
            st.caption(
                "Chọn phạm vi, tiêu chí và thời gian để xem thứ hạng được tính "
                "từ dữ liệu EDUQUEST."
            )

    class_rows = _available_classes(role, user_id)
    event_rows: list[sqlite3.Row] = []
    if role in {"administrator", "activity_organizer"}:
        event_rows = quest_service.list_events(user_id)

    scope_options: list[str]
    if role == "administrator":
        scope_options = ["Toàn hệ thống", "Theo lớp"]
        if event_rows:
            scope_options.append("Theo sự kiện")
    elif role == "teacher":
        scope_options = ["Theo lớp"]
    elif role == "activity_organizer":
        scope_options = ["Theo sự kiện"]
    else:
        scope_options = ["Toàn hệ thống", "Theo lớp"]
    selected_scope = st.segmented_control(
        "Phạm vi bảng xếp hạng",
        options=scope_options,
        default=scope_options[0],
        key="leaderboard_scope",
        required=True,
    )
    if selected_scope is None:
        return
    scope = {
        "Toàn hệ thống": "global",
        "Theo lớp": "class",
        "Theo sự kiện": "event",
    }[selected_scope]

    class_id: int | None = None
    event_id: int | None = None
    if scope == "class":
        if not class_rows:
            st.info("Bạn chưa có lớp học nằm trong phạm vi được phép xem.")
            return
        classes_by_id = {int(row["id"]): row for row in class_rows}
        class_id = st.selectbox(
            "Lớp học",
            options=list(classes_by_id),
            format_func=lambda value: (
                f"{classes_by_id[value]['name']} · "
                f"{classes_by_id[value]['class_code'] or 'Chưa có mã lớp'}"
            ),
            key="leaderboard_class",
        )
    elif scope == "event":
        if not event_rows:
            st.info("Chưa có sự kiện nào trong phạm vi tổ chức của bạn.")
            return
        events_by_id = {int(row["id"]): row for row in event_rows}
        event_id = st.selectbox(
            "Sự kiện",
            options=list(events_by_id),
            format_func=lambda value: str(events_by_id[value]["title"]),
            key="leaderboard_event",
        )

    metric_options = (
        _EVENT_METRIC_OPTIONS if scope == "event" else _METRIC_OPTIONS
    )
    controls, period_control = st.columns(2)
    with controls:
        metric_label = st.segmented_control(
            "Tiêu chí xếp hạng",
            options=list(metric_options),
            default=list(metric_options)[0],
            key="leaderboard_metric",
            required=True,
        )
    with period_control:
        period_label = st.segmented_control(
            "Thời gian",
            options=list(_PERIOD_OPTIONS),
            default="Tuần này",
            key="leaderboard_period",
            required=True,
        )
    if metric_label is None or period_label is None:
        return
    period = _PERIOD_OPTIONS[period_label]

    start_date: date | None = None
    end_date: date | None = None
    if period == "custom":
        today = date.today()
        default_start = today.replace(day=1)
        date_columns = st.columns(2)
        start_date = date_columns[0].date_input(
            "Ngày bắt đầu học kỳ / mùa",
            value=default_start,
            key="leaderboard_start_date",
        )
        end_date = date_columns[1].date_input(
            "Ngày kết thúc học kỳ / mùa",
            value=today,
            key="leaderboard_end_date",
        )

    try:
        board = leaderboard_service.get_leaderboard(
            user_id,
            metric=metric_options[metric_label],
            period=period,
            scope=scope,
            class_id=class_id,
            event_id=event_id,
            start_date=start_date,
            end_date=end_date,
        )
    except (LookupError, PermissionError, ValueError) as error:
        st.error(str(error))
        return

    metric = board["metric"]
    score_labels = {
        "xp": "XP",
        "gp": "GP",
        "quests": "Nhiệm vụ hoàn thành",
        "games": "Tổng điểm trò chơi",
        "achievements": "Huy hiệu",
    }
    if scope == "event":
        score_labels.update({"xp": "XP sự kiện", "gp": "GP sự kiện"})
    st.caption(
        f"Phạm vi: {board['scope_label']} · Tiêu chí: {metric_label} · "
        f"Thời gian: {board['period_label']}"
    )
    rank_change = board["rank_change"]
    if role == "student" and rank_change:
        st.success(
            f"Chúc mừng! Bạn vừa tăng hạng từ #{rank_change['previous_rank']} "
            f"lên #{rank_change['rank']}."
        )

    rows = board["rows"]
    _render_top_three(rows, score_labels[metric])
    if not rows:
        st.info("Chưa có dữ liệu trong phạm vi và thời gian đã chọn.")
        return

    search = st.text_input(
        "Tìm sinh viên",
        placeholder="Nhập tên sinh viên",
        key="leaderboard_search",
    ).strip().casefold()
    visible_rows = [
        row
        for row in rows
        if not search or search in str(row["name"]).casefold()
    ]
    remaining_rows = [
        row for row in visible_rows if int(row["rank"]) > 3
    ]
    table_rows = []
    for row in remaining_rows:
        rank = int(row["rank"])
        record: dict[str, Any] = {
            "Hạng": rank,
            "Danh hiệu": _TOP_TITLES.get(rank, ""),
            "Sinh viên": row["name"],
            "Lớp": row["class_names"] or ("—" if scope != "event" else ""),
            score_labels[metric]: row["score"],
        }
        if scope != "event":
            record.update(
                {
                    "Cấp độ": row["level"],
                    "XP tổng": row["current_xp"],
                    "GP hiện có": row["current_gp"],
                    "Nhiệm vụ": row["completed_quests"],
                    "Số lượt chơi": row["games_played"],
                    "Điểm game TB": round(row["average_game_score"], 1),
                    "Huy hiệu": row["achievement_count"],
                }
            )
        table_rows.append(record)
    if table_rows:
        st.subheader("Các vị trí tiếp theo")
        st.dataframe(
            table_rows,
            alt=f"Bảng xếp hạng {metric_label} trong phạm vi {board['scope_label']}",
            hide_index=True,
        )
    else:
        st.caption("Không có thêm vị trí nào phù hợp với bộ lọc tìm kiếm.")

    if visible_rows:
        row_by_id = {int(row["user_id"]): row for row in visible_rows}
        selected_student_id = st.selectbox(
            "Xem hồ sơ thành tích",
            options=list(row_by_id),
            format_func=lambda value: (
                f"#{row_by_id[value]['rank']} · {row_by_id[value]['name']}"
            ),
            key="leaderboard_profile_student",
        )
        try:
            _render_profile(
                user_id,
                selected_student_id,
                scope,
                class_id,
                event_id,
            )
        except (LookupError, PermissionError, ValueError) as error:
            st.error(str(error))

    if board["awards"]:
        with st.expander("Lịch sử danh hiệu tuần / tháng"):
            st.dataframe(
                [
                    {
                        "Kỳ": award["period_label"],
                        "Hạng": award["rank"],
                        "Danh hiệu": award["title"],
                        "Sinh viên": award["name"],
                    }
                    for award in board["awards"]
                ],
                alt="Lịch sử danh hiệu leaderboard theo tuần và tháng",
                hide_index=True,
            )
            st.caption(
                "Danh hiệu được lưu một lần khi kỳ tuần/tháng đã kết thúc. "
                "Danh hiệu không làm thay đổi XP hoặc GP."
            )
    if role == "student" and board["rank_history"]:
        with st.expander("Lịch sử thứ hạng của bạn"):
            st.dataframe(
                [
                    {
                        "Hạng": item["rank"],
                        "Thời điểm ghi nhận": item["created_at"],
                    }
                    for item in board["rank_history"]
                ],
                alt="Lịch sử thay đổi thứ hạng của bạn",
                hide_index=True,
            )

    st.caption(
        "XP/GP toàn thời gian lấy từ hồ sơ ví hiện có; trong kỳ, GP là số "
        "được nhận trừ phần đã chi. Điểm trò chơi là tổng điểm các lượt đã kết thúc."
    )
