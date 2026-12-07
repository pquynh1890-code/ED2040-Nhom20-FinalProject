from __future__ import annotations

import sqlite3

import streamlit as st

import auth_service
import character_service
import character_ui
import dashboard_service
import kindness_service
from database import count_records, count_users
from pages.modules.visual_components import render_page_banner


def _require_role(role: str) -> sqlite3.Row:
    user_id = st.session_state.get(auth_service.SESSION_USER_ID_KEY)
    user = auth_service.get_current_user(user_id)
    if user is None or user["role"] != role:
        st.error("Bạn không có quyền truy cập trang này.")
        st.stop()
    return user


def render_administrator() -> None:
    user = _require_role("administrator")
    render_page_banner(
        key="administrator_dashboard",
        eyebrow="Trung tâm quản trị",
        title="Bảng điều khiển quản trị",
        description=f"Xin chào, {user['full_name']}. Toàn cảnh hệ thống EDUQUEST.",
        image="admin_tower_pixel.png",
        image_alt="Tháp quản trị EDUQUEST nhìn ra thành phố học tập",
        pixel_art=True,
    )

    users, classes, quests = st.columns(3)
    users.metric("Tài khoản đang hoạt động", count_users(active_only=True), border=True)
    classes.metric("Lớp học", count_records("classes"), border=True)
    quests.metric("Nhiệm vụ", count_records("quests"), border=True)
    st.info("Mở Yêu cầu đăng ký để duyệt hồ sơ hoặc Quản lý tài khoản để phân quyền.")


def render_teacher() -> None:
    user = _require_role("teacher")
    render_page_banner(
        key="teacher_dashboard",
        eyebrow="Không gian giảng dạy",
        title="Không gian giáo viên",
        description=(
            f"Chào mừng, {user['full_name']}. Số liệu chỉ gồm lớp, nhiệm vụ "
            "và trò chơi trong phạm vi bạn quản lý."
        ),
        image="academy_classroom_pixel.png",
        image_alt="Không gian giảng dạy và học tập của giáo viên",
        pixel_art=True,
    )

    stats = dashboard_service.get_teacher_dashboard_stats(int(user["id"]))
    classes, quests, completed_quests, completed_games = st.columns(4)
    classes.metric("Lớp học của tôi", stats["class_count"], border=True)
    quests.metric("Nhiệm vụ đang hoạt động", stats["active_quest_count"], border=True)
    completed_quests.metric(
        "Bài quest đã duyệt", stats["completed_quest_submission_count"], border=True
    )
    completed_games.metric(
        "Lượt game đã kết thúc", stats["completed_game_attempt_count"], border=True
    )
    kindness_stats = kindness_service.get_activity_dashboard_stats(int(user["id"]))
    st.caption("Kindness Journey · trong phạm vi lớp bạn quản lý")
    kindness_columns = st.columns(3)
    kindness_columns[0].metric(
        "Hoạt động cộng đồng", kindness_stats["activity_count"], border=True
    )
    kindness_columns[1].metric(
        "Lượt đăng ký", kindness_stats["registration_count"], border=True
    )
    kindness_columns[2].metric(
        "Đã điểm danh", kindness_stats["attended_participant_count"], border=True
    )
    review_columns = st.columns(3)
    review_columns[0].metric(
        "Đăng ký chờ duyệt", kindness_stats["pending_registration_count"], border=True
    )
    review_columns[1].metric(
        "Minh chứng chờ", kindness_stats["pending_evidence_count"], border=True
    )
    review_columns[2].metric(
        "Người hoàn thành", kindness_stats["completed_participant_count"], border=True
    )
    st.info("Dùng thanh điều hướng để quản lý lớp, nhân vật và hoạt động học tập.")


def render_organizer() -> None:
    user = _require_role("activity_organizer")
    render_page_banner(
        key="organizer_dashboard",
        eyebrow="Trung tâm hoạt động",
        title="Không gian đơn vị tổ chức",
        description=(
            f"Chào mừng, {user['full_name']}. Chỉ số được tính trong các sự kiện "
            "được phân quyền; tham gia nghĩa là đã bắt đầu/nộp quest hoặc bắt đầu game."
        ),
        image="kindness_garden_pixel.png",
        image_alt="Khu vườn cộng đồng pixel-art với lối đi và đèn lồng",
        pixel_art=True,
    )

    stats = dashboard_service.get_organizer_dashboard_stats(int(user["id"]))
    events, registrations, participants, completions = st.columns(4)
    events.metric("Sự kiện được phân quyền", stats["event_count"], border=True)
    registrations.metric("Lượt đăng ký", stats["registration_count"], border=True)
    participants.metric(
        "Người đã tham gia hoạt động", stats["participant_count"], border=True
    )
    completions.metric(
        "Người hoàn thành hoạt động", stats["completed_participant_count"], border=True
    )
    kindness_stats = kindness_service.get_activity_dashboard_stats(int(user["id"]))
    st.caption("Kindness Journey · chỉ trong sự kiện được phân quyền")
    kindness_columns = st.columns(3)
    kindness_columns[0].metric(
        "Hoạt động cộng đồng", kindness_stats["activity_count"], border=True
    )
    kindness_columns[1].metric(
        "Lượt đăng ký", kindness_stats["registration_count"], border=True
    )
    kindness_columns[2].metric(
        "Đã điểm danh", kindness_stats["attended_participant_count"], border=True
    )
    review_columns = st.columns(3)
    review_columns[0].metric(
        "Đăng ký chờ duyệt", kindness_stats["pending_registration_count"], border=True
    )
    review_columns[1].metric(
        "Minh chứng chờ", kindness_stats["pending_evidence_count"], border=True
    )
    review_columns[2].metric(
        "Người hoàn thành", kindness_stats["completed_participant_count"], border=True
    )
    st.info("Khám phá Nhiệm vụ, Game học tập và Knowledge Store trong thanh điều hướng.")


def render_student() -> None:
    user = _require_role("student")
    render_page_banner(
        key="student_dashboard",
        eyebrow="Bản đồ hành trình",
        title="Hành trình học tập",
        description=(
            f"Chào mừng, {user['full_name']}. Mỗi thử thách là một bước tiến mới."
        ),
        image="world_hub_pixel.png",
        image_alt="Bản đồ thế giới học tập EDUQUEST",
        pixel_art=True,
    )

    profile = character_service.get_player_character(int(user["id"]))
    character, metrics = st.columns([1, 2])
    with character:
        character_ui.render_avatar(profile, width=110)
        st.caption(character_ui.player_title(profile["level"]))
    with metrics:
        level, xp, gp, quests = st.columns(4)
        level.metric("Cấp độ", profile["level"], border=True)
        xp.metric("XP", profile["total_xp"], border=True)
        gp.metric("GP", profile["total_gp"], border=True)
        quests.metric("Nhiệm vụ khám phá", count_records("quests"), border=True)
        st.progress(
            (profile["total_xp"] % 100) / 100,
            text=f"{profile['total_xp'] % 100} / 100 XP đến cấp tiếp theo",
        )
    st.info("Mở Nhân vật RPG, Nhiệm vụ và Game học tập để tiếp tục hành trình.")
