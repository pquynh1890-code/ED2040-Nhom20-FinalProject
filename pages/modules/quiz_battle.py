from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
import hashlib
import json
import random
import sqlite3
from pathlib import Path
from typing import Any
import uuid

import streamlit as st

import auth_service
import character_ui
from pages.modules import quiz_battle_art
import quiz_bulk_import
import quiz_service
import quest_service
from pages.modules.visual_components import (
    render_mobile_tab_hint,
    render_page_banner,
)


_MODE_LABELS = {
    "arena": "Quiz Arena · cá nhân",
    "team": "Team Battle · đấu đội",
    "boss": "Boss Challenge · diệt Boss",
}
_GAME_TYPE_LABELS = {
    "quiz_battle": "Quiz Battle · đấu trường",
    "memory_match": "Memory Match · lật thẻ",
    "dungeon_challenge": "Dungeon Challenge · hầm ngục",
}
_GAME_DIFFICULTY_LABELS = {
    "easy": "Dễ",
    "medium": "Trung bình",
    "hard": "Khó",
}
_QUESTION_DIFFICULTY_LABELS = {
    "all": "Mọi độ khó",
    **_GAME_DIFFICULTY_LABELS,
}
_DELIVERY_LABELS = {
    "live": "Trận đấu trực tiếp",
    "assignment": "Bài kiểm tra trong thời hạn",
}
_QUESTION_LABELS = {
    "single": "Trắc nghiệm một đáp án",
    "multiple": "Trắc nghiệm nhiều đáp án",
    "true_false": "Đúng / sai",
    "matching": "Nối cặp",
}
_FEEDBACK_LABELS = {
    "immediate": "Sau mỗi câu",
    "after_quiz": "Sau khi hoàn thành",
    "none": "Không hiển thị đáp án",
}
_QUIZ_STATUS_LABELS = {
    "draft": "Bản nháp",
    "published": "Đang mở",
    "closed": "Đã đóng",
    "moderated": "Đã tạm khóa",
}
_BULK_ERROR_MESSAGES = {
    "Question is required.": "Nội dung câu hỏi không được để trống.",
    "Question must be 2000 characters or fewer.": "Nội dung câu hỏi tối đa 2.000 ký tự.",
    "Choices must be 5000 characters or fewer.": "Danh sách lựa chọn tối đa 5.000 ký tự.",
    "Correct answer must be 1000 characters or fewer.": "Đáp án tối đa 1.000 ký tự.",
    "Explanation must be 2000 characters or fewer.": "Lời giải thích tối đa 2.000 ký tự.",
    "Select a valid question type.": "Loại câu hỏi không hợp lệ.",
    "Points must be an integer.": "Điểm phải là số nguyên.",
    "Points must be between 1 and 1000.": "Điểm phải nằm trong khoảng 1 đến 1.000.",
    "Difficulty must be easy, medium, or hard.": "Độ khó phải là Dễ, Trung bình hoặc Khó.",
    "Choices must use one `key | text` entry per line.": "Mỗi lựa chọn cần theo dạng `mã | nội dung`.",
    "Add 2–8 choices with unique keys.": "Cần từ 2 đến 8 lựa chọn có mã khác nhau.",
    "Correct answer keys must match the listed choices.": "Đáp án đúng phải trùng mã một lựa chọn đã khai báo.",
    "Single-answer questions must have exactly one correct choice.": "Câu một đáp án chỉ được có đúng một đáp án đúng.",
    "Correct answer keys cannot repeat.": "Mã đáp án đúng không được lặp.",
    "For True/False, enter true or false as the answer.": "Câu Đúng/Sai cần có đáp án Đúng hoặc Sai.",
    "Matching pairs must use one `left | right` entry per line.": "Mỗi cặp nối cần theo dạng `vế trái | vế phải`.",
    "Add 2–8 matching pairs.": "Cần từ 2 đến 8 cặp nối.",
    "Matching prompts must be unique.": "Các vế trái trong câu nối không được trùng.",
    "Matching answers must be unique.": "Các vế phải trong câu nối không được trùng.",
}


def _require_user(roles: tuple[str, ...]) -> sqlite3.Row:
    user_id = st.session_state.get(auth_service.SESSION_USER_ID_KEY)
    user = auth_service.get_current_user(user_id)
    if user is None or user["role"] not in roles:
        st.error("Bạn không có quyền truy cập Quiz Battle.")
        st.stop()
    return user


def _handle(action) -> Any:
    try:
        result = action()
        return True if result is None else result
    except sqlite3.IntegrityError:
        st.error("Không thể lưu do dữ liệu đã tồn tại hoặc đang được sử dụng.")
    except (LookupError, PermissionError, ValueError) as error:
        st.error(str(error))
    return None


def _datetime_utc(day: date, clock: time) -> str:
    value = datetime.combine(day, clock).replace(tzinfo=timezone.utc)
    return value.isoformat(timespec="seconds").replace("+00:00", "Z")


def _quiz_window_state(quiz: dict[str, Any]) -> str:
    now = datetime.now(timezone.utc)
    starts_at = datetime.fromisoformat(quiz["starts_at"].replace("Z", "+00:00"))
    closes_at = datetime.fromisoformat(quiz["closes_at"].replace("Z", "+00:00"))
    if now < starts_at:
        return "upcoming"
    if now >= closes_at:
        return "ended"
    return "open"


