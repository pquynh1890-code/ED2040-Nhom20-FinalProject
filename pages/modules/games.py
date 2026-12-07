from __future__ import annotations

from datetime import datetime, timezone
import sqlite3
from typing import Any, Callable

import streamlit as st

import auth_service
import character_ui
import quiz_service
import quest_service
from pages.modules import quiz_battle
from pages.modules.visual_components import (
    game_art_path,
    render_page_banner,
    render_section_header,
)


_GAME_CATEGORIES = (
    ("daily", "Daily Quest", "Nhiệm vụ học tập hằng ngày"),
    ("weekly", "Weekly Quest", "Mục tiêu học tập theo tuần"),
    ("team", "Team Quest", "Thử thách phối hợp đồng đội"),
    ("challenge", "Challenge Quest", "Thử thách đặc biệt"),
    ("treasure", "Treasure Quest", "Nhiệm vụ khám phá kho báu"),
)
_GAME_LABELS = {
    "quiz_battle": "Quiz Battle",
    "memory_match": "Memory Match",
    "dungeon_challenge": "Dungeon Challenge",
}
_STATUS_LABELS = {
    "draft": "Bản nháp",
    "published": "Đang mở",
    "closed": "Đã đóng",
    "moderated": "Đã tạm khóa",
}
_NAVIGATION_PAGES: dict[str, Any] = {}


def configure_navigation_pages(
    quiz_battle_page: Any,
    quests_page: Any,
) -> None:
    _NAVIGATION_PAGES.update(
        quiz_battle=quiz_battle_page,
        quests=quests_page,
    )


def _render_page_link(
    page_key: str,
    label: str,
    icon: str,
) -> None:
    page = _NAVIGATION_PAGES.get(page_key)
    if page is not None:
        st.page_link(page, label=label, icon=icon)


def _handle(action: Callable[[], Any]) -> Any:
    try:
        result = action()
        return True if result is None else result
    except sqlite3.IntegrityError:
        st.error("Không thể lưu do dữ liệu đã tồn tại hoặc đang được sử dụng.")
    except (LookupError, PermissionError, ValueError) as error:
        st.error(str(error))
    return None


def _game_window_state(game: dict[str, Any]) -> str:
    now = datetime.now(timezone.utc)
    starts_at = datetime.fromisoformat(game["starts_at"].replace("Z", "+00:00"))
    closes_at = datetime.fromisoformat(game["closes_at"].replace("Z", "+00:00"))
    if now < starts_at:
        return "upcoming"
    if now >= closes_at:
        return "ended"
    return "open"


