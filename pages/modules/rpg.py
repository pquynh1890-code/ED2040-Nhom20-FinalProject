from __future__ import annotations

import random
import sqlite3
from typing import Any, Callable

import streamlit as st

import auth_service
import character_service
import character_ui
import quest_service
from pages.modules.visual_components import (
    render_mobile_tab_hint,
    render_section_header,
)


_UNLOCK_LABELS = {
    "starter": "Vật phẩm khởi đầu",
    "gp": "Mua bằng GP",
    "level": "Mở khóa theo cấp",
    "achievement": "Mở khóa theo huy hiệu",
}
_HISTORY_LABELS = {
    "purchase": "Đã mua",
    "level_unlock": "Mở khóa theo cấp",
    "achievement_unlock": "Mở khóa theo huy hiệu",
    "admin_unlock": "Quản trị viên mở khóa",
}
_CLASS_PRESETS = (
    {
        "id": "warrior",
        "name": "Warrior · Chiến binh",
        "description": "Giáp thép, kiếm và khiên.",
        "appearance": {
            "style": "style_warrior",
            "top": "top_warrior_armor",
            "bottom": "bottom_warrior",
            "shoes": "shoes_warrior",
            "armor": "armor_plate",
            "gloves": "gloves_gauntlets",
            "belt": "belt_warrior",
            "weapon": "weapon_sword_shield",
            "effect": "effect_none",
            "hat": "hat_none",
        },
    },
    {
        "id": "mage",
        "name": "Mage · Pháp sư",
        "description": "Pháp bào, mũ trùm và trượng tinh tú.",
        "appearance": {
            "style": "style_mage_path",
            "top": "top_mage_robe",
            "bottom": "bottom_mage_robe",
            "shoes": "shoes_mage",
            "armor": "armor_arcane",
            "gloves": "gloves_caster",
            "belt": "belt_mage",
            "weapon": "weapon_mage_staff",
            "effect": "effect_arcane",
            "hat": "hat_mage_hood",
        },
    },
    {
        "id": "archer",
        "name": "Archer · Cung thủ",
        "description": "Áo giáp da, túi tên và cung.",
        "appearance": {
            "style": "style_archer",
            "top": "top_archer_doublet",
            "bottom": "bottom_archer_leggings",
            "shoes": "shoes_archer",
            "armor": "armor_leather",
            "gloves": "gloves_archer",
            "belt": "belt_archer",
            "weapon": "weapon_bow",
            "effect": "effect_none",
            "hat": "hat_none",
        },
    },
    {
        "id": "healer",
        "name": "Healer · Trị liệu sư",
        "description": "Áo choàng thánh, quyền trượng và hào quang.",
        "appearance": {
            "style": "style_healer",
            "top": "top_healer_tunic",
            "bottom": "bottom_healer",
            "shoes": "shoes_healer",
            "armor": "armor_healer",
            "gloves": "gloves_healer",
            "belt": "belt_healer",
            "weapon": "weapon_healer_staff",
            "effect": "effect_heal",
            "hat": "hat_none",
        },
    },
)


def _require_user() -> sqlite3.Row:
    user_id = st.session_state.get(auth_service.SESSION_USER_ID_KEY)
    user = auth_service.get_current_user(user_id)
    if user is None:
        st.error("Vui lòng đăng nhập để truy cập nhân vật.")
        st.stop()
    return user


def _handle(action: Callable[[], Any]) -> Any:
    try:
        result = action()
        return True if result is None else result
    except sqlite3.IntegrityError:
        st.error("Không thể lưu do dữ liệu đã tồn tại hoặc đang được sử dụng.")
    except (LookupError, PermissionError, ValueError, OSError) as error:
        st.error(str(error))
    return None


def _notify(message: str) -> None:
    st.session_state["character_notice"] = message
    st.rerun()


def _render_notice() -> None:
    message = st.session_state.pop("character_notice", None)
    if message:
        st.success(message)