def _render_teacher_create(
    teacher_id: int, activity_organizer: bool = False
) -> None:
    classes = [] if activity_organizer else [
        row
        for row in quiz_service.list_teacher_classes(teacher_id)
        if row["status"] == "open"
    ]
    events = (
        [
            row
            for row in quest_service.list_events(teacher_id)
            if row["status"] == "open" and row["can_manage_quests"]
        ]
        if activity_organizer
        else []
    )
    st.subheader("Tạo Quiz Battle hoặc trò chơi học tập")
    if not classes and not events:
        st.info(
            "Cần có lớp đang mở để giao trò chơi."
            if not activity_organizer
            else "Bạn cần sự kiện đang mở được cấp quyền quản lý trò chơi."
        )
        return
    class_by_id = {int(row["id"]): row for row in classes}
    event_by_id = {int(row["id"]): row for row in events}
    event_id = None
    selected_event = None
    if activity_organizer:
        event_id = st.selectbox(
            "Sự kiện",
            options=list(event_by_id),
            format_func=lambda value: (
                f"{event_by_id[value]['title']} · "
                f"{event_by_id[value]['participant_count']} người tham gia"
            ),
            key="quiz_battle_create_event_id",
        )
        selected_event = event_by_id[event_id]
    now = datetime.now(timezone.utc)
    start_default = now + timedelta(minutes=5)
    close_default = now + timedelta(days=7)
    game_type = st.selectbox(
        "Loại trò chơi",
        options=list(_GAME_TYPE_LABELS),
        format_func=lambda value: _GAME_TYPE_LABELS[value],
        key="quiz_battle_create_game_type",
    )
    game_difficulty = "medium"
    question_difficulty = "all"
    if game_type == "quiz_battle":
        question_difficulty = st.selectbox(
            "Độ khó câu hỏi",
            options=list(_QUESTION_DIFFICULTY_LABELS),
            format_func=lambda value: _QUESTION_DIFFICULTY_LABELS[value],
            key="quiz_battle_create_question_difficulty",
        )
    else:
        game_difficulty = st.selectbox(
            "Độ khó",
            options=list(_GAME_DIFFICULTY_LABELS),
            index=1,
            format_func=lambda value: _GAME_DIFFICULTY_LABELS[value],
            help="Chỉ dùng câu hỏi có cùng độ khó đã lưu trong bộ câu hỏi.",
            key="quiz_battle_create_game_difficulty",
        )
    with st.form("quiz_battle_create_form"):
        title = st.text_input("Tên trò chơi hoặc bài kiểm tra", max_chars=120)
        description = st.text_area("Mô tả", max_chars=3000)
        class_ids = (
            []
            if activity_organizer
            else st.multiselect(
                "Lớp tham gia",
                options=list(class_by_id),
                format_func=lambda value: (
                    f"{class_by_id[value]['name']} · "
                    f"{class_by_id[value]['class_code'] or 'Chưa có mã'}"
                ),
            )
        )
        st.caption("Thời gian mở và đóng bên dưới được nhập theo UTC.")
        if game_type == "quiz_battle":
            mode = "arena"
            delivery_mode = st.selectbox(
                "Hình thức",
                list(_DELIVERY_LABELS),
                format_func=lambda value: _DELIVERY_LABELS[value],
            )
            feedback_mode = st.selectbox(
                "Thời điểm xem lời giải",
                list(_FEEDBACK_LABELS),
                format_func=lambda value: _FEEDBACK_LABELS[value],
            )
        else:
            mode = "arena"
            delivery_mode = "assignment"
            feedback_mode = "immediate"
            st.caption(
                "Game học tập dùng chế độ cá nhân và một đồng hồ chung cho toàn lượt."
            )
        left, right = st.columns(2)
        starts_on = left.date_input("Ngày bắt đầu", value=start_default.date())
        starts_time = right.time_input(
            "Giờ bắt đầu", value=start_default.time().replace(microsecond=0)
        )
        left, right = st.columns(2)
        closes_on = left.date_input("Ngày kết thúc", value=close_default.date())
        closes_time = right.time_input(
            "Giờ kết thúc", value=close_default.time().replace(microsecond=0)
        )
        first, second = st.columns(2)
        duration_seconds = first.number_input(
            "Thời lượng (giây)", min_value=30, max_value=14400, value=600, step=30
        )
        question_count = second.number_input(
            "Số câu hỏi", min_value=1, max_value=100, value=5, step=1
        )
        if game_type == "quiz_battle":
            seconds_per_question = st.number_input(
                "Giây mỗi câu (0 = dùng đồng hồ chung)",
                min_value=0,
                max_value=600,
                value=30,
                step=5,
            )
        else:
            seconds_per_question = 0
            st.caption(
                "Mỗi trò chơi có một đồng hồ chung. Dungeon Challenge có ba sinh lực; "
                "Memory Match tính điểm theo độ chính xác và tốc độ."
            )
        xp_col, gp_col = st.columns(2)
        xp_reward = xp_col.number_input(
            "XP tối đa",
            min_value=0,
            max_value=10000,
            value=(
                100
                if selected_event is None or selected_event["can_grant_rewards"]
                else 0
            ),
            step=10,
            disabled=selected_event is not None
            and not selected_event["can_grant_rewards"],
        )
        gp_reward = gp_col.number_input(
            "GP tối đa",
            min_value=0,
            max_value=10000,
            value=(
                20
                if selected_event is None or selected_event["can_grant_rewards"]
                else 0
            ),
            step=5,
            disabled=selected_event is not None
            and not selected_event["can_grant_rewards"],
        )
        if selected_event is not None and not selected_event["can_grant_rewards"]:
            st.caption("Sự kiện chưa cấp quyền thưởng XP/GP; trò chơi sẽ không thưởng.")
        max_attempts = st.number_input(
            "Số lượt tối đa mỗi sinh viên",
            min_value=1,
            max_value=10,
            value=1,
            step=1,
        )
        submitted = st.form_submit_button(
            "Tạo bản nháp", type="primary", icon=":material/add:"
        )

    if submitted:
        quiz_id = _handle(
            lambda: quiz_service.create_quiz(
                teacher_id=teacher_id,
                title=title,
                description=description,
                class_ids=class_ids,
                mode=mode,
                delivery_mode=delivery_mode,
                starts_at=_datetime_utc(starts_on, starts_time),
                closes_at=_datetime_utc(closes_on, closes_time),
                duration_seconds=int(duration_seconds),
                question_count=int(question_count),
                seconds_per_question=int(
                    seconds_per_question if game_type == "quiz_battle" else 0
                ),
                feedback_mode=feedback_mode,
                xp_reward=int(xp_reward),
                gp_reward=int(gp_reward),
                max_attempts=int(max_attempts),
                game_type=game_type,
                game_difficulty=game_difficulty,
                event_id=event_id,
                question_difficulty=question_difficulty,
            )
        )
        if quiz_id is not None:
            st.session_state["quiz_battle_teacher_notice"] = (
                f"Đã tạo bản nháp {_GAME_TYPE_LABELS[game_type]}. Mã: "
                f"{next(row['join_code'] for row in quiz_service.list_teacher_quizzes(teacher_id) if int(row['id']) == quiz_id)}"
            )
            st.rerun()


def _render_question_form(teacher_id: int, quiz: sqlite3.Row) -> None:
    quiz_id = int(quiz["id"])
    questions = quiz_service.list_teacher_questions(teacher_id, quiz_id)
    saved_count = len(questions)
    st.subheader("Bộ câu hỏi")
    st.caption(
        f"Đã lưu {saved_count} câu · cần tối thiểu {quiz['question_count']} câu để mở trận."
    )
    if quiz["status"] != "draft":
        for question in questions:
            with st.container(border=True):
                st.markdown(f"**{question['position']}. {question['prompt']}**")
                st.caption(
                    f"{_QUESTION_LABELS[question['question_type']]} · "
                    f"{question['points']} điểm · "
                    f"{_difficulty_label(question['difficulty'])}"
                )
        return

    render_mobile_tab_hint()
    single_tab, bulk_tab = st.tabs(
        ["Nhập từng câu", "Nhập câu hỏi hàng loạt"]
    )
    with single_tab:
        _render_single_question_form(teacher_id, quiz_id)
    with bulk_tab:
        _render_bulk_question_import(teacher_id, quiz_id)


def _difficulty_label(value: str) -> str:
    return {"easy": "Dễ", "medium": "Trung bình", "hard": "Khó"}.get(
        value, value
    )


def _bulk_error_label(message: str) -> str:
    return _BULK_ERROR_MESSAGES.get(message, message)