@st.fragment(run_every="1s")
def _render_active_game(student_id: int, attempt_id: int, game_type: str) -> None:
    if game_type == "memory_match":
        view = _handle(
            lambda: quiz_service.get_memory_game_view(student_id, attempt_id)
        )
        if view is None:
            return
        if view["status"] != "active":
            quiz_battle.render_attempt_result(student_id, attempt_id)
            return

        if view.get("is_paused"):
            st.warning(
                "Memory Match đang tạm dừng. Bàn chơi và thời gian còn lại được giữ nguyên."
            )
        st.image(
            game_art_path("memory_match"),
            alt="Bàn ghép thẻ trong căn phòng ký ức",
            width="stretch",
        )
        st.subheader("Memory Match · tìm các cặp ghi nhớ")
        st.caption(
            "Lật hai thẻ mỗi lượt. Các thẻ đã ghép đúng sẽ được giữ mở; "
            "hãy hoàn thành tất cả cặp trước khi hết giờ."
        )
        st.progress(
            view["progress"],
            text=f"Đã ghép {view['matched_pairs']} / {view['total_pairs']} cặp",
        )
        moves_col, timer_col = st.columns(2)
        moves_col.metric("Lượt lật", view["moves"])
        timer_col.metric("Thời gian còn lại", f"{view['seconds_remaining']} giây")
        if view["last_outcome"] == "match":
            st.success("Tìm đúng cặp!")
        elif view["last_outcome"] == "miss":
            st.warning("Hai thẻ chưa khớp. Hãy thử cặp khác.")

        with st.grid("auto", min_column_width=130, gap="small"):
            for card in view["cards"]:
                label = card["text"] or "Lật thẻ"
                if card["is_matched"]:
                    st.button(
                        label,
                        key=f"memory_{attempt_id}_{card['id']}",
                        disabled=True,
                        type="primary",
                        width="stretch",
                        wrap=True,
                    )
                elif card["is_flipped"]:
                    st.button(
                        label,
                        key=f"memory_{attempt_id}_{card['id']}",
                        disabled=True,
                        width="stretch",
                        wrap=True,
                    )
                elif st.button(
                    label,
                    key=f"memory_{attempt_id}_{card['id']}",
                    width="stretch",
                    wrap=True,
                    disabled=bool(view.get("is_paused")),
                ):
                    result = _handle(
                        lambda card_id=card["id"]: quiz_service.flip_memory_card(
                            student_id, attempt_id, card_id
                        )
                    )
                    if result is not None:
                        st.rerun(scope="fragment")
        return

    view = _handle(lambda: quiz_service.get_attempt_view(student_id, attempt_id))
    if view is None:
        return
    if view["status"] != "active":
        quiz_battle.render_attempt_result(student_id, attempt_id)
        return

    if view.get("is_paused"):
        st.image(
            game_art_path("dungeon_challenge"),
            alt="Hành lang pixel-art dẫn vào hầm ngục",
            width="stretch",
        )
        st.subheader(view["title"])
        st.warning(
            "Dungeon Challenge đang tạm dừng. Sinh lực, tiến độ và thời gian còn lại được giữ nguyên."
        )
        question_index = view.get("question_index")
        question_total = view.get("question_total")
        if isinstance(question_index, int) and isinstance(question_total, int):
            st.progress(
                question_index / max(1, question_total),
                text=f"Đang tạm dừng · câu {question_index} / {question_total}",
            )
        health = view.get("player_health")
        health_max = view.get("player_health_max")
        monster_health = view.get("monster_health")
        monster_health_max = view.get("monster_health_max")
        if all(
            isinstance(value, int)
            for value in (health, health_max, monster_health, monster_health_max)
        ):
            player_column, monster_column, timer_column = st.columns(3)
            player_column.progress(
                health / max(1, health_max),
                text=f"Sinh lực {health} / {health_max}",
            )
            monster_column.progress(
                monster_health / max(1, monster_health_max),
                text=f"Quái vật {monster_health} / {monster_health_max}",
            )
            remaining = view.get("question_seconds_remaining")
            if isinstance(remaining, int):
                timer_column.metric("Thời gian", f"{remaining} giây")
        return

   
    st.subheader(view["title"])
    st.caption("Dungeon Challenge · trả lời đúng để tấn công quái vật.")
    st.progress(
        min(1.0, max(0.0, view["question_index"] / max(1, view["question_total"]))),
        text=f"Tiến độ: câu {view['question_index']} / {view['question_total']}",
    )

    health_col, monster_col, timer_col = st.columns(3)
    health_col.progress(
        min(1.0, max(0.0, view["player_health"] / max(1, view["player_health_max"]))),
        text=f"Sinh lực {view['player_health']} / {view['player_health_max']}",
    )
    monster_col.progress(
        min(1.0, max(0.0, view["monster_health"] / max(1, view["monster_health_max"]))),
        text=f"Quái vật {view['monster_health']} / {view['monster_health_max']}",
    )
    timer_col.metric("Thời gian", f"{view['seconds_remaining']} giây")

    if view.get("last_feedback"):
        feedback = view["last_feedback"]
        if feedback["is_correct"]:
            st.success("Đòn đánh trúng mục tiêu!")
        else:
            st.warning("Đòn đánh trượt. Bạn mất một sinh lực.")
        if feedback["explanation"]:
            st.caption(feedback["explanation"])

    question = view["question"]
    with st.form(f"dungeon_answer_{attempt_id}_{question['id']}"):
        st.markdown(f"### {question['prompt']}")
        answer = quiz_battle.render_question_options(attempt_id, question)
        submitted = st.form_submit_button(
            "Trả lời và tấn công",
            type="primary",
            icon=":material/swords:",
        )
    if submitted:
        response = _handle(
            lambda: quiz_service.submit_answer(
                student_id,
                attempt_id,
                int(question["id"]),
                answer,
            )
        )
        if response is not None:
            st.rerun(scope="fragment")


