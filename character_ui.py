from __future__ import annotations

from typing import Any

import streamlit as st

import character_art
import character_service


def asset_map(
    character: dict[str, Any],
    appearance: dict[str, str] | None = None,
) -> dict[str, str]:
    items = {item["id"]: item for item in character["items"]}
    assets_by_category = {}
    selected_appearance = (
        character["appearance"] if appearance is None else appearance
    )
    for category, item_id in selected_appearance.items():
        item = items.get(item_id)
        if item is None or item["category"] != category:
            raise ValueError("The saved character appearance refers to a missing item.")
        assets_by_category[category] = item["asset_key"]
    return assets_by_category


@st.cache_data(show_spinner=False)
def _render_thumbnail(
    asset_pairs: tuple[tuple[str, str], ...], category: str, asset_key: str
) -> bytes:
    return character_art.thumbnail_png(dict(asset_pairs), category, asset_key)


@st.cache_data(show_spinner=False)
def _render_character(asset_pairs: tuple[tuple[str, str], ...]) -> bytes:
    return character_art.render_character_png(dict(asset_pairs))


@st.cache_data(show_spinner=False)
def _render_stage(asset_pairs: tuple[tuple[str, str], ...], zoom: float) -> bytes:
    return character_art.render_character_stage_png(dict(asset_pairs), zoom)


def image_bytes(
    character: dict[str, Any],
    appearance: dict[str, str] | None = None,
    stage: bool = False,
    zoom: float = 1.0,
) -> bytes:
    assets = asset_map(character, appearance)
    if stage:
        return _render_stage(tuple(sorted(assets.items())), zoom=zoom)
    return _render_character(tuple(sorted(assets.items())))


def thumbnail_bytes(
    character: dict[str, Any], category: str, item: dict[str, Any]
) -> bytes:
    assets = asset_map(character, character_service.default_appearance())
    return _render_thumbnail(
        tuple(sorted(assets.items())),
        category,
        item["asset_key"],
    )


def render_avatar(
    character: dict[str, Any],
    width: int = 180,
    caption: str | None = None,
    stage: bool = False,
    appearance: dict[str, str] | None = None,
    zoom: float = 1.0,
) -> None:
    items = {item["id"]: item for item in character["items"]}
    selected_appearance = (
        character["appearance"] if appearance is None else appearance
    )
    outfit = [
        items[item_id]["name"]
        for category, item_id in selected_appearance.items()
        if category in {"top", "bottom", "shoes"} and item_id in items
    ]
    description = ", ".join(outfit) if outfit else "trang phục đã chọn"
    st.image(
        image_bytes(character, appearance, stage, zoom),
        width=width,
        caption=caption,
        alt=f"Nhân vật chibi cấp {character['level']} với {description}",
        output_format="PNG",
    )


def player_title(level: int) -> str:
    if level >= 10:
        return "Huyền thoại"
    if level >= 5:
        return "Nhà thám hiểm"
    return "Tân lữ khách"


def render_student_summary(user_id: int, compact: bool = False) -> dict[str, Any]:
    character = character_service.get_player_character(user_id)
    if compact:
        left, right = st.columns([1, 3])
        with left:
            render_avatar(character, width=105)
        with right:
            st.markdown(f"**{player_title(character['level'])} · Cấp {character['level']}**")
            st.caption(
                f"{character['total_xp']} XP · {character['total_gp']} GP"
            )
            badges = character["badges"]
            if badges:
                st.caption("Huy hiệu: " + " · ".join(badges))
    else:
        render_avatar(character, width=180)
        st.markdown(
            f"**{player_title(character['level'])} · Cấp {character['level']}**"
        )
        st.caption(f"{character['total_xp']} XP · {character['total_gp']} GP")
    return character


def render_quiz_leaderboard_characters(
    viewer_id: int,
    quiz_id: int,
    rows: list[dict[str, Any]],
    team_mode: bool,
) -> None:
    if team_mode:
        user_ids = list(
            dict.fromkeys(
                user_id
                for row in rows
                for user_id in row.get("member_user_ids", [])
            )
        )
    else:
        user_ids = [int(row["user_id"]) for row in rows]
    characters = character_service.list_quiz_participant_characters(
        viewer_id, quiz_id, user_ids[:100]
    )
    if not characters:
        return
    with st.expander("Nhân vật trong bảng xếp hạng", expanded=True):
        display_rows = rows[:12]
        for offset in range(0, len(display_rows), 4):
            batch = display_rows[offset : offset + 4]
            columns = st.columns(len(batch))
            for column, row in zip(columns, batch):
                with column:
                    if team_mode:
                        team_chars = [
                            characters[user_id]
                            for user_id in row.get("member_user_ids", [])
                            if user_id in characters
                        ][:3]
                        if team_chars:
                            avatar_cols = st.columns(len(team_chars))
                            for avatar_col, character in zip(avatar_cols, team_chars):
                                with avatar_col:
                                    render_avatar(character, width=72)
                        st.caption(f"#{row['rank']} · {row['name']}")
                        if team_chars:
                            st.caption(
                                " · ".join(
                                    f"Cấp {character['level']}"
                                    for character in team_chars
                                )
                            )
                    else:
                        character = characters.get(int(row["user_id"]))
                        if character is not None:
                            render_avatar(character, width=110)
                            st.caption(
                                f"Cấp {character['level']} · {character['total_xp']} XP"
                            )
                        st.caption(f"#{row['rank']} · {row['name']} · {row['score']} điểm")
        if len(rows) > 12:
            st.caption("Hiển thị nhân vật của 12 vị trí đầu bảng.")