def _render_profile(character: dict[str, Any], full_name: str) -> None:
    image_col, stats_col = st.columns([1, 1.4])
    with image_col.container(key="character_profile_stage"):
        character_ui.render_avatar(
            character,
            width=340,
            caption=full_name,
            stage=True,
        )
    with stats_col:
        st.markdown(
            f"### {character_ui.player_title(character['level'])} · Cấp "
            f"{character['level']}"
        )
        st.progress(
            (character["total_xp"] % 100) / 100,
            text=f"{character['total_xp'] % 100} / 100 XP đến cấp tiếp theo",
        )
        xp_col, gp_col = st.columns(2)
        xp_col.metric("Tổng kinh nghiệm", f"{character['total_xp']} XP", border=True)
        gp_col.metric("Ví vàng", f"{character['total_gp']} GP", border=True)
        if character["badges"]:
            st.markdown("**Huy hiệu**")
            st.write(" · ".join(character["badges"]))
        st.caption("Danh hiệu thay đổi tự động theo cấp độ và tiến trình học tập.")


def _render_student_creator(user: sqlite3.Row) -> None:
    user_id = int(user["id"])
    character = character_service.get_player_character(user_id)
    state_key = f"character_draft_{user_id}"
    stored_draft = st.session_state.get(state_key, {})
    draft = {
        category: stored_draft.get(category, item_id)
        for category, item_id in character["appearance"].items()
    }
    st.session_state[state_key] = draft

    render_section_header(
        key="character_creator",
        eyebrow="CHARACTER WORKSHOP · PHÒNG THỬ ĐỒ",
        title="Thiết kế nhân vật",
        description=(
            "Phối nhân vật chibi fantasy theo phong cách của bạn. Mọi thay đổi đều "
            "là bản thử cho đến khi bạn chọn Lưu nhân vật."
        ),
        icon=":material/person_edit:",
    )
    tabs_by_name = {
        "Cơ thể": ("skin",),
        "Khuôn mặt": ("face", "eyes", "mouth", "expression"),
        "Tóc": ("hair", "hair_color", "hair_accessory"),
        "Trang phục": ("style", "top", "bottom", "armor", "gloves", "belt"),
        "Giày": ("shoes",),
        "Phụ kiện": (
            "hat", "glasses", "bag", "necklace", "wings", "hair_accessory",
            "accessory", "weapon", "effect",
        ),
    }
    st.session_state[state_key] = draft
    preview_col, controls_col = st.columns([1.05, 1.7], gap="large")
    with preview_col:
        with st.container(key="character_stage"):
            st.subheader("Phòng thử đồ")
            changed = draft != character["appearance"]
            status = "Bản phối chưa lưu" if changed else "Trang phục hiện tại"
            zoom_key = f"character_zoom_{user_id}"
            st.session_state.setdefault(zoom_key, 100)
            character_ui.render_avatar(
                character,
                width=460,
                caption=status,
                stage=True,
                appearance=draft,
                zoom=st.session_state[zoom_key] / 100,
            )
            st.slider(
                "Thu phóng nhân vật",
                min_value=80,
                max_value=120,
                step=5,
                format="%d%%",
                key=zoom_key,
            )
            st.markdown(
                f"**{character_ui.player_title(character['level'])} · "
                f"Cấp {character['level']}**"
            )
            st.caption(
                f"{character['total_xp']} XP · {character['total_gp']} GP"
            )
            if character["badges"]:
                st.caption("Huy hiệu: " + " · ".join(character["badges"]))
            with st.container(horizontal=True, vertical_alignment="center"):
                save_clicked = st.button(
                    "Lưu nhân vật",
                    type="primary",
                    icon=":material/save:",
                    key=f"character_save_button_{user_id}",
                )
                reset_clicked = st.button(
                    "Đặt lại",
                    icon=":material/restart_alt:",
                    key=f"character_reset_button_{user_id}",
                )
            if save_clicked:
                result = _handle(
                    lambda: character_service.save_player_character(
                        user_id, dict(st.session_state.get(state_key, {}))
                    )
                )
                if result is not None:
                    st.session_state.pop(state_key, None)
                    _notify("Đã lưu nhân vật vào tài khoản của bạn.")
            if reset_clicked:
                st.session_state[state_key] = character_service.default_appearance()
                _notify(
                    "Đã đặt lại bản thử về ngoại hình ban đầu. Nhấn lưu để xác nhận."
                )
        if changed:
            st.info("Bạn đang thử phối đồ. Nhấn “Lưu nhân vật” để xác nhận.")

    with controls_col:
        action_col, status_col = st.columns([1, 2], vertical_alignment="center")
        action_col.button(
            "Chọn ngẫu nhiên",
            icon=":material/casino:",
            key=f"character_random_button_{user_id}",
            on_click=_randomize_character_draft,
            args=(state_key, character),
            width="stretch",
        )
        status_col.caption(
            "Chọn thẻ vật phẩm để thử ngay. Vật phẩm khóa chỉ dùng được sau khi sở hữu."
        )
        st.subheader("Bộ nhân vật fantasy")
        st.caption(
            "Thử một bộ nghề để thay đồng thời trang phục, giáp, phụ kiện và vũ khí; "
            "sau đó vẫn có thể đổi từng món."
        )
        owned_ids = {item["id"] for item in character["items"] if item["owned"]}
        st.subheader("Chọn nghề nghiệp")
        with st.grid("auto", min_column_width=145, gap="small"):
            for preset in _CLASS_PRESETS:
                preview_appearance = dict(character["appearance"])
                preview_appearance.update(preset["appearance"])
                preset_owned = set(preset["appearance"].values()).issubset(owned_ids)
                is_trying = all(
                    draft.get(category) == item_id
                    for category, item_id in preset["appearance"].items()
                )
                with st.container(key=f"character_preset_card_{preset['id']}"):
                    st.image(
                        character_ui.image_bytes(character, preview_appearance),
                        width=120,
                        alt=f"Phối đồ mẫu {preset['name']} với trang bị riêng biệt",
                    )
                    st.markdown(f"**{preset['name']}**")
                    st.caption(preset["description"])
                    if is_trying:
                        st.badge("Đang thử", icon=":material/check_circle:", color="green")
                    st.button(
                        "Đang thử" if is_trying else "Thử bộ",
                        key=f"character_preset_{user_id}_{preset['id']}",
                        on_click=_apply_character_preset,
                        args=(state_key, preset["appearance"]),
                        disabled=is_trying or not preset_owned,
                        width="stretch",
                    )
                    if not preset_owned:
                        st.caption("Một hoặc nhiều món chưa thuộc tủ đồ.")
        render_mobile_tab_hint()
        tab_containers = st.tabs(
            list(tabs_by_name),
            key="character_creator_tabs",
            on_change="rerun",
        )
        for (_, categories), tab in zip(tabs_by_name.items(), tab_containers):
            if not tab.open:
                continue
            with tab:
                for category in categories:
                    category_items = [
                        item
                        for item in character["items"]
                        if item["category"] == category
                    ]
                    if not category_items:
                        continue
                    label = character_service.category_labels()[category]
                    owned_count = sum(item["owned"] for item in category_items)
                    st.subheader(label)
                    st.caption(
                        f"Đã sở hữu {owned_count} / {len(category_items)} vật phẩm"
                    )
                    with st.grid("auto", min_column_width=135, gap="small"):
                        for item in category_items:
                            with st.container(
                                key=f"character_item_card_{category}_{item['id']}"
                            ):
                                st.image(
                                    character_ui.thumbnail_bytes(
                                        character, category, item
                                    ),
                                    width=100,
                                    alt=f"Nhân vật thử với {item['name']}",
                                )
                                st.markdown(f"**{item['name']}**")
                                st.caption(item["rarity"].title())
                                if item["owned"]:
                                    if draft.get(category) == item["id"]:
                                        st.badge(
                                            "Đang sử dụng",
                                            icon=":material/check_circle:",
                                            color="green",
                                        )
                                        st.button(
                                            "Đang dùng",
                                            key=f"character_equipped_{user_id}_{item['id']}",
                                            disabled=True,
                                            width="stretch",
                                        )
                                    else:
                                        st.badge("Đã sở hữu", color="blue")
                                        st.button(
                                            "Thử đồ",
                                            key=f"character_try_{user_id}_{item['id']}",
                                            on_click=_try_on_character_item,
                                            args=(
                                                state_key,
                                                category,
                                                item["id"],
                                            ),
                                            width="stretch",
                                        )
                                else:
                                    st.badge("Chưa sở hữu", color="gray")
                                    if item["unlock_type"] == "gp":
                                        st.caption(f"Giá: {item['cost_gp']} GP")
                                        if st.button(
                                            "Mua bằng GP",
                                            key=f"character_buy_{user_id}_{item['id']}",
                                            width="stretch",
                                        ):
                                            result = _handle(
                                                lambda item_id=item["id"]: (
                                                    character_service.purchase_character_item(
                                                        user_id, item_id
                                                    )
                                                )
                                            )
                                            if result is not None:
                                                message = (
                                                    "Vật phẩm đã được sở hữu trước đó."
                                                    if result["already_owned"]
                                                    else f"Đã mua {item['name']}. "
                                                    f"Còn {result['character']['total_gp']} GP."
                                                )
                                                _notify(message)
                                    else:
                                        requirement = (
                                            f"Cần cấp {item['unlock_value']}"
                                            if item["unlock_type"] == "level"
                                            else f"Cần huy hiệu {item['unlock_value']}"
                                        )
                                        st.caption(requirement)
                                        st.button(
                                            "Đã khóa",
                                            key=f"character_locked_{user_id}_{item['id']}",
                                            disabled=True,
                                            width="stretch",
                                        )

    history = character_service.list_character_history(user_id)
    if history:
        st.subheader("Lịch sử mua và mở khóa")
        st.dataframe(
            [
                {
                    "Vật phẩm": row["item_name"],
                    "Danh mục": character_service.category_labels()[row["category"]],
                    "Hoạt động": _HISTORY_LABELS[row["action"]],
                    "GP đã dùng": row["cost_gp"],
                    "Chi tiết": row["details"],
                    "Thời gian": row["created_at"],
                }
                for row in history
            ],
            alt="Các giao dịch mua và mở khóa vật phẩm trong tủ đồ",
            hide_index=True,
        )
    rewards = quest_service.list_reward_transactions(user_id)
    if rewards:
        st.subheader("Lịch sử phần thưởng XP/GP")
        st.dataframe(
            [
                {
                    "Nguồn": row["reward_type"],
                    "Hoạt động": row["reward_title"],
                    "XP": row["xp_amount"],
                    "GP": row["gp_amount"],
                    "Xác nhận bởi": row["granted_by_name"],
                    "Thời gian": row["created_at"],
                }
                for row in rewards
            ],
            alt="Lịch sử phần thưởng Quest và Quiz Battle đã cộng vào nhân vật",
            hide_index=True,
        )


