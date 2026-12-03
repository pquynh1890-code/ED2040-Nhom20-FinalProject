from __future__ import annotations

import secrets
import sqlite3
from typing import Any

import streamlit as st

import achievement_service
import auth_service
import database
import quest_service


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


def render() -> None:
    _render_notice()
    user_id = st.session_state.get(auth_service.SESSION_USER_ID_KEY)
    user = auth_service.get_current_user(user_id)
    if user is None:
        st.error("Vui lòng đăng nhập để mở Knowledge Store.")
        st.stop()

    st.title("Knowledge Store", icon=":material/diamond:")
    st.caption(
        "Đổi GP nhận từ nhiệm vụ và trò chơi lấy phần thưởng; "
        "số dư, kho đồ và giao dịch được lưu trong SQLite."
    )
    role = user["role"]
    if role == "administrator":
        _render_admin(int(user["id"]))
    elif role == "student":
        student_id = int(user["id"])
        store_tab, inventory_tab, achievement_tab, history_tab = st.tabs(
            ["Cửa hàng", "Kho đồ", "Huy hiệu", "Lịch sử"]
        )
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
        _render_teacher_achievements(int(user["id"]))
    else:
        st.info(
            "Knowledge Store dành cho Student, Administrator và Teacher xem "
            "thành tích trong lớp được phân công."
        )
