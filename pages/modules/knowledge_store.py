from __future__ import annotations

import secrets
import sqlite3
from typing import Any

import streamlit as st

import achievement_service
import auth_service
import database
import knowledge_ai_service
import knowledge_service
import quest_service
from pages.modules.visual_components import (
    render_mobile_tab_hint,
    render_page_banner,
    resource_art_path,
)


_CATEGORY_LABELS = {
    "badge": "Huy hiệu",
    "title": "Danh hiệu",
    "profile_frame": "Khung hồ sơ",
    "profile_background": "Hình nền hồ sơ",
    "game_hint": "Gợi ý trò chơi",
    "challenge_ticket": "Vé thử thách",
    "other": "Khác",
}
_RARITY_LABELS = {
    "common": "Thường",
    "uncommon": "Không phổ biến",
    "rare": "Hiếm",
    "epic": "Sử thi",
    "legendary": "Huyền thoại",
}
_CATEGORY_ICONS = {
    "badge": ":material/military_tech:",
    "title": ":material/verified:",
    "profile_frame": ":material/crop_square:",
    "profile_background": ":material/wallpaper:",
    "game_hint": ":material/lightbulb:",
    "challenge_ticket": ":material/local_activity:",
    "other": ":material/card_giftcard:",
}
_EQUIPPABLE_SLOTS = {
    "badge": "Huy hiệu nổi bật",
    "title": "Danh hiệu",
    "profile_frame": "Khung hồ sơ",
    "profile_background": "Hình nền hồ sơ",
}
_SLOT_KEYS = {
    "badge": "badge",
    "title": "title",
    "profile_frame": "profile_frame",
    "profile_background": "profile_background",
}
_ACHIEVEMENT_ICONS = {
    "quest": ":material/flag:",
    "game": ":material/sports_esports:",
    "special": ":material/auto_awesome:",
}
_RESOURCE_TYPE_LABELS = {
    "document": "Tài liệu",
    "slides": "Bài trình chiếu",
    "worksheet": "Phiếu bài tập",
    "reference": "Tài liệu tham khảo",
    "image": "Hình ảnh",
    "other": "Khác",
}
_ACCESS_TYPE_LABELS = {
    "free": "Miễn phí",
    "xp": "Mở khóa bằng XP",
    "gp": "Mở khóa bằng GP",
}
_RESOURCE_STATUS_LABELS = {
    "draft": "Bản nháp",
    "published": "Đã xuất bản",
    "hidden": "Đã ẩn",
}
_RESOURCE_TYPE_ICONS = {
    "document": ":material/description:",
    "slides": ":material/slideshow:",
    "worksheet": ":material/task:",
    "reference": ":material/menu_book:",
    "image": ":material/image:",
    "other": ":material/insert_drive_file:",
}
_ACCESS_TYPE_ICONS = {
    "free": ":material/public:",
    "xp": ":material/auto_awesome:",
    "gp": ":material/paid:",
}
_ACCESS_TYPE_COLORS = {
    "free": "green",
    "xp": "violet",
    "gp": "orange",
}


def _notify(message: str) -> None:
    st.session_state["store_notice"] = message
    st.rerun()


def _render_notice() -> None:
    message = st.session_state.pop("store_notice", None)
    if message:
        st.success(message)


def _handle_store_error(error: Exception) -> None:
    if isinstance(error, sqlite3.IntegrityError):
        st.error("Tên vật phẩm đã tồn tại hoặc dữ liệu đang được sử dụng.")
    elif isinstance(error, (LookupError, PermissionError, ValueError)):
        st.error(str(error))
    else:
        raise error


@st.dialog("Xác nhận đổi thưởng")
def _confirm_purchase_dialog(
    student_id: int, item_id: int, request_key: str
) -> None:
    item = next(
        (
            row
            for row in quest_service.list_store_items(student_id)
            if int(row["id"]) == item_id
        ),
        None,
    )
    if item is None:
        st.error("Vật phẩm không còn trong cửa hàng.")
        return
    profile = quest_service.get_player_profile(student_id)
    st.markdown(f"**{item['name']}**")
    st.write(item["description"] or "Vật phẩm chưa có mô tả.")
    st.caption(f"Giá: {item['cost_gp']} GP · Số dư: {profile['total_gp']} GP")
    if profile["total_gp"] < item["cost_gp"]:
        st.error(
            f"Bạn còn thiếu {item['cost_gp'] - profile['total_gp']} GP để đổi vật phẩm này."
        )
    elif st.button(
        f"Xác nhận đổi {item['cost_gp']} GP",
        type="primary",
        key=f"store_confirm_purchase_{item_id}",
    ):
        try:
            quest_service.purchase_store_item(
                student_id, item_id, request_key=request_key
            )
        except (LookupError, PermissionError, ValueError, sqlite3.IntegrityError) as error:
            _handle_store_error(error)
        else:
            st.session_state.pop(
                f"store_purchase_key_{student_id}_{item_id}", None
            )
            _notify(f"Đổi thành công: {item['name']}.")
    if st.button("Hủy", key=f"store_cancel_purchase_{item_id}"):
        st.session_state.pop(
            f"store_purchase_key_{student_id}_{item_id}", None
        )
        st.rerun()