def _try_on_character_item(
    state_key: str,
    category: str,
    item_id: str,
) -> None:
    draft = dict(st.session_state.get(state_key, {}))
    draft[category] = item_id
    st.session_state[state_key] = draft


def _apply_character_preset(
    state_key: str, appearance: dict[str, str]
) -> None:
    draft = dict(st.session_state.get(state_key, {}))
    draft.update(appearance)
    st.session_state[state_key] = draft


def _randomize_character_draft(
    state_key: str,
    character: dict[str, Any],
) -> None:
    st.session_state[state_key] = _randomized_owned_appearance(character["items"])


def _randomized_owned_appearance(
    items: list[dict[str, Any]],
) -> dict[str, str]:
    owned_by_category: dict[str, list[str]] = {}
    for item in items:
        if item["owned"]:
            owned_by_category.setdefault(item["category"], []).append(item["id"])
    draft = {
        category: random.choice(item_ids)
        for category, item_ids in owned_by_category.items()
        if item_ids
    }
    available_sets = [
        preset["appearance"]
        for preset in _CLASS_PRESETS
        if all(
            item_id in owned_by_category.get(category, [])
            for category, item_id in preset["appearance"].items()
        )
    ]
    if available_sets:
        draft.update(random.choice(available_sets))
    return draft