def _render_game_history(student_id: int, quiz_id: int) -> None:
    attempts = [
        row
        for row in quiz_service.list_student_attempts(student_id)
        if int(row["quiz_id"]) == quiz_id
    ]
    if not attempts:
        st.caption("Chưa có lượt chơi nào.")
        return
    st.dataframe(
        [
            {
                "Trạng thái": {
                    "active": "Đang chơi",
                    "submitted": "Đã hoàn thành",
                    "expired": "Hết giờ",
                }[row["status"]],
                "Điểm": (
                    f"{row['score']} / {row['max_score']}"
                    if row["status"] != "active"
                    else "—"
                ),
                "Độ chính xác": (
                    f"{row['correct_count'] / max(1, row['question_count']):.0%}"
                    if row["status"] != "active"
                    else "—"
                ),
                "Thời gian": (
                    f"{row['elapsed_ms'] / 1000:.1f} giây"
                    if row["elapsed_ms"] is not None
                    else "—"
                ),
                "XP": row["xp_awarded"],
                "GP": row["gp_awarded"],
                "Bắt đầu": row["started_at"],
            }
            for row in attempts
        ],
        alt="Lịch sử lượt chơi và phần thưởng của bạn",
        hide_index=True,
    )


def _render_student_games(student_id: int) -> None:
    quizzes = [
        game
        for game in quiz_service.list_student_quizzes(student_id)
        if game["game_type"] in {"memory_match", "dungeon_challenge"}
    ]
    if not quizzes:
        st.info("Chưa có Memory Match hoặc Dungeon Challenge được giao cho lớp bạn.")
        _render_game_history(student_id, -1)
        return

    game_by_id = {int(game["id"]): game for game in quizzes}
    selected_id = st.selectbox(
        "Chọn trò chơi được giao",
        options=list(game_by_id),
        format_func=lambda value: (
            f"{game_by_id[value]['title']} · "
            f"{_GAME_LABELS[game_by_id[value]['game_type']]}"
        ),
        key="learning_game_student_selected_id",
    )
    game = game_by_id[selected_id]
    with st.container(border=True):
        art_column, details_column = st.columns([1, 1.8], gap="large")
        art_column.image(
            game_art_path(game["game_type"]),
            alt=f"Ảnh bìa minh họa cho trò chơi {_GAME_LABELS[game['game_type']]}",
            width="stretch",
        )
        with details_column:
            st.markdown(f"### {game['title']}")
            st.write(game["description"] or "Giáo viên chưa thêm mô tả.")
            st.caption(
                f"{_GAME_LABELS[game['game_type']]} · {game['question_count']} câu · "
                f"Độ khó {game['game_difficulty']} · "
                f"Tối đa {game['duration_seconds']} giây"
            )
            st.caption(
                f"Mở: {game['starts_at']} · Đóng: {game['closes_at']} · "
                f"Thưởng tối đa: {game['xp_reward']} XP / {game['gp_reward']} GP"
            )

    active_attempt_id = quiz_service.get_active_attempt(student_id, selected_id)
    if game["is_paused"]:
        if active_attempt_id is not None:
            _render_active_game(
                student_id, active_attempt_id, game["game_type"]
            )
        else:
            st.warning(
                "Trò chơi đang tạm dừng. Lượt đang chơi được giữ nguyên và sẽ tiếp tục khi giáo viên mở lại."
            )
    elif active_attempt_id is not None:
        _render_active_game(
            student_id, active_attempt_id, game["game_type"]
        )
    else:
        remembered = st.session_state.get("learning_game_attempt")
        if (
            remembered
            and remembered.get("user_id") == student_id
            and remembered.get("quiz_id") == selected_id
        ):
            quiz_battle.render_attempt_result(
                student_id, int(remembered["attempt_id"])
            )
        elif int(game["attempt_count"]) > 0:
            previous = next(
                (
                    row
                    for row in quiz_service.list_student_attempts(student_id)
                    if int(row["quiz_id"]) == selected_id
                    and row["status"] in {"submitted", "expired"}
                ),
                None,
            )
            if previous is not None:
                quiz_battle.render_attempt_result(
                    student_id, int(previous["id"])
                )

        if game["status"] != "published":
            st.info("Trò chơi đã đóng và hiện không nhận lượt mới.")
        elif _game_window_state(game) == "upcoming":
            st.info("Trò chơi chưa mở. Hãy quay lại trong khung thời gian tham gia.")
        elif _game_window_state(game) == "ended":
            st.info("Thời hạn tham gia trò chơi đã kết thúc.")
        elif int(game["attempt_count"]) >= int(game["max_attempts"]):
            st.info("Bạn đã sử dụng hết số lượt chơi.")
        elif st.button(
            "Bắt đầu trò chơi",
            type="primary",
            icon=":material/sports_esports:",
            key=f"learning_game_start_{selected_id}",
        ):
            attempt_id = _handle(
                lambda: quiz_service.start_attempt(student_id, selected_id)
            )
            if attempt_id is not None:
                st.session_state["learning_game_attempt"] = {
                    "user_id": student_id,
                    "quiz_id": selected_id,
                    "attempt_id": attempt_id,
                }
                st.rerun()

    st.subheader("Lịch sử chơi")
    _render_game_history(student_id, selected_id)
    st.subheader("Bảng xếp hạng")
    leaderboard = _handle(
        lambda: quiz_service.list_leaderboard(student_id, selected_id)
    )
    if leaderboard:
        character_ui.render_quiz_leaderboard_characters(
            student_id,
            selected_id,
            leaderboard,
            team_mode=False,
        )
        st.dataframe(
            [
                {
                    "Hạng": row["rank"],
                    "Sinh viên": row["name"],
                    "Điểm": row["score"],
                    "Thời gian (giây)": f"{row['elapsed_ms'] / 1000:.1f}",
                }
                for row in leaderboard[:10]
            ],
            alt="Bảng xếp hạng trò chơi trong lớp được giao",
            hide_index=True,
        )