@st.dialog("Xác nhận xóa vật phẩm")
def _confirm_delete_dialog(administrator_id: int, item_id: int, name: str) -> None:
    st.warning(
        "Chỉ xóa được vật phẩm chưa có giao dịch. Vật phẩm có lịch sử mua cần được ẩn."
    )
    st.write(f"Xóa vĩnh viễn **{name}**?")
    if st.button("Xóa vật phẩm", type="primary", key=f"store_confirm_delete_{item_id}"):
        try:
            quest_service.delete_store_item(administrator_id, item_id)
        except (LookupError, PermissionError, ValueError, sqlite3.IntegrityError) as error:
            _handle_store_error(error)
        else:
            _notify(f"Đã xóa vật phẩm {name}.")
    if st.button("Giữ lại", key=f"store_cancel_delete_{item_id}"):
        st.rerun()


def _render_item_image(item: dict[str, Any] | sqlite3.Row, width: int = 120) -> None:
    if item["image_data"]:
        st.image(
            item["image_data"],
            width=width,
            caption=f"Ảnh {item['name']}",
        )
    else:
        st.markdown(_CATEGORY_ICONS.get(item["category"], _CATEGORY_ICONS["other"]))


def _render_item_card(item: sqlite3.Row, student_id: int, balance: int) -> None:
    with st.container(border=True):
        image_col, details_col = st.columns([1, 3])
        with image_col:
            _render_item_image(item)
        with details_col:
            st.subheader(item["name"])
            st.caption(
                f"{_CATEGORY_LABELS[item['category']]} · "
                f"{_RARITY_LABELS[item['rarity']]}"
            )
            st.write(item["description"] or "Vật phẩm chưa có mô tả.")

        price_col, owned_col = st.columns(2)
        price_col.metric("Giá", f"{item['cost_gp']} GP")
        owned_col.metric("Đang sở hữu", int(item["owned_count"]))

        unavailable_reason = ""
        if not item["is_active"]:
            unavailable_reason = "Đã ngừng bán"
        elif item["available_stock"] == 0:
            unavailable_reason = "Đã hết hàng"
        elif bool(item["is_unique"]) and int(item["owned_count"]) > 0:
            unavailable_reason = "Bạn đã sở hữu vật phẩm này"
        elif balance < int(item["cost_gp"]):
            unavailable_reason = f"Thiếu {int(item['cost_gp']) - balance} GP"
        if unavailable_reason:
            st.caption(unavailable_reason)

        if item["available_stock"] is not None and item["is_active"]:
            st.caption(f"Còn {item['available_stock']} vật phẩm")
        if st.button(
            "Xác nhận đổi thưởng",
            key=f"store_buy_{item['id']}",
            type="primary",
            disabled=bool(unavailable_reason),
            width="stretch",
        ):
            request_state_key = f"store_purchase_key_{student_id}_{item['id']}"
            request_key = st.session_state.get(request_state_key)
            if request_key is None:
                request_key = secrets.token_urlsafe(24)
                st.session_state[request_state_key] = request_key
            _confirm_purchase_dialog(
                student_id, int(item["id"]), request_key
            )


def _render_store(student_id: int) -> None:
    profile = quest_service.get_player_profile(student_id)
    st.metric("Số dư GP", f"{profile['total_gp']} GP")
    st.caption("GP được cấp từ nhiệm vụ và trò chơi; giao dịch được xác thực trong SQLite.")
    items = quest_service.list_store_items(student_id)

    filter_col, category_col, rarity_col, status_col = st.columns(4)
    search = filter_col.text_input("Tìm vật phẩm", key="store_search")
    category = category_col.selectbox(
        "Danh mục",
        options=["all", *_CATEGORY_LABELS],
        format_func=lambda value: (
            "Tất cả danh mục" if value == "all" else _CATEGORY_LABELS[value]
        ),
    )
    rarity = rarity_col.selectbox(
        "Độ hiếm",
        options=["all", *_RARITY_LABELS],
        format_func=lambda value: (
            "Tất cả độ hiếm" if value == "all" else _RARITY_LABELS[value]
        ),
    )
    sale_status = status_col.selectbox(
        "Trạng thái",
        options=["all", "active", "inactive"],
        format_func={
            "all": "Đang bán và đã ngừng bán",
            "active": "Đang bán",
            "inactive": "Đã ngừng bán",
        }.get,
    )
    search_key = search.strip().casefold()
    filtered_items = [
        item
        for item in items
        if (
            not search_key
            or search_key in item["name"].casefold()
            or search_key in item["description"].casefold()
        )
        and (category == "all" or item["category"] == category)
        and (rarity == "all" or item["rarity"] == rarity)
        and (
            sale_status == "all"
            or bool(item["is_active"]) == (sale_status == "active")
        )
    ]
    if not filtered_items:
        st.info("Không tìm thấy vật phẩm phù hợp.")
        return
    with st.grid("auto", min_column_width=290, gap="small"):
        for item in filtered_items:
            _render_item_card(item, student_id, profile["total_gp"])


