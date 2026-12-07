from __future__ import annotations

from html import escape
from pathlib import Path

import streamlit as st


_VISUALS_DIR = Path(__file__).resolve().parents[2] / "assets" / "visuals"
_GAME_VISUALS_DIR = (
    Path(__file__).resolve().parents[2] / "assets" / "games" / "quiz_battle"
)
_GAME_ART = {
    "quiz_battle": "quiz_battle_arena.png",
    "memory_match": "memory_chamber_pixel.png",
    "dungeon_challenge": "dungeon_corridor_pixel.png",
}
_RESOURCE_ART = {
    "document": "resource_document.png",
    "slides": "resource_slides.png",
    "worksheet": "resource_worksheet.png",
    "reference": "resource_reference.png",
    "image": "resource_image.png",
    "other": "resource_other.png",
}


def art_path(filename: str) -> str:
    candidate = _VISUALS_DIR / filename
    if not candidate.is_file() and filename == "quiz_battle_arena.png":
        candidate = _GAME_VISUALS_DIR / filename
    if candidate.is_file():
        return str(candidate)
    fallback = _VISUALS_DIR / "world_banner.png"
    if fallback.is_file():
        return str(fallback)
    raise FileNotFoundError(
        f"Visual asset {filename!r} and the default EDUQUEST artwork are missing."
    )


def game_art_path(game_type: str) -> str:
    return art_path(_GAME_ART.get(game_type, "world_banner.png"))


def resource_art_path(resource_type: str) -> str:
    return art_path(_RESOURCE_ART.get(resource_type, "resource_other.png"))


def render_sidebar_brand() -> None:
    with st.container(key="sidebar_brand"):
        image_column, copy_column = st.columns(
            [1, 2.8],
            gap="small",
            vertical_alignment="center",
        )
        with image_column:
            st.image(
                art_path("brand_mark.png"),
                width=44,
                alt="Biểu trưng EDUQUEST",
            )
        with copy_column:
            st.markdown("#### EDUQUEST")
            st.caption("HÀNH TRÌNH TRI THỨC")


def render_section_header(
    *,
    key: str,
    eyebrow: str,
    title: str,
    description: str,
    icon: str,
) -> None:
    with st.container(key=f"section_heading_{key}"):
        st.html(f'<div class="visual-kicker">{escape(eyebrow)}</div>')
        st.title(title, icon=icon)
        st.caption(description)


def render_page_banner(
    *,
    key: str,
    eyebrow: str,
    title: str,
    description: str,
    image: str,
    image_alt: str,
    pixel_art: bool = False,
) -> None:
    with st.container(key=f"page_banner_{key}"):
        copy_column, art_column = st.columns(
            [1.45, 1],
            gap="large",
            vertical_alignment="center",
        )
        with copy_column:
            st.html(f'<div class="visual-kicker">{escape(eyebrow)}</div>')
            st.title(title)
            st.write(description)
        with art_column:
            if pixel_art:
                with st.container(key=f"page_banner_pixel_art_{key}"):
                    st.image(art_path(image), alt=image_alt, width="stretch")
            else:
                st.image(
                    art_path(image),
                    alt=image_alt,
                    width="stretch",
                )


def render_mobile_tab_hint() -> None:
    st.html(
        '<div class="mobile-tab-hint">'
        "Trên điện thoại, vuốt ngang để xem thêm mục <span aria-hidden=\"true\">→</span>"
        "</div>"
    )