def _render_teacher_games(
    teacher_id: int, activity_organizer: bool = False
) -> None:
    st.subheader(
        "Công cụ tổ chức sự kiện" if activity_organizer else "Công cụ giáo viên"
    )
    st.write(
        (
            "Tạo trò chơi từ ngân hàng câu hỏi và giao cho sự kiện của bạn. "
            "Quyền quản lý, danh sách thành viên và XP/GP tuân theo quyền sự kiện."
            if activity_organizer
            else "Tạo lớp học, soạn câu hỏi riêng hoặc nhập hàng loạt, rồi giao trò chơi "
            "cho các lớp. Quyền sở hữu, thời gian, điểm và XP/GP được kiểm tra ở tầng "
            "xử lý dữ liệu."
        )
    )
    _render_page_link(
        "quiz_battle",
        "Tạo trò chơi, nhập câu hỏi và xem kết quả",
        ":material/add_task:",
    )

    games = [
        row
        for row in quiz_service.list_teacher_quizzes(teacher_id)
        if row["game_type"] != "quiz_battle"
    ]
    if not games:
        st.info("Chưa có trò chơi. Tạo trò chơi ở trang Quiz Battle.")
        return

    st.subheader("Trò chơi đã tạo")
    st.dataframe(
        [
            {
                "Tên trò chơi": row["title"],
                "Loại": _GAME_LABELS.get(row["game_type"], row["game_type"]),
                "Lớp / sự kiện": row["class_names"] or "—",
                "Trạng thái": _STATUS_LABELS[row["status"]],
                "Câu hỏi": row["saved_question_count"],
                "Lượt chơi": row["attempt_count"],
            }
            for row in games
        ],
        alt="Danh sách trò chơi giáo viên đã giao và số lượt tham gia",
        hide_index=True,
    )
    game_by_id = {int(row["id"]): row for row in games}
    selected_id = st.selectbox(
        "Xem thống kê trò chơi",
        options=list(game_by_id),
        format_func=lambda value: (
            f"{game_by_id[value]['title']} · "
            f"{_GAME_LABELS.get(game_by_id[value]['game_type'], 'Game')}"
        ),
        key="learning_game_teacher_stats_id",
    )
    results = quiz_service.list_teacher_results(teacher_id, selected_id)
    completed = [
        row for row in results if row["status"] in {"submitted", "expired"}
    ]
    stats_col, score_col, accuracy_col = st.columns(3)
    stats_col.metric("Lượt hoàn thành", len(completed))
    score_col.metric(
        "Điểm trung bình",
        (
            f"{sum(int(row['score']) for row in completed) / len(completed):.1f}"
            if completed
            else "—"
        ),
    )
    accuracy_col.metric(
        "Tỷ lệ đúng trung bình",
        (
            f"{sum(int(row['correct_count']) / max(1, int(row['question_count'])) for row in completed) / len(completed):.0%}"
            if completed
            else "—"
        ),
    )
    if results:
        st.dataframe(
            [
                {
                    "Sinh viên": row["full_name"],
                    "Trạng thái": row["status"],
                    "Điểm": f"{row['score']} / {row['max_score']}",
                    "Đúng": f"{row['correct_count']} / {row['question_count']}",
                    "Thời gian": (
                        f"{row['elapsed_ms'] / 1000:.1f} giây"
                        if row["elapsed_ms"] is not None
                        else "—"
                    ),
                    "Tốc độ trả lời TB": (
                        f"{row['average_response_ms'] / 1000:.1f} giây"
                        if row["average_response_ms"] is not None
                        else "—"
                    ),
                    "XP": row["xp_awarded"],
                    "GP": row["gp_awarded"],
                }
                for row in results
            ],
            alt="Kết quả và phần thưởng của sinh viên trong trò chơi đã chọn",
            hide_index=True,
        )