def _render_inventory(student_id: int) -> None:
    inventory = quest_service.list_store_inventory(student_id)
    if not inventory:
        st.info("Kho đồ của bạn chưa có phần thưởng nào.")
        return
    selected_category = st.selectbox(
        "Lọc kho đồ",
        options=["all", *_CATEGORY_LABELS],
        format_func=lambda value: (
            "Tất cả danh mục" if value == "all" else _CATEGORY_LABELS[value]
        ),
        key="store_inventory_category",
    )
    if selected_category != "all":
        inventory = [
            item for item in inventory if item["category"] == selected_category
        ]
    with st.grid("auto", min_column_width=290, gap="small"):
        for item in inventory:
            with st.container(border=True):
                _render_item_image(item)
                st.subheader(item["name"])
                st.caption(
                    f"{_CATEGORY_LABELS[item['category']]} · "
                    f"{_RARITY_LABELS[item['rarity']]} · "
                    f"Số lượng: {item['quantity']}"
                )
                if item["equipped_slot"]:
                    st.success(
                        "Đang trang bị: "
                        + _EQUIPPABLE_SLOTS.get(
                            item["category"], item["equipped_slot"]
                        )
                    )
                    if st.button(
                        "Tháo trang bị",
                        key=f"store_unequip_{item['id']}",
                    ):
                        try:
                            quest_service.unequip_store_item(
                                student_id, item["equipped_slot"]
                            )
                        except (LookupError, PermissionError, ValueError) as error:
                            _handle_store_error(error)
                        else:
                            _notify(f"Đã tháo {item['name']}.")
                elif item["category"] in _SLOT_KEYS:
                    if st.button(
                        "Trang bị",
                        key=f"store_equip_{item['id']}",
                        type="primary",
                    ):
                        try:
                            quest_service.equip_store_item(
                                student_id, int(item["id"])
                            )
                        except (LookupError, PermissionError, ValueError) as error:
                            _handle_store_error(error)
                        else:
                            _notify(f"Đã trang bị {item['name']}.")
                else:
                    st.write(item["description"] or "Phần thưởng sưu tầm.")


def _render_achievements(student_id: int) -> None:
    achievements = achievement_service.list_player_achievements(student_id)
    if not achievements:
        st.info(
            "Huy hiệu sẽ tự động mở khóa khi bạn hoàn thành nhiệm vụ, "
            "tham gia trò chơi hoặc đạt thành tích đặc biệt."
        )
        return
    with st.grid("auto", min_column_width=250, gap="small"):
        for achievement in achievements:
            with st.container(border=True):
                st.markdown(
                    _ACHIEVEMENT_ICONS.get(
                        achievement["category"], _ACHIEVEMENT_ICONS["special"]
                    )
                )
                st.subheader(achievement["name"])
                st.write(achievement["description"])
                st.caption(f"Đạt được: {achievement['awarded_at']}")


def _render_purchase_history(actor_id: int) -> None:
    purchases = quest_service.list_store_purchases(actor_id)
    if purchases:
        st.dataframe(
            [
                {
                    "Người mua": row["buyer_name"],
                    "Vật phẩm": row["item_name"],
                    "Danh mục": _CATEGORY_LABELS.get(row["category"], "Khác"),
                    "Giá đã trả": f"{row['cost_gp']} GP",
                    "Thời gian": row["purchased_at"],
                }
                for row in purchases
            ],
            alt="Lịch sử giao dịch cửa hàng",
            hide_index=True,
        )
    else:
        st.info("Chưa có giao dịch mua hàng.")