def _render_single_question_form(teacher_id: int, quiz_id: int) -> None:
    question_type = st.selectbox(
        "Loại câu hỏi",
        list(_QUESTION_LABELS),
        format_func=lambda value: _QUESTION_LABELS[value],
        key=f"quiz_question_type_{quiz_id}",
    )
    with st.form(f"quiz_question_form_{quiz_id}"):
        prompt = st.text_area("Nội dung câu hỏi", max_chars=2000)
        choices = ""
        correct_answer = ""
        if question_type in {"single", "multiple"}:
            choices = st.text_area(
                "Các lựa chọn (mỗi dòng: mã | nội dung)",
                placeholder="A | Lựa chọn thứ nhất\nB | Lựa chọn thứ hai",
                max_chars=5000,
            )
            correct_answer = st.text_input(
                "Mã đáp án đúng (nhiều đáp án cách nhau bằng dấu phẩy)",
                max_chars=100,
            )
        elif question_type == "matching":
            choices = st.text_area(
                "Các cặp (mỗi dòng: vế trái | vế phải)",
                placeholder="Mặt trời | Ngôi sao\nTrái đất | Hành tinh",
                max_chars=5000,
            )
            st.caption("Hệ thống lưu các cặp theo thứ tự nhập và sẽ xáo trộn vế phải khi chơi.")
        elif question_type == "true_false":
            correct_answer = st.selectbox(
                "Đáp án đúng", ["true", "false"], format_func=lambda value: "Đúng" if value == "true" else "Sai"
            )
        explanation = st.text_area("Lời giải thích", max_chars=2000)
        points = st.number_input("Điểm câu hỏi", min_value=1, max_value=1000, value=10)
        difficulty = st.selectbox(
            "Độ khó",
            ["easy", "medium", "hard"],
            format_func=_difficulty_label,
        )
        add_question = st.form_submit_button(
            "Lưu câu hỏi", icon=":material/save:"
        )
    if add_question:
        result = _handle(
            lambda: quiz_service.add_question(
                teacher_id,
                quiz_id,
                prompt,
                question_type,
                choices,
                correct_answer,
                explanation,
                int(points),
                difficulty,
            )
        )
        if result is not None:
            st.session_state["quiz_battle_teacher_notice"] = "Đã thêm câu hỏi."
            st.rerun()


def _bulk_question_errors(rows: list[dict[str, Any]]) -> list[list[str]]:
    number_counts: dict[int, int] = {}
    number_values: list[int | None] = []
    for index, row in enumerate(rows):
        try:
            number = int(row["question_number"])
            number_values.append(number)
            number_counts[number] = number_counts.get(number, 0) + 1
        except (TypeError, ValueError):
            number_values.append(None)

    errors_by_row = []
    for index, row in enumerate(rows):
        errors = quiz_bulk_import.validate_import_question(row)
        number = number_values[index]
        if number is None or number <= 0:
            errors.append("Số câu phải là số nguyên lớn hơn 0.")
        elif number_counts[number] > 1:
            errors.append(f"Số câu {number} bị trùng trong danh sách.")
        errors_by_row.append(list(dict.fromkeys(errors)))
    return errors_by_row


