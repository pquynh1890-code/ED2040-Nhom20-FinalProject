from __future__ import annotations

import sqlite3

import streamlit as st

import auth_service
import character_service
import character_ui
from database import count_records, count_users, list_teacher_classes


def _require_role(role: str) -> sqlite3.Row:
    user_id = st.session_state.get(auth_service.SESSION_USER_ID_KEY)
    user = auth_service.get_current_user(user_id)
    if user is None or user["role"] != role:
        st.error("Bạn không có quyền truy cập trang này.")
        st.stop()
    return user


def render_administrator() -> None:
    user = _require_role("administrator")
    st.title("Bảng điều khiển quản trị")
    st.caption(f"Xin chào, {user['full_name']}. Toàn cảnh hệ thống EDUQUEST.")

    users, classes, quests = st.columns(3)
    users.metric("Tài khoản đang hoạt động", count_users(active_only=True))
    classes.metric("Lớp học", count_records("classes"))
    quests.metric("Nhiệm vụ", count_records("quests"))
    st.info("Mở Yêu cầu đăng ký để duyệt hồ sơ hoặc Quản lý tài khoản để phân quyền.")


def render_teacher() -> None:
    user = _require_role("teacher")
    st.title("Không gian giáo viên")
    st.caption(f"Chào mừng, {user['full_name']}. Tổ chức lớp học và nhiệm vụ.")

    classes, quests = st.columns(2)
    classes.metric("Lớp học", len(list_teacher_classes(int(user["id"]))))
    quests.metric("Nhiệm vụ", count_records("quests"))
    st.info("Dùng thanh điều hướng để quản lý lớp, nhân vật và hoạt động học tập.")


def render_organizer() -> None:
    user = _require_role("activity_organizer")
    st.title("Không gian đơn vị tổ chức")
    st.caption(f"Chào mừng, {user['full_name']}. Chuẩn bị hoạt động cho cộng đồng.")

    quests, participants = st.columns(2)
    quests.metric("Nhiệm vụ đang có", count_records("quests"))
    participants.metric("Tài khoản đang hoạt động", count_users(active_only=True))
    st.info("Khám phá Nhiệm vụ, Game học tập và Knowledge Store trong thanh điều hướng.")


def render_student() -> None:
    user = _require_role("student")
    st.title("Hành trình học tập")
    st.caption(f"Chào mừng, {user['full_name']}. Mỗi thử thách là một bước tiến mới.")

    profile = character_service.get_player_character(int(user["id"]))
    character, metrics = st.columns([1, 2])
    with character:
        character_ui.render_avatar(profile, width=110)
        st.caption(character_ui.player_title(profile["level"]))
    with metrics:
        level, xp, quests = st.columns(3)
        level.metric("Cấp độ", profile["level"])
        xp.metric("XP", profile["total_xp"])
        quests.metric("Nhiệm vụ khám phá", count_records("quests"))
    st.info("Mở Nhân vật RPG, Nhiệm vụ và Game học tập để tiếp tục hành trình.")