def _render_admin_catalog(administrator_id: int) -> None:
    items = quest_service.list_store_items(administrator_id)
    st.subheader("Danh mục phần thưởng")
    if items:
        st.dataframe(
            [
                {
                    "Vật phẩm": item["name"],
                    "Danh mục": _CATEGORY_LABELS[item["category"]],
                    "Độ hiếm": _RARITY_LABELS[item["rarity"]],
                    "Giá GP": item["cost_gp"],
                    "Đã bán": item["total_purchases"],
                    "Tồn kho": (
                        "Không giới hạn"
                        if item["stock_limit"] is None
                        else f"{item['available_stock']} / {item['stock_limit']}"
                    ),
                    "Trạng thái": "Đang bán" if item["is_active"] else "Đã ẩn",
                }
                for item in items
            ],
            alt="Danh mục phần thưởng và tình trạng tồn kho",
            hide_index=True,
        )

    render_mobile_tab_hint()
    create_tab, edit_tab = st.tabs(["Thêm vật phẩm", "Sửa, ẩn hoặc xóa"])
    with create_tab:
        with st.form("store_item_create_form"):
            name = st.text_input("Tên vật phẩm", max_chars=120)
            description = st.text_area("Mô tả", max_chars=2000)
            price_col, category_col, rarity_col = st.columns(3)
            cost_gp = price_col.number_input(
                "Giá (GP)", min_value=1, value=50, step=5
            )
            category = category_col.selectbox(
                "Danh mục",
                options=list(_CATEGORY_LABELS),
                format_func=lambda value: _CATEGORY_LABELS[value],
            )
            rarity = rarity_col.selectbox(
                "Độ hiếm",
                options=list(_RARITY_LABELS),
                format_func=lambda value: _RARITY_LABELS[value],
            )
            limited_stock = st.checkbox("Giới hạn số lượng")
            stock_limit = st.number_input(
                "Số lượng ban đầu",
                min_value=0,
                value=1,
                step=1,
                disabled=not limited_stock,
            )
            is_unique = st.checkbox(
                "Chỉ được mua một lần mỗi tài khoản",
                value=True,
            )
            uploaded_image = st.file_uploader(
                "Ảnh vật phẩm (PNG, JPEG hoặc WebP; tối đa 2 MB)",
                type=["png", "jpg", "jpeg", "webp"],
                key="store_create_image",
            )
            create_item = st.form_submit_button(
                "Thêm vào cửa hàng", type="primary"
            )
        if create_item:
            try:
                quest_service.create_store_item(
                    administrator_id,
                    name,
                    description,
                    int(cost_gp),
                    category=category,
                    rarity=rarity,
                    image_data=uploaded_image.getvalue() if uploaded_image else None,
                    stock_limit=int(stock_limit) if limited_stock else None,
                    is_unique=is_unique,
                )
            except (LookupError, PermissionError, ValueError, sqlite3.IntegrityError) as error:
                _handle_store_error(error)
            else:
                _notify("Đã thêm phần thưởng vào Knowledge Store.")

    with edit_tab:
        if not items:
            st.info("Chưa có vật phẩm để cập nhật.")
            return
        item_by_id = {int(item["id"]): item for item in items}
        item_id = st.selectbox(
            "Chọn vật phẩm",
            options=list(item_by_id),
            format_func=lambda value: item_by_id[value]["name"],
            key="store_admin_selected_item",
        )
        item = item_by_id[item_id]
        with st.form(f"store_item_edit_form_{item_id}"):
            name = st.text_input(
                "Tên vật phẩm", value=item["name"], max_chars=120
            )
            description = st.text_area(
                "Mô tả", value=item["description"], max_chars=2000
            )
            price_col, category_col, rarity_col = st.columns(3)
            cost_gp = price_col.number_input(
                "Giá (GP)",
                min_value=1,
                value=int(item["cost_gp"]),
                step=5,
            )
            category = category_col.selectbox(
                "Danh mục",
                options=list(_CATEGORY_LABELS),
                index=list(_CATEGORY_LABELS).index(item["category"]),
                format_func=lambda value: _CATEGORY_LABELS[value],
            )
            rarity = rarity_col.selectbox(
                "Độ hiếm",
                options=list(_RARITY_LABELS),
                index=list(_RARITY_LABELS).index(item["rarity"]),
                format_func=lambda value: _RARITY_LABELS[value],
            )
            limited_stock = st.checkbox(
                "Giới hạn số lượng",
                value=item["stock_limit"] is not None,
                key=f"store_limited_{item_id}",
            )
            stock_limit = st.number_input(
                "Tổng số lượng",
                min_value=0,
                value=int(item["stock_limit"] or 0),
                step=1,
                disabled=not limited_stock,
                key=f"store_stock_{item_id}",
            )
            is_unique = st.checkbox(
                "Chỉ được mua một lần mỗi tài khoản",
                value=bool(item["is_unique"]),
                key=f"store_unique_{item_id}",
            )
            is_active = st.checkbox(
                "Đang bán",
                value=bool(item["is_active"]),
                key=f"store_active_{item_id}",
            )
            uploaded_image = st.file_uploader(
                "Thay ảnh (để trống để giữ ảnh hiện tại)",
                type=["png", "jpg", "jpeg", "webp"],
                key=f"store_edit_image_{item_id}",
            )
            remove_image = st.checkbox(
                "Xóa ảnh hiện tại",
                disabled=not bool(item["image_data"]) or uploaded_image is not None,
                key=f"store_remove_image_{item_id}",
            )
            update_item = st.form_submit_button(
                "Lưu thay đổi", type="primary"
            )
        if update_item:
            try:
                quest_service.update_store_item(
                    administrator_id,
                    item_id,
                    name,
                    description,
                    int(cost_gp),
                    category=category,
                    rarity=rarity,
                    image_data=uploaded_image.getvalue() if uploaded_image else None,
                    remove_image=remove_image,
                    stock_limit=int(stock_limit) if limited_stock else None,
                    is_unique=is_unique,
                    is_active=is_active,
                )
            except (LookupError, PermissionError, ValueError, sqlite3.IntegrityError) as error:
                _handle_store_error(error)
            else:
                _notify(f"Đã cập nhật {name}.")
        if st.button(
            "Xóa vĩnh viễn",
            key=f"store_delete_{item_id}",
            disabled=bool(item["total_purchases"]),
        ):
            _confirm_delete_dialog(administrator_id, item_id, item["name"])
        if item["total_purchases"]:
            st.caption("Đã có giao dịch; hãy bỏ chọn “Đang bán” để ngừng phân phối.")


def _render_admin(administrator_id: int) -> None:
    render_mobile_tab_hint()
    catalog_tab, transactions_tab = st.tabs(
        ["Quản lý cửa hàng", "Lịch sử giao dịch"]
    )
    with catalog_tab:
        _render_admin_catalog(administrator_id)
    with transactions_tab:
        st.subheader("Giao dịch đổi thưởng")
        _render_purchase_history(administrator_id)


