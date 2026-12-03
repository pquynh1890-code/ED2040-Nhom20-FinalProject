from pathlib import Path

import streamlit as st

import auth_service
from database import initialize_database
from pages.modules import (
    admin,
    auth_pages,
    classes,
    dashboards,
    games,
    home,
    leaderboards,
    knowledge_store,
    quests,
    quiz_battle,
    rpg,
)


ROOT_DIR = Path(__file__).parent

st.set_page_config(
    page_icon="⚔️",
    layout="wide",
    initial_sidebar_state="expanded",
)


def load_styles() -> None:
    css_path = ROOT_DIR / "styles" / "theme.css"
    st.html(f"<style>{css_path.read_text(encoding='utf-8')}</style>")


initialize_database()
load_styles()

stored_user_id = st.session_state.get(auth_service.SESSION_USER_ID_KEY)
current_user = auth_service.get_current_user(stored_user_id)
if stored_user_id is not None and current_user is None:
    del st.session_state[auth_service.SESSION_USER_ID_KEY]
    st.session_state["eduquest_auth_notice"] = (
        "Phiên đăng nhập đã hết hạn hoặc tài khoản đã bị tạm ngưng. Vui lòng đăng nhập lại."
    )

auth_notice = st.session_state.get("eduquest_auth_notice")
if auth_notice:
    st.warning(auth_notice)
    del st.session_state["eduquest_auth_notice"]

with st.sidebar:
    st.markdown("### ⚔️ EDUQUEST")
    if current_user is not None:
        st.markdown(f"**{current_user['full_name']}**")
        st.caption(current_user["email"])
        st.caption(auth_service.ROLE_LABELS[current_user["role"]])
        if st.button("Đăng xuất", icon=":material/logout:", key="eduquest_logout"):
            del st.session_state[auth_service.SESSION_USER_ID_KEY]
            st.rerun()

home_page = st.Page(
    home.render,
    title="Trang chủ" if current_user is not None else "EDUQUEST",
    icon=":material/home:",
    help="Tổng quan hệ thống EDUQUEST và các khu vực học tập.",
    url_path="home",
    default=current_user is None,
)

page_sections = {"EDUQUEST": [home_page]}

if current_user is None:
    page_sections["TÀI KHOẢN"] = [
        st.Page(
            auth_pages.render_login,
            title="Đăng nhập",
            icon=":material/login:",
            help="Đăng nhập bằng email và mật khẩu EDUQUEST.",
            url_path="login",
        ),
        st.Page(
            auth_pages.render_registration,
            title="Đăng ký tài khoản",
            icon=":material/person_add:",
            help="Đăng ký Student, Teacher hoặc Activity Organizer.",
            url_path="register",
        ),
    ]
else:
    role = current_user["role"]
    dashboard_pages = {
        "administrator": (
            dashboards.render_administrator,
            "Quản trị viên",
            "dashboard-administrator",
            ":material/admin_panel_settings:",
            "Toàn cảnh hệ thống và công cụ quản lý người dùng.",
        ),
        "teacher": (
            dashboards.render_teacher,
            "Giáo viên",
            "dashboard-teacher",
            ":material/co_present:",
            "Không gian quản lý lớp và hoạt động giảng dạy.",
        ),
        "activity_organizer": (
            dashboards.render_organizer,
            "Đơn vị tổ chức",
            "dashboard-organizer",
            ":material/event:",
            "Không gian chuẩn bị nhiệm vụ và hoạt động học tập.",
        ),
        "student": (
            dashboards.render_student,
            "Sinh viên",
            "dashboard-student",
            ":material/school:",
            "Hành trình nhân vật và các thử thách học tập.",
        ),
    }
    dashboard_render, dashboard_title, dashboard_path, dashboard_icon, dashboard_help = (
        dashboard_pages[role]
    )
    page_sections["BẢNG ĐIỀU KHIỂN"] = [
        st.Page(
            dashboard_render,
            title=dashboard_title,
            icon=dashboard_icon,
            help=dashboard_help,
            url_path=dashboard_path,
            default=True,
        )
    ]

    feature_pages = {
        "classes": st.Page(
            classes.render,
            title="Quản lý lớp học",
            icon=":material/groups:",
            help="Tạo lớp, tham gia bằng mã và quản lý thành viên theo vai trò.",
            url_path="classes",
        ),
        "rpg": st.Page(
            rpg.render,
            title="Nhân vật RPG",
            icon=":material/shield:",
            help="Thiết kế, lưu và quản lý nhân vật chibi cùng tủ đồ RPG.",
            url_path="rpg",
        ),
        "quests": st.Page(
            quests.render,
            title="Nhiệm vụ",
            icon=":material/flag:",
            help="Tạo, nhận, nộp, chấm nhiệm vụ và theo dõi XP/GP theo vai trò.",
            url_path="quests",
        ),
        "games": st.Page(
            games.render,
            title="Game học tập",
            icon=":material/sports_esports:",
            help="Memory Match, Dungeon Challenge và các nhiệm vụ học tập.",
            url_path="games",
        ),
        "quiz_battle": st.Page(
            quiz_battle.render,
            title="Quiz Battle",
            icon=":material/quiz:",
            help="Tạo và tham gia đấu trường kiến thức có tính giờ, xếp hạng và phần thưởng.",
            url_path="quiz-battle",
        ),
        "knowledge_store": st.Page(
            knowledge_store.render,
            title="Knowledge Store",
            icon=":material/diamond:",
            help="Khám phá kho vật phẩm và tri thức EDUQUEST.",
            url_path="knowledge-store",
        ),
        "leaderboards": st.Page(
            leaderboards.render,
            title="Leaderboard",
            icon=":material/trophy:",
            help=(
                "Theo dõi thứ hạng học tập theo XP, GP, nhiệm vụ, trò chơi và "
                "huy hiệu trong phạm vi lớp học hoặc sự kiện được phép."
            ),
            url_path="leaderboards",
        ),
    }
    games.configure_navigation_pages(
        quiz_battle_page=feature_pages["quiz_battle"],
        quests_page=feature_pages["quests"],
    )
    allowed_features = {
        "administrator": (
            "classes", "rpg", "quests", "games", "quiz_battle",
            "knowledge_store", "leaderboards"
        ),
        "teacher": (
            "classes", "rpg", "quests", "games", "quiz_battle",
            "knowledge_store", "leaderboards"
        ),
        "activity_organizer": (
            "rpg", "quests", "games", "knowledge_store", "leaderboards"
        ),
        "student": (
            "classes", "rpg", "quests", "games", "quiz_battle",
            "knowledge_store", "leaderboards"
        ),
    }
    page_sections["HỌC TẬP"] = [
        feature_pages[name] for name in allowed_features[role]
    ]
    if role == "administrator":
        page_sections["QUẢN TRỊ"] = [
            st.Page(
                admin.render_registration_requests,
                title="Yêu cầu đăng ký",
                icon=":material/person_search:",
                help="Xem xét và phê duyệt yêu cầu của Giáo viên hoặc Đơn vị tổ chức.",
                url_path="registration-requests",
            ),
            st.Page(
                admin.render_user_management,
                title="Quản lý tài khoản",
                icon=":material/manage_accounts:",
                help="Tạo tài khoản EDUQUEST và quản lý vai trò, trạng thái hoạt động.",
                url_path="account-management",
            )
        ]

selected_page = st.navigation(page_sections, position="sidebar")
selected_page.run()