def render() -> None:
    user_id = st.session_state.get(auth_service.SESSION_USER_ID_KEY)
    user = auth_service.get_current_user(user_id)
    if user is None:
        st.error("Vui lòng đăng nhập để mở Game Center.")
        st.stop()

    with st.container(key="game_center"):
        if user["role"] == "student":
            quests = quest_service.list_student_quests(int(user["id"]))
        elif user["role"] == "administrator":
            quests = [
                row
                for row in quest_service.list_admin_quest_overview(int(user["id"]))
                if row["is_active"]
            ]
        else:
            quests = quest_service.list_creator_quests(int(user["id"]))
        counts = {
            kind: sum(1 for quest in quests if quest["quest_kind"] == kind)
            for kind, _, _ in _GAME_CATEGORIES
        }

        render_page_banner(
            key="game_center",
            eyebrow="Đấu trường tri thức",
            title="Game Center · Trò chơi học tập",
            description=(
                "Các lượt chơi, thời hạn, điểm số và phần thưởng được lưu trong SQLite; "
                "sinh viên chỉ xem được trò chơi và kết quả thuộc phạm vi của mình."
            ),
            image="game_center_portals_pixel.png",
            image_alt="Ba cổng pixel-art dẫn đến các trò chơi EDUQUEST",
            pixel_art=True,
        )
        render_section_header(
            key="game_destinations",
            eyebrow="Chọn hành trình",
            title="Cánh cổng trò chơi",
            description="Mỗi đấu trường giữ luật chơi, lượt tham gia và kết quả riêng.",
            icon=":material/sports_esports:",
        )
        with st.grid("auto", min_column_width=190, gap="small"):
            for game_type, name, icon, description, alt in (
                (
                    "quiz_battle",
                    "Quiz Battle",
                    ":material/quiz:",
                    "Trắc nghiệm có tính giờ, điểm và xếp hạng.",
                    "Tinh thể tri thức trong đấu trường Quiz Battle",
                ),
                (
                    "memory_match",
                    "Memory Match",
                    ":material/grid_view:",
                    "Ghép thẻ từ câu hỏi hoặc bộ nối cặp.",
                    "Các thẻ rune cần ghép đôi trong căn phòng ký ức",
                ),
                (
                    "dungeon_challenge",
                    "Dungeon Challenge",
                    ":material/explore:",
                    "Vượt màn với ba sinh lực và phần thưởng.",
                    "Hành lang đá dẫn vào Dungeon Challenge",
                ),
            ):
                with st.container(
                    key=f"game_destination_{game_type}",
                    border=True,
                    height="stretch",
                ):
                    st.image(
                        game_art_path(game_type),
                        alt=alt,
                        width="stretch",
                    )
                    st.subheader(name, icon=icon)
                    st.write(description)

        if user["role"] == "student":
            character_ui.render_student_summary(int(user["id"]), compact=True)
            st.subheader("Trò chơi được giao")
            _render_student_games(int(user["id"]))
            _render_page_link(
                "quiz_battle",
                "Mở Quiz Battle",
                ":material/quiz:",
            )
        elif user["role"] == "teacher":
            _render_teacher_games(int(user["id"]))
        elif user["role"] == "administrator":
            st.write(
                "Quản trị viên giám sát, đóng hoặc kiểm tra nội dung tại khu vực Quiz Battle."
            )
            _render_page_link(
                "quiz_battle",
                "Mở bảng giám sát trò chơi",
                ":material/admin_panel_settings:",
            )
        else:
            _render_teacher_games(
                int(user["id"]),
                activity_organizer=user["role"] == "activity_organizer",
            )

        render_section_header(
            key="game_quest_board",
            eyebrow="Nhiệm vụ học tập",
            title="Quest Board",
            description="Số nhiệm vụ hiện có trong phạm vi tài khoản của bạn.",
            icon=":material/flag:",
        )
        with st.grid("auto", min_column_width=200, gap="small"):
            for kind, title, description in _GAME_CATEGORIES:
                with st.container(key=f"game_quest_kind_{kind}", border=True):
                    st.markdown(f"### {title}")
                    st.write(description)
                    st.metric("Nhiệm vụ khả dụng", counts[kind])
        _render_page_link(
            "quests",
            "Mở Quest Board",
            ":material/flag:",
        )