def _render_teacher_achievements(teacher_id: int) -> None:
    st.subheader("Thành tích và huy hiệu theo lớp")
    classes = database.list_teacher_classes(teacher_id)
    if not classes:
        st.info("Bạn chưa được phân công lớp nào.")
        return
    class_by_id = {int(row["id"]): row for row in classes}
    class_id = st.selectbox(
        "Chọn lớp",
        options=list(class_by_id),
        format_func=lambda value: (
            f"{class_by_id[value]['name']} · "
            f"{class_by_id[value]['class_code'] or 'Chưa có mã'}"
        ),
        key="store_teacher_achievement_class",
    )
    students = achievement_service.list_class_achievement_summary(
        teacher_id, class_id
    )
    if not students:
        st.info("Lớp chưa có sinh viên tham gia.")
        return
    st.dataframe(
        [
            {
                "Sinh viên": student["student_name"],
                "Số huy hiệu": len(student["achievements"]),
                "Huy hiệu đã đạt": (
                    ", ".join(
                        achievement["name"]
                        for achievement in student["achievements"]
                    )
                    or "Chưa có"
                ),
            }
            for student in students
        ],
        alt="Thành tích của sinh viên trong lớp do giáo viên phụ trách",
        hide_index=True,
    )


def _handle_knowledge_error(error: Exception) -> None:
    if isinstance(error, sqlite3.IntegrityError):
        st.error("Không thể lưu học liệu do dữ liệu đang được sử dụng.")
    elif isinstance(error, (LookupError, PermissionError, ValueError)):
        st.error(str(error))
    else:
        raise error


def _render_ai_status() -> None:
    status = knowledge_ai_service.get_ai_status()
    st.info(str(status["message"]))


def _class_options(actor_id: int) -> tuple[list[int | None], dict[int, str]]:
    classes = knowledge_service.list_manageable_classes(actor_id)
    labels = {
        int(row["id"]): f"{row['name']} · {row['class_code'] or 'Chưa có mã'}"
        for row in classes
    }
    return [None, *labels], labels


def _resource_form(
    actor_id: int,
    existing: sqlite3.Row | None = None,
) -> None:
    classes, class_labels = _class_options(actor_id)
    prefix = "knowledge_create" if existing is None else f"knowledge_edit_{existing['id']}"
    is_edit = existing is not None
    title_default = str(existing["title"]) if is_edit else ""
    description_default = str(existing["description"]) if is_edit else ""
    subject_default = str(existing["subject"]) if is_edit else ""
    resource_type_default = str(existing["resource_type"]) if is_edit else "document"
    access_default = str(existing["access_type"]) if is_edit else "free"
    status_default = str(existing["status"]) if is_edit else "draft"
    class_default = (
        int(existing["class_id"])
        if is_edit and existing["class_id"] is not None
        else None
    )
    with st.form(f"{prefix}_form"):
        title = st.text_input("Tên học liệu", value=title_default, max_chars=150)
        description = st.text_area(
            "Mô tả", value=description_default, max_chars=4_000
        )
        subject = st.text_input("Môn học / chủ đề", value=subject_default, max_chars=120)
        type_col, access_col, class_col, status_col = st.columns(4)
        resource_type = type_col.selectbox(
            "Loại học liệu",
            options=list(_RESOURCE_TYPE_LABELS),
            index=list(_RESOURCE_TYPE_LABELS).index(resource_type_default),
            format_func=lambda value: _RESOURCE_TYPE_LABELS[value],
        )
        access_type = access_col.selectbox(
            "Quyền truy cập",
            options=list(_ACCESS_TYPE_LABELS),
            index=list(_ACCESS_TYPE_LABELS).index(access_default),
            format_func=lambda value: _ACCESS_TYPE_LABELS[value],
        )
        class_id = class_col.selectbox(
            "Phạm vi lớp",
            options=classes,
            index=classes.index(class_default) if class_default in classes else 0,
            format_func=lambda value: (
                "Mọi sinh viên"
                if value is None
                else class_labels.get(int(value), "Lớp không xác định")
            ),
        )
        status = status_col.selectbox(
            "Trạng thái",
            options=list(_RESOURCE_STATUS_LABELS),
            index=list(_RESOURCE_STATUS_LABELS).index(status_default),
            format_func=lambda value: _RESOURCE_STATUS_LABELS[value],
        )
        xp_col, gp_col = st.columns(2)
        required_xp = xp_col.number_input(
            "Ngưỡng XP",
            min_value=0,
            max_value=1_000_000_000,
            value=int(existing["required_xp"]) if is_edit else 0,
            step=10,
            help="Đặt bằng 0 nếu học liệu không mở khóa bằng XP.",
        )
        gp_cost = gp_col.number_input(
            "Giá GP",
            min_value=0,
            max_value=1_000_000_000,
            value=int(existing["gp_cost"]) if is_edit else 0,
            step=5,
            help="Đặt bằng 0 nếu học liệu không mở khóa bằng GP.",
        )
        uploaded_file = st.file_uploader(
            (
                "Thay tệp (để trống để giữ tệp hiện tại)"
                if is_edit
                else "Tệp học liệu (tối đa 20 MB)"
            ),
            type=["pdf", "docx", "pptx", "xlsx", "png", "jpg", "jpeg", "webp"],
            max_upload_size=20,
            key=f"{prefix}_file",
        )
        submitted = st.form_submit_button(
            "Lưu thay đổi" if is_edit else "Tải học liệu lên",
            type="primary",
        )
    if not submitted:
        return
    file_name = uploaded_file.name if uploaded_file else None
    mime_type = uploaded_file.type if uploaded_file else None
    file_data = uploaded_file.getvalue() if uploaded_file else None
    xp_requirement = int(required_xp) if access_type == "xp" else 0
    gp_price = int(gp_cost) if access_type == "gp" else 0
    try:
        if is_edit:
            knowledge_service.update_resource(
                actor_id,
                int(existing["id"]),
                title,
                description,
                subject,
                resource_type,
                access_type,
                xp_requirement,
                gp_price,
                class_id,
                status,
                file_name,
                mime_type,
                file_data,
            )
        else:
            if uploaded_file is None:
                raise ValueError("Chọn tệp học liệu trước khi tải lên.")
            knowledge_service.create_resource(
                actor_id,
                title,
                description,
                subject,
                resource_type,
                uploaded_file.name,
                uploaded_file.type,
                uploaded_file.getvalue(),
                access_type,
                xp_requirement,
                gp_price,
                class_id,
                status,
            )
    except (LookupError, PermissionError, ValueError, sqlite3.IntegrityError) as error:
        _handle_knowledge_error(error)
    else:
        _notify("Đã lưu thông tin học liệu.")