def _render_viewer(user: sqlite3.Row) -> None:
    students = character_service.list_visible_students(int(user["id"]))
    if not students:
        if user["role"] == "activity_organizer":
            st.info(
                "Chưa có sự kiện được cấp quyền xem nhân vật hoặc chưa có sinh viên "
                "tham gia sự kiện đó."
            )
        else:
            st.info("Chưa có sinh viên trong phạm vi bạn được phép xem.")
        return
    student_options = {row["id"]: row for row in students}
    selected_id = st.selectbox(
        "Chọn sinh viên",
        options=list(student_options),
        format_func=lambda value: student_options[value]["full_name"],
        key=f"character_view_student_{user['id']}",
    )
    character = _handle(
        lambda: character_service.get_character_for_viewer(
            int(user["id"]), selected_id
        )
    )
    if character is not None:
        _render_profile(character, student_options[selected_id]["full_name"])


def _render_admin_catalog(user: sqlite3.Row) -> None:
    st.subheader("Tạo vật phẩm")
    categories = character_service.category_labels()
    category = st.selectbox(
        "Danh mục",
        options=list(categories),
        format_func=lambda value: categories[value],
        key="character_admin_new_category",
    )
    catalog = character_service.list_character_catalog(int(user["id"]))
    category_assets = sorted(
        {
            item["asset_key"]
            for item in catalog
            if item["category"] == category and not item["asset_key"].startswith("custom_")
        }
    )
    if not category_assets:
        category_assets = [item["asset_key"] for item in catalog]

    with st.form("character_admin_create_item_form"):
        item_id = st.text_input(
            "Mã vật phẩm (chữ thường, số, gạch ngang/gạch dưới)",
            max_chars=60,
        )
        name = st.text_input("Tên vật phẩm", max_chars=80)
        description = st.text_area("Mô tả", max_chars=500)
        asset_key = st.selectbox("Lớp hình ảnh có sẵn", options=category_assets)
        image_file = st.file_uploader(
            "Hoặc tải lớp PNG mới (RGBA 384 × 512, tối đa 2 MB)",
            type=["png"],
        )
        unlock_type = st.selectbox(
            "Cách mở khóa",
            ["gp", "level", "achievement"],
            format_func=lambda value: {
                "gp": "Mua bằng GP",
                "level": "Đạt cấp độ",
                "achievement": "Đạt huy hiệu",
            }[value],
        )
        unlock_value = st.text_input(
            "Cấp độ hoặc mã huy hiệu (để trống nếu mua bằng GP)",
            max_chars=60,
        )
        cost_gp = st.number_input("Giá GP", min_value=0, max_value=100000, value=50)
        rarity = st.selectbox(
            "Độ hiếm", ["common", "rare", "epic", "legendary"]
        )
        create = st.form_submit_button("Thêm vật phẩm")
    if create:
        result = _handle(
            lambda: character_service.create_character_item(
                int(user["id"]),
                category,
                item_id.strip().lower(),
                name,
                description,
                asset_key,
                int(cost_gp),
                unlock_type,
                unlock_value,
                rarity,
                image_file.getvalue() if image_file else None,
            )
        )
        if result is not None:
            _notify("Đã thêm vật phẩm vào danh mục.")

    st.divider()
    st.subheader("Quản lý danh mục")
    catalog = character_service.list_character_catalog(int(user["id"]))
    item_by_id = {item["id"]: item for item in catalog}
    selected_item_id = st.selectbox(
        "Vật phẩm cần chỉnh sửa",
        options=list(item_by_id),
        format_func=lambda value: (
            f"{item_by_id[value]['name']} · "
            f"{categories[item_by_id[value]['category']]}"
        ),
    )
    item = item_by_id[selected_item_id]
    with st.form("character_admin_edit_item_form"):
        name = st.text_input(
            "Tên",
            value=item["name"],
            max_chars=80,
            key=f"character_admin_edit_{selected_item_id}_name",
        )
        description = st.text_area(
            "Mô tả",
            value=item["description"],
            max_chars=500,
            key=f"character_admin_edit_{selected_item_id}_description",
        )
        unlock_type = st.selectbox(
            "Cách mở khóa",
            ["starter", "gp", "level", "achievement"],
            index=["starter", "gp", "level", "achievement"].index(
                item["unlock_type"]
            ),
            format_func=lambda value: {
                "starter": "Vật phẩm khởi đầu",
                "gp": "Mua bằng GP",
                "level": "Đạt cấp độ",
                "achievement": "Đạt huy hiệu",
            }[value],
            key=f"character_admin_edit_{selected_item_id}_unlock_type",
        )
        unlock_value = st.text_input(
            "Cấp độ hoặc mã huy hiệu",
            value=item["unlock_value"],
            max_chars=60,
            key=f"character_admin_edit_{selected_item_id}_unlock_value",
        )
        cost_gp = st.number_input(
            "Giá GP",
            min_value=0,
            max_value=100000,
            value=int(item["cost_gp"]),
            key=f"character_admin_edit_{selected_item_id}_cost",
        )
        rarity = st.selectbox(
            "Độ hiếm",
            ["common", "rare", "epic", "legendary"],
            index=["common", "rare", "epic", "legendary"].index(item["rarity"]),
            key=f"character_admin_edit_{selected_item_id}_rarity",
        )
        is_active = st.checkbox(
            "Đang hiển thị trong tủ đồ",
            value=bool(item["is_active"]),
            key=f"character_admin_edit_{selected_item_id}_active",
        )
        update = st.form_submit_button("Lưu thay đổi")
    if update:
        result = _handle(
            lambda: character_service.update_character_item(
                int(user["id"]),
                selected_item_id,
                name,
                description,
                int(cost_gp),
                unlock_type,
                unlock_value,
                rarity,
                is_active,
            )
        )
        if result is not None:
            _notify("Đã cập nhật danh mục vật phẩm.")
    st.caption(
        "Ảnh PNG tùy chỉnh cần nền trong suốt, kích thước 384 × 512 px và cùng "
        "vị trí căn chỉnh với các lớp mẫu."
    )
    st.dataframe(
        [
            {
                "Mã": row["id"],
                "Danh mục": categories[row["category"]],
                "Vật phẩm": row["name"],
                "Mở khóa": _UNLOCK_LABELS[row["unlock_type"]],
                "Giá GP": row["cost_gp"],
                "Trạng thái": "Đang dùng" if row["is_active"] else "Đã ẩn",
            }
            for row in catalog
        ],
        alt="Danh mục vật phẩm nhân vật, điều kiện mở khóa và trạng thái hiển thị",
        hide_index=True,
    )


def render() -> None:
    user = _require_user()
    _render_notice()
    if user["role"] == "student":
        _render_student_creator(user)
        return
    render_section_header(
        key="character_profile",
        eyebrow="CHARACTER WORKSHOP · HỒ SƠ ANH HÙNG",
        title="Nhân vật và trang bị",
        description=(
            "Nhân vật, cấp độ, XP, huy hiệu và trang phục được đồng bộ với tài khoản EDUQUEST."
        ),
        icon=":material/shield:",
    )
    if user["role"] == "administrator":
        render_mobile_tab_hint()
        view_tab, catalog_tab = st.tabs(["Xem nhân vật", "Quản lý danh mục"])
        with view_tab:
            _render_viewer(user)
        with catalog_tab:
            _render_admin_catalog(user)
        return
    _render_viewer(user)