def _render_bulk_question_import(teacher_id: int, quiz_id: int) -> None:
    st.markdown(
        "Dán tối đa 100 câu theo mẫu. Mỗi câu bắt đầu bằng `CÂU [số]:`; "
        "câu hỏi chỉ được lưu sau khi giáo viên xác nhận."
    )
    st.caption(
        "Câu trắc nghiệm dùng A. lựa chọn và ĐÁP ÁN: A hoặc A,C. "
        "Câu Đúng/Sai khai báo LOẠI: Đúng/Sai. "
        "Câu nối cặp khai báo LOẠI: Nối cặp, thêm NỐI CẶP: rồi nhập "
        "mỗi cặp theo dạng `vế trái | vế phải`; không cần điền ĐÁP ÁN."
    )
    template_path = (
        Path(__file__).resolve().parents[2]
        / "assets"
        / "quiz_battle_bulk_template.txt"
    )
    st.download_button(
        "Tải file mẫu",
        data=template_path.read_text(encoding="utf-8"),
        file_name="eduquest_quiz_battle_mau.txt",
        mime="text/plain",
        key=f"quiz_bulk_template_{quiz_id}",
        icon=":material/download:",
    )

    with st.form(f"quiz_bulk_parse_form_{quiz_id}"):
        bulk_text = st.text_area(
            "Danh sách câu hỏi",
            key=f"quiz_bulk_text_{quiz_id}",
            height=360,
            placeholder="CÂU 1: Nội dung câu hỏi?\nA. Lựa chọn thứ nhất\nB. Lựa chọn thứ hai\nĐÁP ÁN: A",
        )
        analyze = st.form_submit_button(
            "Phân tích danh sách câu hỏi",
            icon=":material/playlist_add_check:",
        )
    state_key = f"quiz_bulk_import_state_{quiz_id}"
    if analyze:
        parsed = _handle(lambda: quiz_bulk_import.parse_bulk_questions(bulk_text))
        if isinstance(parsed, list):
            st.session_state[state_key] = {
                "rows": parsed,
                "batch_token": uuid.uuid4().hex,
                "batch_payload_hash": None,
                "preview": False,
                "saved_count": 0,
            }
    state = st.session_state.get(state_key)
    if not state:
        return
    rows = state["rows"]
    if state["saved_count"]:
        st.success(f"Đã lưu {state['saved_count']} câu hỏi hợp lệ vào bộ đề.")
    if not rows:
        return

    errors_by_row = _bulk_question_errors(rows)
    valid_count = sum(not errors for errors in errors_by_row)
    st.caption(
        f"Tổng {len(rows)} câu · {valid_count} hợp lệ · "
        f"{len(rows) - valid_count} chưa hợp lệ."
    )
    if not state["preview"]:
        for row, errors in zip(rows, errors_by_row):
            if errors:
                localized = [_bulk_error_label(error) for error in errors]
                st.error(
                    f"Câu {row['question_number']}: {'; '.join(localized)}"
                )
        if st.button(
            "Xem trước",
            key=f"quiz_bulk_preview_{quiz_id}",
            icon=":material/preview:",
        ):
            state["preview"] = True
            st.rerun()
        return

    deleted_ids: set[str] = set()
    for row in rows:
        item_id = row["item_id"]
        with st.container(border=True):
            st.markdown(f"**Câu {row['question_number']} · xem trước và chỉnh sửa**")
            number_key = f"quiz_bulk_number_{quiz_id}_{item_id}"
            st.session_state.setdefault(
                number_key, str(row["question_number"])
            )
            number_text = st.text_input(
                "Số câu",
                key=number_key,
            )
            try:
                row["question_number"] = int(number_text)
            except ValueError:
                row["question_number"] = number_text

            type_options = list(_QUESTION_LABELS)
            current_type = row["question_type"]
            if current_type not in type_options:
                type_options.append(current_type)
            type_key = f"quiz_bulk_type_{quiz_id}_{item_id}"
            st.session_state.setdefault(type_key, current_type)
            row["question_type"] = st.selectbox(
                "Loại câu hỏi",
                type_options,
                format_func=lambda value: _QUESTION_LABELS.get(
                    value, f"Không hợp lệ: {value}"
                ),
                key=type_key,
            )
            prompt_key = f"quiz_bulk_prompt_{quiz_id}_{item_id}"
            st.session_state.setdefault(prompt_key, row["prompt"])
            row["prompt"] = st.text_area(
                "Nội dung câu hỏi",
                max_chars=2000,
                key=prompt_key,
            )
            if row["question_type"] in {"single", "multiple", "matching"}:
                choices_label = (
                    "Các cặp (mỗi dòng: vế trái | vế phải)"
                    if row["question_type"] == "matching"
                    else "Các lựa chọn (mỗi dòng: mã | nội dung)"
                )
                choices_key = f"quiz_bulk_choices_{quiz_id}_{item_id}"
                st.session_state.setdefault(choices_key, row["choices_text"])
                row["choices_text"] = st.text_area(
                    choices_label,
                    max_chars=5000,
                    key=choices_key,
                )
            if row["question_type"] == "matching":
                row["correct_text"] = ""
                st.caption("Nối cặp được chấm theo đúng các cặp khai báo.")
            else:
                answer_key = f"quiz_bulk_answer_{quiz_id}_{item_id}"
                st.session_state.setdefault(answer_key, row["correct_text"])
                row["correct_text"] = st.text_input(
                    "Đáp án đúng (mã đáp án, cách nhau bằng dấu phẩy nếu có nhiều)",
                    max_chars=100,
                    key=answer_key,
                )
            explanation_key = f"quiz_bulk_explanation_{quiz_id}_{item_id}"
            st.session_state.setdefault(explanation_key, row["explanation"])
            row["explanation"] = st.text_area(
                "Lời giải thích",
                max_chars=2000,
                key=explanation_key,
            )
            points_key = f"quiz_bulk_points_{quiz_id}_{item_id}"
            st.session_state.setdefault(points_key, str(row["points"]))
            points_text = st.text_input(
                "Điểm",
                key=points_key,
            )
            row["points"] = (
                int(points_text)
                if points_text.strip().isdigit()
                else points_text
            )
            difficulty_options = ["easy", "medium", "hard"]
            current_difficulty = row["difficulty"]
            if current_difficulty not in difficulty_options:
                difficulty_options.append(current_difficulty)
            difficulty_key = f"quiz_bulk_difficulty_{quiz_id}_{item_id}"
            st.session_state.setdefault(difficulty_key, current_difficulty)
            row["difficulty"] = st.selectbox(
                "Độ khó",
                difficulty_options,
                format_func=lambda value: (
                    _difficulty_label(value)
                    if value in {"easy", "medium", "hard"}
                    else f"Không hợp lệ: {value}"
                ),
                key=difficulty_key,
            )
            if st.button(
                "Xóa câu này",
                key=f"quiz_bulk_delete_{quiz_id}_{item_id}",
                icon=":material/delete:",
            ):
                deleted_ids.add(item_id)
            current_errors = quiz_bulk_import.validate_import_question(row)
            if current_errors:
                localized = [
                    _bulk_error_label(error) for error in current_errors
                ]
                st.error(
                    f"Câu {row['question_number']}: {'; '.join(localized)}"
                )

    if deleted_ids:
        state["rows"] = [
            row for row in rows if row["item_id"] not in deleted_ids
        ]
        st.rerun()

    errors_by_row = _bulk_question_errors(rows)
    for row, errors in zip(rows, errors_by_row):
        question_errors = quiz_bulk_import.validate_import_question(row)
        number_errors = [
            error for error in errors if error not in question_errors
        ]
        if number_errors:
            localized = [_bulk_error_label(error) for error in number_errors]
            st.error(
                f"Câu {row['question_number']}: {'; '.join(localized)}"
            )
    valid_rows = [
        row
        for row, errors in zip(rows, errors_by_row)
        if not errors
    ]
    valid_questions = [
        {
            "prompt": row["prompt"],
            "question_type": row["question_type"],
            "choices_text": row["choices_text"],
            "correct_text": row["correct_text"],
            "explanation": row["explanation"],
            "points": row["points"],
            "difficulty": row["difficulty"],
        }
        for row in valid_rows
    ]
    payload_hash = hashlib.sha256(
        json.dumps(valid_questions, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()
    if state["batch_payload_hash"] != payload_hash:
        state["batch_token"] = uuid.uuid4().hex
        state["batch_payload_hash"] = payload_hash
    st.caption(
        f"Số câu hợp lệ: {len(valid_rows)} · "
        f"Chưa hợp lệ: {len(rows) - len(valid_rows)}"
    )
    if st.button(
        "Lưu tất cả câu hỏi",
        type="primary",
        disabled=not valid_questions,
        key=f"quiz_bulk_save_{quiz_id}",
        icon=":material/save:",
    ):
        saved = _handle(
            lambda: quiz_service.add_questions(
                teacher_id,
                quiz_id,
                valid_questions,
                state["batch_token"],
            )
        )
        if isinstance(saved, list):
            state["saved_count"] += len(saved)
            saved_item_ids = {row["item_id"] for row in valid_rows}
            state["rows"] = [
                row for row in rows if row["item_id"] not in saved_item_ids
            ]
            st.rerun()


def _render_manual_teams(teacher_id: int, quiz: sqlite3.Row) -> None:
    if (
        quiz["status"] != "draft"
        or quiz["mode"] != "team"
        or quiz["team_assignment"] != "manual"
    ):
        return
    quiz_id = int(quiz["id"])
    students = quiz_service.list_quiz_students(teacher_id, quiz_id)
    if not students:
        st.info("Lớp chưa có sinh viên hoạt động để phân đội.")
        return
    options = {int(row["id"]): row["full_name"] for row in students}
    st.subheader("Phân đội")
    st.caption("Mỗi sinh viên phải được xếp vào đúng một đội trước khi mở trận.")
    team_members: list[list[int]] = []
    with st.form(f"quiz_teams_form_{quiz_id}"):
        for index in range(int(quiz["team_count"])):
            selected = st.multiselect(
                f"Đội {index + 1}",
                options=list(options),
                format_func=lambda value: options[value],
                key=f"quiz_team_{quiz_id}_{index}",
            )
            team_members.append(selected)
        save_teams = st.form_submit_button("Lưu cách chia đội")
    if save_teams:
        result = _handle(
            lambda: quiz_service.assign_manual_teams(
                teacher_id,
                quiz_id,
                [
                    {"name": f"Đội {index + 1}", "member_ids": member_ids}
                    for index, member_ids in enumerate(team_members)
                ],
            )
        )
        if result is not None:
            st.success("Đã lưu đội. Có thể mở trận khi bộ câu hỏi đã sẵn sàng.")


def _render_teacher_results(teacher_id: int, quizzes: list[sqlite3.Row]) -> None:
    st.subheader("Kết quả và tiến độ")
    if not quizzes:
        st.info("Chưa có Quiz Battle.")
        return
    quiz_by_id = {int(row["id"]): row for row in quizzes}
    selected_id = st.selectbox(
        "Chọn trận đấu để xem kết quả",
        options=list(quiz_by_id),
        format_func=lambda value: (
            f"{quiz_by_id[value]['title']} · "
            f"{_QUIZ_STATUS_LABELS[quiz_by_id[value]['status']]}"
        ),
        key="quiz_teacher_results_selection",
    )
    quiz = quiz_by_id[selected_id]
    results = quiz_service.list_teacher_results(teacher_id, selected_id)
    if results:
        st.dataframe(
            [
                {
                    "Sinh viên": row["full_name"],
                    "Đội": row["team_name"] or "—",
                    "Trạng thái": {
                        "active": "Đang làm",
                        "submitted": "Đã nộp",
                        "expired": "Hết giờ",
                    }[row["status"]],
                    "Điểm": f"{row['score']} / {row['max_score']}",
                    "Câu đúng": row["correct_count"],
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
            alt="Tiến độ, điểm số và phần thưởng của sinh viên trong trận đấu",
            hide_index=True,
        )
    else:
        st.info("Chưa có sinh viên tham gia trận đấu này.")

    st.markdown("**Thống kê theo câu hỏi**")
    stats = quiz_service.list_teacher_question_stats(teacher_id, selected_id)
    if stats:
        st.dataframe(
            [
                {
                    "Câu hỏi": row["prompt"],
                    "Lượt trả lời": row["answer_count"],
                    "Đúng": row["correct_count"],
                    "Sai / hết giờ": row["incorrect_count"],
                }
                for row in stats
            ],
            alt="Số câu trả lời đúng và sai cho từng câu hỏi",
            hide_index=True,
        )
    if quiz["mode"] == "team":
        board = quiz_service.list_leaderboard(teacher_id, selected_id)
        if board:
            st.markdown("**Bảng xếp hạng đội**")
            character_ui.render_quiz_leaderboard_characters(
                teacher_id, selected_id, board, team_mode=True
            )
            st.dataframe(
                [
                    {
                        "Hạng": row["rank"],
                        "Đội": row["name"],
                        "Điểm": row["score"],
                        "Lượt hoàn thành": row["completed_attempts"],
                        "Thành viên": row["members"],
                    }
                    for row in board
                ],
                alt="Thứ hạng và điểm số của các đội trong Quiz Battle",
                hide_index=True,
            )
    else:
        board = quiz_service.list_leaderboard(teacher_id, selected_id)
        if board:
            st.markdown("**Bảng xếp hạng cá nhân**")
            character_ui.render_quiz_leaderboard_characters(
                teacher_id, selected_id, board, team_mode=False
            )
            st.dataframe(
                [
                    {
                        "Hạng": row["rank"],
                        "Sinh viên": row["name"],
                        "Điểm": row["score"],
                        "Thời gian (giây)": f"{row['elapsed_ms'] / 1000:.1f}",
                    }
                    for row in board
                ],
                alt="Thứ hạng, nhân vật và điểm số cá nhân trong Quiz Battle",
                hide_index=True,
            )


def _render_teacher(
    teacher_id: int, activity_organizer: bool = False
) -> None:
    quizzes = quiz_service.list_teacher_quizzes(teacher_id)
    notice = st.session_state.pop("quiz_battle_teacher_notice", None)
    if notice:
        st.success(notice)
    render_mobile_tab_hint()
    create_tab, manage_tab, results_tab = st.tabs(
        ["Tạo trận", "Bộ câu hỏi và vận hành", "Kết quả"]
    )
    with create_tab:
        _render_teacher_create(teacher_id, activity_organizer)
    with manage_tab:
        if not quizzes:
            st.info("Tạo bản nháp đầu tiên để bắt đầu.")
        else:
            quiz_by_id = {int(row["id"]): row for row in quizzes}
            selected_id = st.selectbox(
                "Chọn bài học hoặc trò chơi",
                options=list(quiz_by_id),
                format_func=lambda value: (
                    f"{quiz_by_id[value]['title']} · "
                    f"{_GAME_TYPE_LABELS.get(quiz_by_id[value]['game_type'], 'Game')} · "
                    f"{_QUIZ_STATUS_LABELS[quiz_by_id[value]['status']]}"
                ),
                key="quiz_teacher_manage_selection",
            )
            quiz = quiz_by_id[selected_id]
            difficulty_label = (
                _QUESTION_DIFFICULTY_LABELS.get(
                    quiz["question_difficulty"], "Mọi độ khó"
                )
                if quiz["game_type"] == "quiz_battle"
                else _GAME_DIFFICULTY_LABELS.get(
                    quiz["game_difficulty"], "Trung bình"
                )
            )
            with st.container(border=True):
                st.markdown(f"**Mã phòng:** `{quiz['join_code']}`")
                st.caption(
                    f"{_GAME_TYPE_LABELS.get(quiz['game_type'], 'Game')} · "
                    f"{difficulty_label} · "
                    f"{_MODE_LABELS[quiz['mode']]} · "
                    f"{quiz['class_names'] or 'Lớp đã chọn'} · "
                    f"{quiz['attempt_count']} lượt tham gia"
                )
            _render_question_form(teacher_id, quiz)
            preview = _handle(
                lambda: quiz_service.get_quiz_publish_preview(
                    teacher_id, selected_id
                )
            )
            if preview is not None:
                preview_columns = st.columns(3)
                preview_columns[0].metric(
                    "Câu đã lưu", preview["saved_question_count"]
                )
                preview_columns[1].metric(
                    "Câu đủ điều kiện", preview["eligible_question_count"]
                )
                preview_columns[2].metric(
                    "Câu cần chơi", preview["required_question_count"]
                )
                if quiz["game_type"] == "memory_match":
                    st.caption(
                        f"Bản xem trước: {preview['memory_pair_count']} cặp thẻ "
                        f"từ {preview['selected_question_count']} câu đã chọn. "
                        "Câu Nối cặp tạo thẻ trực tiếp; không cần câu trắc nghiệm."
                    )
                if not preview["questions_ready"]:
                    st.warning(
                        "Bộ câu hỏi chưa đủ số câu đúng độ khó hoặc vượt giới hạn "
                        "30 cặp của Memory Match."
                    )
            _render_manual_teams(teacher_id, quiz)
            if quiz["status"] == "draft":
                if st.button(
                    (
                        "Mở Quiz Battle"
                        if quiz["game_type"] == "quiz_battle"
                        else "Giao trò chơi"
                    ),
                    type="primary",
                    key=f"quiz_publish_{selected_id}",
                    icon=":material/rocket_launch:",
                ):
                    result = _handle(
                        lambda: quiz_service.publish_quiz(teacher_id, selected_id)
                    )
                    if result is not None:
                        st.session_state["quiz_battle_teacher_notice"] = (
                            (
                                "Quiz Battle đã được mở cho sinh viên."
                                if quiz["game_type"] == "quiz_battle"
                                else "Trò chơi đã được giao cho sinh viên."
                            )
                        )
                        st.rerun()
            elif quiz["status"] == "published":
                if st.button(
                    (
                        "Tiếp tục trò chơi"
                        if quiz["is_paused"]
                        else "Tạm dừng trò chơi"
                    ),
                    key=f"quiz_pause_{selected_id}",
                    icon=(
                        ":material/play_arrow:"
                        if quiz["is_paused"]
                        else ":material/pause:"
                    ),
                ):
                    result = _handle(
                        lambda: quiz_service.set_quiz_paused(
                            teacher_id, selected_id, not quiz["is_paused"]
                        )
                    )
                    if result is not None:
                        st.session_state["quiz_battle_teacher_notice"] = (
                            "Đã tiếp tục trò chơi."
                            if quiz["is_paused"]
                            else "Đã tạm dừng trò chơi và đóng băng đồng hồ của lượt đang chạy."
                        )
                        st.rerun()
                if st.button(
                    (
                        "Đóng Quiz Battle"
                        if quiz["game_type"] == "quiz_battle"
                        else "Đóng trò chơi"
                    ),
                    key=f"quiz_close_{selected_id}",
                    icon=":material/lock:",
                ):
                    result = _handle(
                        lambda: quiz_service.set_quiz_status(
                            teacher_id, selected_id, "closed"
                        )
                    )
                    if result is not None:
                        st.session_state["quiz_battle_teacher_notice"] = (
                            "Đã đóng hoạt động và kết thúc các lượt đang hoạt động."
                        )
                        st.rerun()
            else:
                st.caption("Trận đấu hiện không nhận lượt tham gia mới.")
    with results_tab:
        _render_teacher_results(teacher_id, quizzes)


def render_question_options(
    attempt_id: int, question: dict[str, Any]
) -> Any:
    question_type = question["question_type"]
    if question_type in {"single", "true_false"}:
        choices = question["options"]["choices"]
        selected = st.radio(
            "Chọn một đáp án",
            options=[choice["id"] for choice in choices],
            format_func=lambda value: next(
                choice["text"] for choice in choices if choice["id"] == value
            ),
            key=f"quiz_answer_{attempt_id}_{question['id']}",
        )
        return selected
    if question_type == "multiple":
        choices = question["options"]["choices"]
        return st.multiselect(
            "Chọn tất cả đáp án đúng",
            options=[choice["id"] for choice in choices],
            format_func=lambda value: next(
                choice["text"] for choice in choices if choice["id"] == value
            ),
            key=f"quiz_answer_{attempt_id}_{question['id']}",
        )
    left_items = question["options"]["left"]
    right_items = list(question["options"]["right"])
    random.Random(attempt_id + question["id"]).shuffle(right_items)
    right_by_id = {item["id"]: item["text"] for item in right_items}
    mapping: dict[str, str] = {}
    for item in left_items:
        mapping[item["id"]] = st.selectbox(
            item["text"],
            options=[right["id"] for right in right_items],
            format_func=lambda value: right_by_id[value],
            key=f"quiz_match_{attempt_id}_{question['id']}_{item['id']}",
        )
    return mapping


def render_attempt_result(student_id: int, attempt_id: int) -> None:
    result = _handle(lambda: quiz_service.get_attempt_result(student_id, attempt_id))
    if result is None:
        return
    st.subheader("Kết quả trò chơi")
    st.success(
        f"Điểm: {result['score']} / {result['max_score']} · "
        f"{result['correct_count']} câu đúng · "
        f"{result['elapsed_ms'] / 1000:.1f} giây"
    )
    if result["rank"] is not None:
        st.metric(
            "Thứ hạng",
            f"#{result['rank']}" + (f" · {result['team_name']}" if result["team_name"] else ""),
        )
    accuracy_col, speed_col = st.columns(2)
    accuracy_col.metric("Độ chính xác", f"{result['accuracy_rate']:.0%}")
    average_response_ms = result["average_response_ms"]
    speed_col.metric(
        "Tốc độ trả lời trung bình",
        f"{average_response_ms / 1000:.1f} giây"
        if average_response_ms is not None
        else "—",
    )
    xp_col, gp_col = st.columns(2)
    xp_col.metric("XP nhận được", result["xp_awarded"])
    gp_col.metric("GP nhận được", result["gp_awarded"])
    if result["badges"]:
        badge_labels = {
            "perfect": "Hoàn hảo",
            "boss_slayer": "Kẻ diệt Boss",
            "dungeon_cleared": "Chinh phục hầm ngục",
        }
        st.badge(
            " · ".join(badge_labels.get(badge, badge) for badge in result["badges"]),
            icon=":material/military_tech:",
            color="orange",
        )
    if result["memory_moves"] is not None:
        st.metric("Số lượt lật", result["memory_moves"])
    if result["game_type"] == "dungeon_challenge":
        if result["dungeon_won"]:
            st.success("Chiến thắng! Quái vật đã bị đánh bại.")
        elif result["dungeon_failed"]:
            st.error("Hết sinh lực. Hầm ngục đã kết thúc.")
        else:
            st.info("Hết thời gian trước khi hoàn thành hầm ngục.")
        st.progress(
            result["player_health"] / 3,
            text=f"Sinh lực còn {result['player_health']} / 3",
        )
        st.progress(
            result["monster_health"] / max(1, result["question_count"]),
            text=(
                f"Quái vật còn {result['monster_health']} / "
                f"{result['question_count']} máu"
            ),
        )
    if result["boss_health"]:
        st.progress(
            result["boss_current_health"] / result["boss_health"],
            text=(
                f"Máu Boss còn {result['boss_current_health']} / "
                f"{result['boss_health']}"
            ),
        )
        if result["boss_defeated"]:
            st.success("Boss đã bị đánh bại!")
    if result["answers"]:
        with st.expander("Xem đáp án và lời giải"):
            for index, answer in enumerate(result["answers"], 1):
                with st.container(border=True):
                    st.markdown(f"**{index}. {answer['prompt']}**")
                    st.write(
                        f"Bạn chọn: {answer['selected_answer']} · "
                        f"{'Đúng' if answer['is_correct'] else 'Chưa đúng'}"
                    )
                    if answer["correct_answer"]:
                        st.caption(f"Đáp án: {answer['correct_answer']}")
                    if answer["explanation"]:
                        st.write(answer["explanation"])
    if result["leaderboard"]:
        st.markdown("**Bảng xếp hạng**")
        character_ui.render_quiz_leaderboard_characters(
            student_id,
            int(result["quiz_id"]),
            result["leaderboard"],
            team_mode=result["mode"] == "team",
        )
        if result["mode"] == "team":
            st.dataframe(
                [
                    {
                        "Hạng": row["rank"],
                        "Đội": row["name"],
                        "Điểm": row["score"],
                        "Thành viên": row["members"],
                    }
                    for row in result["leaderboard"]
                ],
                alt="Bảng xếp hạng đội của Quiz Battle",
                hide_index=True,
            )
        else:
            st.dataframe(
                [
                    {
                        "Hạng": row["rank"],
                        "Sinh viên": row["name"],
                        "Điểm": row["score"],
                        "Thời gian (giây)": f"{row['elapsed_ms'] / 1000:.1f}",
                    }
                    for row in result["leaderboard"]
                ],
                alt="Bảng xếp hạng cá nhân của Quiz Battle",
                hide_index=True,
            )


@st.fragment(run_every="1s")
def _render_active_attempt(
    student_id: int,
    attempt_id: int,
    character: dict[str, Any],
) -> None:

    view = _handle(lambda: quiz_service.get_attempt_view(student_id, attempt_id))
    if view is None:
        return
    st.subheader(view["title"])
    if view["status"] != "active":
        render_attempt_result(student_id, attempt_id)
        return
    if view.get("is_paused"):
        st.warning(
            "Trò chơi đang tạm dừng. Lượt chơi và thời gian còn lại được giữ nguyên."
        )
        question_index = view.get("question_index")
        question_total = view.get("question_total")
        if isinstance(question_index, int) and isinstance(question_total, int):
            st.progress(
                question_index / max(1, question_total),
                text=f"Đang tạm dừng · câu {question_index} / {question_total}",
            )
        remaining = view.get("question_seconds_remaining")
        if isinstance(remaining, int):
            st.metric("Thời gian còn lại", f"{remaining} giây")
        if view.get("mode") == "boss" and view.get("boss_health"):
            st.progress(
                view["boss_current_health"] / view["boss_health"],
                text=f"Máu Boss: {view['boss_current_health']} / {view['boss_health']}",
            )
        if view.get("game_type") == "dungeon_challenge":
            health = view.get("player_health")
            health_max = view.get("player_health_max")
            monster_health = view.get("monster_health")
            monster_health_max = view.get("monster_health_max")
            if all(
                isinstance(value, int)
                for value in (health, health_max, monster_health, monster_health_max)
            ):
                player_column, monster_column = st.columns(2)
                player_column.progress(
                    health / max(1, health_max),
                    text=f"Sinh lực {health} / {health_max}",
                )
                monster_column.progress(
                    monster_health / max(1, monster_health_max),
                    text=f"Quái vật {monster_health} / {monster_health_max}",
                )
        return
    scene_png = quiz_battle_art.build_scene(character_ui.image_bytes(character))
    st.image(
        scene_png,
        alt="Nhân vật của bạn đối đầu Slime trong đấu trường Quiz Battle",
        width="stretch",
    )
    st.caption(
        f"{_MODE_LABELS[view['mode']]} · Câu "
        f"{view['question_index']} / {view['question_total']}"
    )
    if view["mode"] == "boss" and view["boss_health"]:
        st.progress(
            view["boss_current_health"] / view["boss_health"],
            text=f"Máu Boss: {view['boss_current_health']} / {view['boss_health']}",
        )
    if view["mode"] == "team":
        team_board = _handle(
            lambda: quiz_service.list_leaderboard(student_id, view["quiz_id"])
        )
        if team_board:
            st.markdown("**Bảng điểm đội · cập nhật theo câu trả lời**")
            st.dataframe(
                [
                    {
                        "Hạng": row["rank"],
                        "Đội": row["name"],
                        "Điểm hiện tại": row["score"],
                        "Lượt hoàn thành": row["completed_attempts"],
                    }
                    for row in team_board
                ],
                alt="Điểm hiện tại của từng đội, bao gồm cả lượt chơi đang diễn ra",
                hide_index=True,
            )
    st.progress(
        view["question_index"] / max(1, view["question_total"]),
        text="Tiến độ câu hỏi",
    )
    st.metric(
        "Thời gian còn lại",
        f"{view['question_seconds_remaining']} giây",
    )
    if view.get("last_feedback"):
        feedback = view["last_feedback"]
        if feedback["is_correct"]:
            st.success(
                f"Câu trước chính xác · +{feedback['points_awarded']} điểm"
            )
        else:
            st.warning("Câu trước chưa chính xác.")
        if feedback["explanation"]:
            st.caption(feedback["explanation"])
    question = view["question"]
    with st.form(f"quiz_answer_form_{attempt_id}_{question['id']}"):
        st.markdown(f"### {question['prompt']}")
        answer = render_question_options(attempt_id, question)
        submitted = st.form_submit_button(
            "Nộp câu trả lời",
            type="primary",
            icon=":material/send:",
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


def _render_student(student_id: int) -> None:
    quizzes = [
        quiz
        for quiz in quiz_service.list_student_quizzes(student_id)
        if quiz["game_type"] == "quiz_battle"
    ]
    st.subheader("Quest board · Quiz Battle")
    character = character = character_ui.render_student_summary(student_id, compact=True)
    with st.form("quiz_room_code_form"):
        room_code = st.text_input(
            "Mã phòng",
            max_chars=16,
            help="Nhập mã do giáo viên cung cấp để tìm trận được giao cho lớp của bạn.",
        )
        find_room = st.form_submit_button(
            "Tìm trận", icon=":material/search:"
        )
    if find_room:
        match = _handle(lambda: quiz_service.find_quiz_by_code(student_id, room_code))
        if match is not None:
            st.session_state["quiz_battle_student_selected_id"] = int(match["id"])
            st.rerun()
    if not quizzes:
        st.info("Chưa có trận đấu nào được giao cho lớp bạn.")
        return
    quiz_by_id = {int(row["id"]): row for row in quizzes}
    selected_quiz = st.session_state.get("quiz_battle_student_selected_id")
    if selected_quiz is not None and selected_quiz not in quiz_by_id:
        del st.session_state["quiz_battle_student_selected_id"]
    selected_id = st.selectbox(
        "Chọn trận đấu",
        options=list(quiz_by_id),
        format_func=lambda value: (
            f"{quiz_by_id[value]['title']} · "
            f"{_MODE_LABELS[quiz_by_id[value]['mode']]}"
        ),
        key="quiz_battle_student_selected_id",
    )
    quiz = quiz_by_id[selected_id]
    with st.container(border=True):
        st.markdown(f"### {quiz['title']}")
        st.write(quiz["description"] or "Giáo viên chưa thêm mô tả.")
        st.caption(
            f"{_MODE_LABELS[quiz['mode']]} · "
            f"{'Trực tiếp' if quiz['delivery_mode'] == 'live' else 'Bài kiểm tra'} · "
            f"{quiz['question_count']} câu"
        )
        st.caption(
            f"Mở: {quiz['starts_at']} · Đóng: {quiz['closes_at']} · "
            f"Thưởng tối đa: {quiz['xp_reward']} XP / {quiz['gp_reward']} GP"
        )
        if quiz["join_code"]:
            st.caption(f"Mã phòng: `{quiz['join_code']}`")
    active_attempt_id = quiz_service.get_active_attempt(student_id, selected_id)
    remembered_attempt = st.session_state.get("quiz_battle_attempt")
    if quiz["is_paused"]:
        if active_attempt_id is not None:
            _render_active_attempt(student_id, active_attempt_id, character)
        else:
            st.warning(
                "Trò chơi đang tạm dừng. Lượt đang chơi được giữ nguyên và sẽ tiếp tục khi giáo viên mở lại."
            )
    elif (
        active_attempt_id is None
        and remembered_attempt
        and remembered_attempt["quiz_id"] == selected_id
    ):
        render_attempt_result(student_id, int(remembered_attempt["attempt_id"]))
        if (
            quiz["status"] == "published"
            and _quiz_window_state(quiz) == "open"
            and int(quiz["attempt_count"]) < int(quiz["max_attempts"])
            and st.button(
                "Bắt đầu lượt tiếp theo",
                type="primary",
                icon=":material/replay:",
                key=f"quiz_replay_{selected_id}",
            )
        ):
            attempt_id = _handle(
                lambda: quiz_service.start_attempt(student_id, selected_id)
            )
            if attempt_id is not None:
                st.session_state["quiz_battle_attempt"] = {
                    "quiz_id": selected_id,
                    "attempt_id": attempt_id,
                }
                st.rerun()
    elif active_attempt_id is not None:
        _render_active_attempt(student_id, active_attempt_id, character)
    elif quiz["status"] != "published":
        st.info("Trận đấu đã đóng và hiện không nhận lượt tham gia mới.")
    elif _quiz_window_state(quiz) == "upcoming":
        st.info("Trận đấu chưa mở. Hãy quay lại trong khung thời gian tham gia.")
    elif _quiz_window_state(quiz) == "ended":
        st.info("Thời hạn tham gia trận đấu đã kết thúc.")
    elif int(quiz["attempt_count"]) >= int(quiz["max_attempts"]):
        st.info("Bạn đã sử dụng hết số lượt làm bài.")
    else:
        if st.button(
            "Bắt đầu Quiz Battle",
            type="primary",
            icon=":material/sports_esports:",
            key=f"quiz_start_{selected_id}",
        ):
            attempt_id = _handle(
                lambda: quiz_service.start_attempt(student_id, selected_id)
            )
            if attempt_id is not None:
                st.session_state["quiz_battle_attempt"] = {
                    "quiz_id": selected_id,
                    "attempt_id": attempt_id,
                }
                st.rerun()

    st.subheader("Lịch sử tham gia")
    attempts = [
        row for row in quiz_service.list_student_attempts(student_id)
        if int(row["quiz_id"]) == selected_id
    ]
    if attempts:
        st.dataframe(
            [
                {
                    "Trạng thái": {
                        "active": "Đang làm",
                        "submitted": "Đã nộp",
                        "expired": "Hết giờ",
                    }[row["status"]],
                    "Điểm": (
                        f"{row['score']} / {row['max_score']}"
                        if row["status"] != "active"
                        else "—"
                    ),
                    "XP": row["xp_awarded"],
                    "GP": row["gp_awarded"],
                    "Huy hiệu": row["badge_count"],
                    "Bắt đầu": row["started_at"],
                }
                for row in attempts
            ],
            alt="Lịch sử các lượt tham gia Quiz Battle của bạn",
            hide_index=True,
        )

    with st.form(f"quiz_report_form_{selected_id}"):
        report_reason = st.text_area(
            "Báo cáo nội dung không phù hợp",
            max_chars=1000,
            help="Chỉ gửi báo cáo khi đề bài có lỗi hoặc nội dung cần kiểm tra.",
        )
        report_submitted = st.form_submit_button(
            "Gửi báo cáo", icon=":material/flag:"
        )
    if report_submitted:
        report_id = _handle(
            lambda: quiz_service.report_content(
                student_id, selected_id, None, report_reason
            )
        )
        if report_id is not None:
            st.success("Đã gửi báo cáo để Administrator xem xét.")


def _render_administrator(administrator_id: int) -> None:
    quizzes = quiz_service.list_admin_quizzes(administrator_id)
    reports = quiz_service.list_content_reports(administrator_id)
    st.subheader("Giám sát trận đấu")
    if quizzes:
        search = st.text_input(
            "Tìm Quiz Battle theo tên hoặc giáo viên",
            type="search",
            key="quiz_admin_search",
        ).casefold().strip()
        visible = [
            row
            for row in quizzes
            if not search
            or search in f"{row['title']} {row['teacher_name']}".casefold()
        ]
        st.dataframe(
            [
                {
                    "Trò chơi": row["title"],
                    "Loại": _GAME_TYPE_LABELS.get(row["game_type"], "Game"),
                    "Người tạo": row["teacher_name"],
                    "Vai trò": (
                        "Activity Organizer"
                        if row["owner_role"] == "activity_organizer"
                        else "Teacher"
                    ),
                    "Chế độ": _MODE_LABELS[row["mode"]],
                    "Trạng thái": _QUIZ_STATUS_LABELS[row["status"]],
                    "Câu hỏi": row["question_count"],
                    "Lượt tham gia": row["attempt_count"],
                    "Điểm trung bình": (
                        f"{row['average_score_rate']:.0%}"
                        if row["average_score_rate"] is not None
                        else "—"
                    ),
                }
                for row in visible
            ],
            alt="Tổng quan Quiz Battle, giáo viên, số lượt tham gia và kết quả",
            hide_index=True,
        )
        quiz_by_id = {int(row["id"]): row for row in quizzes}
        selected_id = st.selectbox(
            "Chọn Quiz Battle để kiểm tra hoặc quản lý",
            options=list(quiz_by_id),
            format_func=lambda value: (
                f"{quiz_by_id[value]['title']} · "
                f"{_QUIZ_STATUS_LABELS[quiz_by_id[value]['status']]}"
            ),
            key="quiz_admin_selected_id",
        )
        selected = quiz_by_id[selected_id]
        questions = quiz_service.list_quiz_questions_for_admin(
            administrator_id, selected_id
        )
        if questions:
            with st.expander("Xem nội dung bộ câu hỏi"):
                for question in questions:
                    st.markdown(
                        f"**{question['position']}. {question['prompt']}**"
                    )
                    st.caption(
                        f"{_QUESTION_LABELS[question['question_type']]} · "
                        f"{question['points']} điểm"
                    )
        if selected["status"] not in {"closed", "moderated"}:
            with st.form(f"quiz_admin_moderate_{selected_id}"):
                moderation_status = st.selectbox(
                    "Trạng thái quản lý",
                    ["closed", "moderated"],
                    format_func=lambda value: (
                        "Đóng trận" if value == "closed" else "Tạm khóa do vi phạm"
                    ),
                )
                moderate = st.form_submit_button(
                    "Cập nhật trạng thái", type="primary"
                )
            if moderate:
                result = _handle(
                    lambda: quiz_service.admin_set_quiz_status(
                        administrator_id, selected_id, moderation_status
                    )
                )
                if result is not None:
                    st.success("Đã cập nhật trạng thái Quiz Battle.")
                    st.rerun()
    else:
        st.info("Chưa có Quiz Battle nào trong hệ thống.")

    st.subheader("Báo cáo nội dung")
    if not reports:
        st.info("Chưa có báo cáo nội dung.")
        return
    report_by_id = {int(row["id"]): row for row in reports}
    open_reports = [
        report for report in reports if report["status"] == "open"
    ]
    st.dataframe(
        [
            {
                "Quiz Battle": row["quiz_title"],
                "Câu hỏi": row["question_prompt"] or "Toàn bộ nội dung",
                "Người báo cáo": row["reporter_name"],
                "Lý do": row["reason"],
                "Trạng thái": row["status"],
                "Thời gian": row["created_at"],
            }
            for row in reports
        ],
        alt="Các báo cáo nội dung Quiz Battle cần được Administrator xử lý",
        hide_index=True,
    )
    if open_reports:
        with st.form("quiz_admin_report_review"):
            report_id = st.selectbox(
                "Chọn báo cáo đang mở",
                options=[int(row["id"]) for row in open_reports],
                format_func=lambda value: (
                    f"{report_by_id[value]['quiz_title']} · "
                    f"{report_by_id[value]['reporter_name']}"
                ),
            )
            action = st.selectbox(
                "Kết quả xem xét",
                ["reviewed", "dismissed", "moderated"],
                format_func=lambda value: {
                    "reviewed": "Đã xem xét",
                    "dismissed": "Bỏ qua",
                    "moderated": "Tạm khóa Quiz Battle",
                }[value],
            )
            review_note = st.text_area("Ghi chú", max_chars=2000)
            review = st.form_submit_button(
                "Lưu kết quả xem xét", type="primary"
            )
        if review:
            result = _handle(
                lambda: quiz_service.review_content_report(
                    administrator_id, report_id, action, review_note
                )
            )
            if result is not None:
                st.success("Đã cập nhật báo cáo.")
                st.rerun()


def render() -> None:
    user = _require_user(
        ("administrator", "teacher", "activity_organizer", "student")
    )
    render_page_banner(
        key="quiz_battle",
        eyebrow="Đấu trường tri thức",
        title="Quiz Battle · Đấu trường kiến thức",
        description=(
            "Trả lời câu hỏi có tính giờ; điểm số và phần thưởng được xác nhận "
            "trực tiếp trong SQLite."
        ),
        image="quiz_battle_arena.png",
        image_alt="Đấu trường pixel-art nơi diễn ra Quiz Battle",
        pixel_art=True,
    )
    if user["role"] == "teacher":
        _render_teacher(int(user["id"]))
    elif user["role"] == "activity_organizer":
        _render_teacher(int(user["id"]), activity_organizer=True)
    elif user["role"] == "student":
        _render_student(int(user["id"]))
    else:
        _render_administrator(int(user["id"]))