def _render_resource_filters(actor_id: int, role: str) -> list[sqlite3.Row]:
    prefix = f"knowledge_filter_{role}_{actor_id}"
    search_col, subject_col, type_col, access_col = st.columns(4)
    search = search_col.text_input("Tìm kiếm học liệu", key=f"{prefix}_search")
    subject = subject_col.text_input("Lọc theo môn học / chủ đề", key=f"{prefix}_subject")
    resource_type = type_col.selectbox(
        "Loại tài liệu",
        options=["all", *_RESOURCE_TYPE_LABELS],
        format_func=lambda value: (
            "Tất cả loại" if value == "all" else _RESOURCE_TYPE_LABELS[value]
        ),
        key=f"{prefix}_type",
    )
    access_type = access_col.selectbox(
        "Quyền truy cập",
        options=["all", *_ACCESS_TYPE_LABELS],
        format_func=lambda value: (
            "Tất cả quyền" if value == "all" else _ACCESS_TYPE_LABELS[value]
        ),
        key=f"{prefix}_access",
    )
    uploader = st.text_input("Người đăng", key=f"{prefix}_uploader")
    status = "all"
    if role in {"administrator", "teacher"}:
        status = st.selectbox(
            "Trạng thái học liệu",
            options=["all", *_RESOURCE_STATUS_LABELS],
            format_func=lambda value: (
                "Tất cả trạng thái"
                if value == "all"
                else _RESOURCE_STATUS_LABELS[value]
            ),
            key=f"{prefix}_status",
        )
    try:
        return knowledge_service.list_resources(
            actor_id,
            search=search,
            subject=subject,
            resource_type="" if resource_type == "all" else resource_type,
            uploader=uploader,
            access_type="" if access_type == "all" else access_type,
            status=status,
        )
    except (LookupError, PermissionError, ValueError) as error:
        _handle_knowledge_error(error)
        return []


@st.dialog("Xác nhận mở khóa học liệu")
def _confirm_resource_unlock(
    student_id: int, resource_id: int, title: str
) -> None:
    try:
        status = knowledge_service.get_resource_access_status(
            student_id, resource_id
        )
    except (LookupError, PermissionError, ValueError) as error:
        _handle_knowledge_error(error)
        return
    st.write(f"**{title}**")
    st.caption(
        f"Giá mở khóa: {status['gp_cost']} GP · "
        f"Số dư hiện tại: {status['total_gp']} GP"
    )
    if not status["can_unlock"]:
        st.error("Bạn không đủ GP để mở khóa học liệu này.")
        return
    if st.button(
        f"Xác nhận trừ {status['gp_cost']} GP",
        type="primary",
        key=f"knowledge_confirm_unlock_{resource_id}",
    ):
        try:
            knowledge_service.unlock_resource(student_id, resource_id)
        except (LookupError, PermissionError, ValueError) as error:
            _handle_knowledge_error(error)
        else:
            st.session_state[f"knowledge_selected_{student_id}"] = resource_id
            _notify("Đã mở khóa học liệu.")
    if st.button("Hủy", key=f"knowledge_cancel_unlock_{resource_id}"):
        st.rerun()


def _select_resource(user_id: int, resource_id: int) -> None:
    st.session_state[f"knowledge_selected_{user_id}"] = resource_id
    st.rerun()


def _render_resource_download(user_id: int, resource_id: int) -> None:
    try:
        download = knowledge_service.get_resource_download(user_id, resource_id)
    except (LookupError, PermissionError, ValueError) as error:
        st.warning(str(error))
        st.session_state.pop(f"knowledge_selected_{user_id}", None)
        return
    st.download_button(
        "Tải học liệu",
        data=download["data"],
        file_name=download["file_name"],
        mime=download["mime_type"],
        key=f"knowledge_download_{user_id}_{resource_id}",
        on_click=knowledge_service.record_resource_download,
        args=(user_id, resource_id),
        width="stretch",
    )


def _render_resource_cards(
    actor_id: int,
    role: str,
    resources: list[sqlite3.Row],
) -> None:
    if not resources:
        st.info("Chưa có học liệu phù hợp với bộ lọc.")
        return
    selected_key = f"knowledge_selected_{actor_id}"
    visible_ids = {int(resource["id"]) for resource in resources}
    if st.session_state.get(selected_key) not in visible_ids:
        st.session_state.pop(selected_key, None)

    with st.grid("auto", min_column_width=300, gap="small"):
        for resource in resources:
            resource_id = int(resource["id"])
            with st.container(border=True):
                st.image(
                    resource_art_path(str(resource["resource_type"])),
                    alt=(
                        "Ảnh bìa minh họa cho học liệu loại "
                        f"{_RESOURCE_TYPE_LABELS[resource['resource_type']]}"
                    ),
                    width="stretch",
                )
                st.badge(
                    _RESOURCE_TYPE_LABELS[resource["resource_type"]],
                    icon=_RESOURCE_TYPE_ICONS.get(
                        str(resource["resource_type"]),
                        ":material/insert_drive_file:",
                    ),
                    color="blue",
                )
                st.badge(
                    _ACCESS_TYPE_LABELS[resource["access_type"]],
                    icon=_ACCESS_TYPE_ICONS[resource["access_type"]],
                    color=_ACCESS_TYPE_COLORS[resource["access_type"]],
                )
                st.subheader(resource["title"])
                st.write(resource["description"] or "Chưa có mô tả.")
                class_scope = resource["class_name"] or "Mọi sinh viên"
                st.caption(
                    f"{_RESOURCE_TYPE_LABELS[resource['resource_type']]} · "
                    f"{resource['subject'] or 'Chưa phân loại'} · "
                    f"{_ACCESS_TYPE_LABELS[resource['access_type']]} · "
                    f"{class_scope}"
                )
                st.caption(
                    f"Người đăng: {resource['uploader_name']} · "
                    f"{resource['original_filename']} · "
                    f"{resource['file_size'] / (1024 * 1024):.2f} MB · "
                    f"Đăng {resource['created_at']}"
                )
                if role in {"administrator", "teacher"}:
                    st.caption(
                        f"{_RESOURCE_STATUS_LABELS[resource['status']]} · "
                        f"{resource['download_count']} lượt tải · "
                        f"{resource['unlock_count']} lượt mở khóa"
                    )
                    if st.button(
                        "Chọn để tải / xem trước",
                        key=f"knowledge_select_{actor_id}_{resource_id}",
                    ):
                        _select_resource(actor_id, resource_id)
                else:
                    access_type = str(resource["access_type"])
                    unlocked = bool(resource["is_unlocked"])
                    can_unlock = unlocked or access_type == "free"
                    if access_type == "xp":
                        can_unlock = unlocked or (
                            int(resource["viewer_total_xp"])
                            >= int(resource["required_xp"])
                        )
                        st.caption(
                            f"Cần {resource['required_xp']} XP · "
                            f"Bạn có {resource['viewer_total_xp']} XP"
                        )
                    elif access_type == "gp":
                        can_unlock = unlocked or (
                            int(resource["viewer_total_gp"]) >= int(resource["gp_cost"])
                        )
                        st.caption(
                            f"Giá {resource['gp_cost']} GP · "
                            f"Bạn có {resource['viewer_total_gp']} GP"
                        )
                    elif not unlocked:
                        st.caption("Không trừ XP hoặc GP.")
                    if not can_unlock:
                        st.button(
                            "Chưa đủ điều kiện",
                            key=f"knowledge_locked_{actor_id}_{resource_id}",
                            disabled=True,
                        )
                    elif access_type == "gp" and not unlocked:
                        if st.button(
                            f"Mở khóa — {resource['gp_cost']} GP",
                            key=f"knowledge_unlock_{actor_id}_{resource_id}",
                            type="primary",
                        ):
                            _confirm_resource_unlock(
                                actor_id, resource_id, str(resource["title"])
                            )
                    else:
                        if unlocked:
                            label = "Tải học liệu"
                        elif access_type == "free":
                            label = "Truy cập miễn phí"
                        else:
                            label = "Mở khóa bằng XP"
                        if st.button(
                            label,
                            key=f"knowledge_unlock_{actor_id}_{resource_id}",
                            type="primary",
                        ):
                            try:
                                knowledge_service.unlock_resource(
                                    actor_id, resource_id
                                )
                            except (LookupError, PermissionError, ValueError) as error:
                                _handle_knowledge_error(error)
                            else:
                                _select_resource(actor_id, resource_id)

    selected_id = st.session_state.get(selected_key)
    if selected_id is not None:
        st.subheader("Học liệu đã chọn")
        _render_resource_download(actor_id, int(selected_id))


def _render_student_resource_library(student_id: int) -> None:
    profile = quest_service.get_player_profile(student_id)
    xp_col, gp_col = st.columns(2)
    xp_col.metric("XP tích lũy", f"{profile['total_xp']} XP", border=True)
    gp_col.metric("Số dư", f"{profile['total_gp']} GP", border=True)
    st.caption(
        "XP chỉ dùng để kiểm tra điều kiện và không bị trừ. GP chỉ được trừ "
        "một lần sau khi xác nhận mở khóa."
    )
    render_mobile_tab_hint()
    browse_tab, history_tab = st.tabs(["Khám phá học liệu", "Đã mở khóa"])
    with browse_tab:
        resources = _render_resource_filters(student_id, "student")
        _render_resource_cards(student_id, "student", resources)
    with history_tab:
        history = knowledge_service.list_student_resource_unlocks(student_id)
        if history:
            st.dataframe(
                [
                    {
                        "Học liệu": row["title"],
                        "Chủ đề": row["subject"] or "Chưa phân loại",
                        "Cách mở khóa": _ACCESS_TYPE_LABELS[row["unlock_method"]],
                        "XP yêu cầu": row["required_xp"],
                        "GP đã trả": row["gp_paid"],
                        "Ngày mở khóa": row["unlocked_at"],
                        "Trạng thái hiện tại": _RESOURCE_STATUS_LABELS[row["status"]],
                    }
                    for row in history
                ],
                alt="Lịch sử học liệu đã mở khóa",
                hide_index=True,
            )
        else:
            st.info("Bạn chưa mở khóa học liệu nào.")


def _render_resource_management(actor_id: int, role: str) -> None:
    _render_ai_status()
    if role == "administrator":
        stats = knowledge_service.get_resource_stats(actor_id)
        columns = st.columns(4)
        columns[0].metric("Tổng học liệu", stats["resource_count"])
        columns[1].metric("Đã xuất bản", stats["published_count"])
        columns[2].metric("Lượt mở khóa", stats["unlock_count"])
        columns[3].metric("Lượt tải", stats["download_count"])
    render_mobile_tab_hint()
    library_tab, upload_tab, edit_tab = st.tabs(
        ["Danh mục học liệu", "Tải học liệu", "Chỉnh sửa / kiểm duyệt"]
    )
    with library_tab:
        resources = _render_resource_filters(actor_id, role)
        _render_resource_cards(actor_id, role, resources)
    with upload_tab:
        st.caption(
            "Tối đa 20 MB. Định dạng được kiểm tra bằng phần mở rộng, MIME và "
            "nội dung thực tế; hệ thống hiện chưa quét mã độc."
        )
        _resource_form(actor_id)
    with edit_tab:
        resources = knowledge_service.list_resources(actor_id, status="all")
        if not resources:
            st.info("Chưa có học liệu để chỉnh sửa.")
        else:
            resource_by_id = {int(row["id"]): row for row in resources}
            selected_id = st.selectbox(
                "Chọn học liệu",
                options=list(resource_by_id),
                format_func=lambda value: (
                    f"{resource_by_id[value]['title']} · "
                    f"{_RESOURCE_STATUS_LABELS[resource_by_id[value]['status']]}"
                ),
                key=f"knowledge_edit_select_{actor_id}",
            )
            _resource_form(
                actor_id,
                existing=resource_by_id[selected_id],
            )
            if role == "administrator" and st.button(
                "Xóa vĩnh viễn học liệu",
                key=f"knowledge_delete_{selected_id}",
            ):
                try:
                    knowledge_service.delete_resource(actor_id, selected_id)
                except (LookupError, PermissionError, ValueError) as error:
                    _handle_knowledge_error(error)
                else:
                    _notify("Đã xóa học liệu.")


def render() -> None:
    _render_notice()
    user_id = st.session_state.get(auth_service.SESSION_USER_ID_KEY)
    user = auth_service.get_current_user(user_id)
    if user is None:
        st.error("Vui lòng đăng nhập để mở Knowledge Store.")
        st.stop()

    render_page_banner(
        key="knowledge_store",
        eyebrow="Thư viện tri thức",
        title="Knowledge Store",
        description=(
            "Thư viện học liệu và Cửa hàng RPG là hai hệ thống riêng biệt; "
            "mỗi hệ thống giữ quyền truy cập và giao dịch độc lập."
        ),
        image="knowledge_library_pixel.png",
        image_alt="Thư viện pixel-art với các giá sách và quyển sách đang mở",
        pixel_art=True,
    )
    role = user["role"]
    if role == "administrator":
        render_mobile_tab_hint()
        library_tab, rpg_store_tab = st.tabs(
            ["Thư viện học liệu", "Cửa hàng RPG"]
        )
        with library_tab:
            _render_resource_management(int(user["id"]), role)
        with rpg_store_tab:
            _render_admin(int(user["id"]))
    elif role == "student":
        student_id = int(user["id"])
        render_mobile_tab_hint()
        library_tab, store_tab, inventory_tab, achievement_tab, history_tab = st.tabs(
            [
                "Thư viện học liệu",
                "Cửa hàng RPG",
                "Kho đồ",
                "Huy hiệu",
                "Lịch sử",
            ]
        )
        with library_tab:
            _render_student_resource_library(student_id)
        with store_tab:
            _render_store(student_id)
        with inventory_tab:
            _render_inventory(student_id)
        with achievement_tab:
            _render_achievements(student_id)
        with history_tab:
            _render_purchase_history(student_id)
            events = quest_service.list_store_inventory_events(student_id)
            if events:
                st.subheader("Lịch sử trang bị")
                st.dataframe(
                    [
                        {
                            "Vật phẩm": row["item_name"],
                            "Thao tác": (
                                "Đã trang bị"
                                if row["action"] == "equip"
                                else "Đã tháo"
                            ),
                            "Thời gian": row["created_at"],
                        }
                        for row in events
                    ],
                    alt="Lịch sử trang bị phần thưởng",
                    hide_index=True,
                )
    elif role == "teacher":
        render_mobile_tab_hint()
        library_tab, achievements_tab = st.tabs(
            ["Thư viện học liệu", "Thành tích lớp"]
        )
        with library_tab:
            _render_resource_management(int(user["id"]), role)
        with achievements_tab:
            _render_teacher_achievements(int(user["id"]))
    else:
        st.info(
            "Knowledge Store dành cho Student, Administrator và Teacher xem "
            "thành tích trong lớp được phân công."
        )
