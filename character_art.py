from __future__ import annotations

from io import BytesIO
import math
from pathlib import Path
import re
from typing import Callable

from PIL import Image, ImageDraw


IMAGE_SIZE = (384, 512)
_SCALE = 3
_ASSET_DIRECTORY = Path(__file__).parent / "assets" / "characters" / "layers"
_OUTLINE = (56, 42, 68, 255)
_INK = (68, 54, 77, 255)
_CREAM = (255, 246, 224, 255)
_PALE_GOLD = (255, 219, 136, 255)

_SKINS = {
    "skin_peach": ((255, 220, 188, 255), (230, 160, 128, 255), (255, 239, 216, 255)),
    "skin_amber": ((235, 181, 132, 255), (191, 119, 88, 255), (255, 218, 172, 255)),
    "skin_rose": ((255, 207, 198, 255), (220, 141, 147, 255), (255, 231, 221, 255)),
    "skin_mocha": ((196, 137, 108, 255), (145, 88, 76, 255), (232, 183, 142, 255)),
    "skin_olive": ((218, 190, 143, 255), (167, 127, 91, 255), (246, 220, 174, 255)),
    "skin_umber": ((153, 101, 82, 255), (108, 66, 68, 255), (199, 144, 108, 255)),
}
_HAIR_COLORS = {
    "hair_brown": ((100, 57, 69, 255), (63, 42, 63, 255), (221, 143, 100, 255)),
    "hair_blue": ((66, 106, 159, 255), (45, 59, 113, 255), (131, 203, 222, 255)),
    "hair_pink": ((190, 89, 134, 255), (125, 53, 105, 255), (255, 177, 182, 255)),
    "hair_black": ((53, 55, 79, 255), (35, 38, 63, 255), (151, 158, 194, 255)),
    "hair_blonde": ((239, 190, 94, 255), (190, 125, 66, 255), (255, 237, 165, 255)),
    "hair_silver": ((165, 176, 202, 255), (105, 120, 157, 255), (243, 244, 255, 255)),
    "hair_mint": ((82, 168, 147, 255), (49, 112, 115, 255), (174, 237, 205, 255)),
    "hair_auburn": ((151, 72, 60, 255), (99, 49, 59, 255), (238, 153, 98, 255)),
}
_TOP_PALETTES = {
    "top_tunic": ((51, 132, 119, 255), (35, 92, 96, 255), (173, 228, 194, 255), (255, 211, 132, 255)),
    "top_robe": ((101, 77, 161, 255), (64, 54, 121, 255), (192, 163, 246, 255), (255, 218, 130, 255)),
    "top_hoodie": ((218, 114, 94, 255), (164, 77, 84, 255), (255, 188, 151, 255), (255, 225, 175, 255)),
    "top_armor": ((181, 151, 87, 255), (119, 99, 77, 255), (255, 224, 151, 255), (255, 245, 204, 255)),
    "top_school_blazer": ((51, 73, 123, 255), (36, 48, 92, 255), (144, 174, 224, 255), (211, 75, 96, 255)),
    "top_sailor_uniform": ((244, 238, 222, 255), (191, 206, 220, 255), (255, 255, 247, 255), (62, 117, 179, 255)),
    "top_sports_jersey": ((77, 153, 174, 255), (46, 103, 137, 255), (150, 223, 219, 255), (255, 197, 92, 255)),
    "top_cardigan": ((200, 125, 147, 255), (143, 79, 119, 255), (255, 198, 202, 255), (255, 225, 157, 255)),
    "top_royal_dress": ((171, 82, 127, 255), (115, 55, 105, 255), (255, 174, 194, 255), (255, 220, 136, 255)),
    "top_alchemist_coat": ((221, 226, 220, 255), (145, 169, 169, 255), (255, 255, 239, 255), (91, 158, 145, 255)),
    "top_warrior_armor": ((132, 72, 76, 255), (88, 52, 72, 255), (222, 179, 125, 255), (255, 220, 143, 255)),
    "top_mage_robe": ((89, 68, 151, 255), (54, 49, 111, 255), (177, 154, 231, 255), (255, 220, 132, 255)),
    "top_archer_doublet": ((79, 119, 81, 255), (49, 84, 69, 255), (158, 189, 113, 255), (224, 184, 104, 255)),
    "top_healer_tunic": ((227, 224, 204, 255), (165, 169, 166, 255), (255, 250, 224, 255), (220, 182, 104, 255)),
}
_BOTTOM_PALETTES = {
    "bottom_trousers": ((67, 82, 132, 255), (42, 57, 101, 255), (139, 158, 211, 255)),
    "bottom_skirt": ((161, 78, 136, 255), (111, 54, 112, 255), (248, 160, 204, 255)),
    "bottom_shorts": ((70, 145, 164, 255), (48, 101, 132, 255), (152, 213, 211, 255)),
    "bottom_joggers": ((110, 108, 157, 255), (70, 72, 123, 255), (184, 176, 221, 255)),
    "bottom_leggings": ((69, 70, 105, 255), (45, 45, 77, 255), (139, 136, 180, 255)),
    "bottom_ranger": ((124, 101, 72, 255), (80, 68, 60, 255), (196, 159, 99, 255)),
    "bottom_long_skirt": ((74, 108, 155, 255), (49, 76, 123, 255), (147, 197, 219, 255)),
    "bottom_overalls": ((72, 126, 158, 255), (48, 83, 121, 255), (150, 198, 213, 255)),
    "bottom_warrior": ((112, 67, 76, 255), (70, 50, 67, 255), (191, 131, 109, 255)),
    "bottom_mage_robe": ((75, 58, 130, 255), (48, 44, 99, 255), (158, 143, 209, 255)),
    "bottom_archer_leggings": ((88, 106, 73, 255), (54, 74, 58, 255), (157, 165, 109, 255)),
    "bottom_healer": ((223, 218, 198, 255), (157, 159, 158, 255), (255, 245, 220, 255)),
}
_SHOE_COLORS = {
    "shoes_boots": ((132, 82, 67, 255), (83, 55, 61, 255), (218, 158, 105, 255)),
    "shoes_sneakers": ((244, 242, 229, 255), (181, 187, 198, 255), (116, 190, 204, 255)),
    "shoes_loafers": ((89, 78, 122, 255), (54, 51, 91, 255), (207, 168, 124, 255)),
    "shoes_high_tops": ((199, 91, 108, 255), (135, 57, 88, 255), (255, 211, 164, 255)),
    "shoes_sandals": ((193, 139, 81, 255), (125, 86, 67, 255), (255, 220, 152, 255)),
    "shoes_mary_janes": ((62, 65, 103, 255), (42, 42, 78, 255), (236, 191, 116, 255)),
    "shoes_mage_boots": ((97, 77, 163, 255), (58, 52, 119, 255), (186, 152, 242, 255)),
    "shoes_greaves": ((175, 168, 178, 255), (99, 99, 125, 255), (255, 221, 142, 255)),
    "shoes_warrior": ((139, 77, 64, 255), (76, 50, 59, 255), (231, 179, 111, 255)),
    "shoes_mage": ((96, 75, 157, 255), (56, 48, 111, 255), (205, 174, 255, 255)),
    "shoes_archer": ((101, 111, 68, 255), (56, 73, 55, 255), (189, 158, 97, 255)),
    "shoes_healer": ((231, 225, 203, 255), (154, 154, 147, 255), (224, 189, 115, 255)),
}
_ACCESSORY_COLORS = {
    "hat_wizard": (107, 81, 166, 255),
    "hat_crown": (234, 187, 73, 255),
    "hat_beret": (184, 76, 107, 255),
    "hat_academy": (56, 87, 140, 255),
    "hat_flower": (117, 155, 112, 255),
    "hat_mage_hood": (83, 69, 143, 255),
    "glasses_round": (81, 72, 110, 255),
    "glasses_star": (175, 112, 66, 255),
    "glasses_moon": (82, 119, 158, 255),
    "bag_satchel": (148, 91, 61, 255),
    "bag_backpack": (62, 128, 113, 255),
    "bag_blossom": (184, 91, 135, 255),
    "necklace_pearl": (245, 225, 183, 255),
    "necklace_moon": (111, 101, 180, 255),
    "necklace_gem": (174, 74, 111, 255),
    "wings_fairy": (173, 222, 232, 220),
    "wings_phoenix": (236, 139, 94, 240),
    "wings_moon": (177, 165, 230, 230),
    "hair_accessory_bow": (211, 91, 129, 255),
    "hair_accessory_flower": (226, 130, 137, 255),
    "hair_accessory_ribbon": (87, 158, 147, 255),
    "hair_accessory_tiara": (237, 195, 91, 255),
    "accessory_scarf": (196, 73, 88, 255),
    "accessory_star": (255, 212, 113, 255),
    "accessory_charm": (112, 149, 183, 255),
}
_FACE_SHAPES = {"face_round", "face_heart", "face_oval", "face_diamond", "face_soft_square"}
_HAIR_STYLES = {
    "hair_short", "hair_long", "hair_curly", "hair_bob", "hair_ponytail",
    "hair_twintails", "hair_braid", "hair_bun", "hair_wavy", "hair_side_swept",
}
_EYE_STYLES = {"eyes_shine", "eyes_soft", "eyes_star", "eyes_cat", "eyes_wink", "eyes_sapphire"}
_MOUTH_STYLES = {"mouth_smile", "mouth_neutral", "mouth_cat", "mouth_open", "mouth_pout", "mouth_laugh"}
_EXPRESSIONS = {"expression_joy", "expression_calm", "expression_confident", "expression_shy", "expression_surprised"}
_CATEGORY_PREFIXES = {
    "style": "style_", "eyes": "eyes_", "mouth": "mouth_", "expression": "expression_",
    "top": "top_", "bottom": "bottom_", "shoes": "shoes_", "hat": "hat_",
    "glasses": "glasses_", "bag": "bag_", "accessory": "accessory_",
    "necklace": "necklace_", "wings": "wings_", "hair_accessory": "hair_accessory_",
    "armor": "armor_", "gloves": "gloves_", "belt": "belt_",
    "weapon": "weapon_", "effect": "effect_",
}


class _Painter:
    def __init__(self) -> None:
        self.image = Image.new(
            "RGBA",
            (IMAGE_SIZE[0] * _SCALE, IMAGE_SIZE[1] * _SCALE),
            (0, 0, 0, 0),
        )
        self.draw = ImageDraw.Draw(self.image)

    def _box(self, box: tuple[float, float, float, float]) -> tuple[int, int, int, int]:
        return tuple(round(value * _SCALE) for value in box)

    def _points(self, points: list[tuple[float, float]]) -> list[tuple[int, int]]:
        return [(round(x * _SCALE), round(y * _SCALE)) for x, y in points]

    def ellipse(
        self,
        box: tuple[float, float, float, float],
        fill: tuple[int, int, int, int] | None = None,
        outline: tuple[int, int, int, int] | None = None,
        width: float = 2,
    ) -> None:
        self.draw.ellipse(
            self._box(box),
            fill=fill,
            outline=outline,
            width=max(1, round(width * _SCALE)),
        )

    def rounded_rectangle(
        self,
        box: tuple[float, float, float, float],
        radius: float,
        fill: tuple[int, int, int, int] | None = None,
        outline: tuple[int, int, int, int] | None = None,
        width: float = 2,
    ) -> None:
        self.draw.rounded_rectangle(
            self._box(box),
            radius=round(radius * _SCALE),
            fill=fill,
            outline=outline,
            width=max(1, round(width * _SCALE)),
        )

    def line(
        self,
        points: list[tuple[float, float]],
        fill: tuple[int, int, int, int],
        width: float = 3,
    ) -> None:
        self.draw.line(
            self._points(points),
            fill=fill,
            width=max(1, round(width * _SCALE)),
            joint="curve",
        )

    def arc(
        self,
        box: tuple[float, float, float, float],
        start: float,
        end: float,
        fill: tuple[int, int, int, int],
        width: float = 3,
    ) -> None:
        self.draw.arc(
            self._box(box),
            start=start,
            end=end,
            fill=fill,
            width=max(1, round(width * _SCALE)),
        )

    def path(
        self,
        commands: list[tuple],
        fill: tuple[int, int, int, int] | None = None,
        outline: tuple[int, int, int, int] | None = _OUTLINE,
        width: float = 2,
    ) -> None:
        points: list[tuple[float, float]] = []
        current = (0.0, 0.0)
        start = current
        closed = False
        for command in commands:
            op = command[0]
            if op == "M":
                current = (float(command[1]), float(command[2]))
                start = current
                points.append(current)
            elif op == "L":
                current = (float(command[1]), float(command[2]))
                points.append(current)
            elif op == "C":
                p0 = current
                p1 = (float(command[1]), float(command[2]))
                p2 = (float(command[3]), float(command[4]))
                p3 = (float(command[5]), float(command[6]))
                for step in range(1, 13):
                    t = step / 12
                    u = 1 - t
                    points.append(
                        (
                            u**3 * p0[0] + 3 * u**2 * t * p1[0]
                            + 3 * u * t**2 * p2[0] + t**3 * p3[0],
                            u**3 * p0[1] + 3 * u**2 * t * p1[1]
                            + 3 * u * t**2 * p2[1] + t**3 * p3[1],
                        )
                    )
                current = p3
            elif op == "Q":
                p0 = current
                p1 = (float(command[1]), float(command[2]))
                p2 = (float(command[3]), float(command[4]))
                for step in range(1, 13):
                    t = step / 12
                    u = 1 - t
                    points.append(
                        (
                            u**2 * p0[0] + 2 * u * t * p1[0] + t**2 * p2[0],
                            u**2 * p0[1] + 2 * u * t * p1[1] + t**2 * p2[1],
                        )
                    )
                current = p2
            elif op == "Z":
                closed = True
                current = start
        if not points:
            return
        scaled = self._points(points)
        if fill is not None:
            self.draw.polygon(scaled, fill=fill)
        if outline is not None:
            stroke = scaled + ([scaled[0]] if closed else [])
            self.draw.line(
                stroke,
                fill=outline,
                width=max(1, round(width * _SCALE)),
                joint="curve",
            )

    def star(
        self,
        center: tuple[float, float],
        radius: float,
        fill: tuple[int, int, int, int] | None,
        outline: tuple[int, int, int, int] | None = None,
        points: int = 5,
    ) -> None:
        x, y = center
        vertices = []
        for index in range(points * 2):
            angle = -math.pi / 2 + math.pi * index / points
            size = radius if index % 2 == 0 else radius * 0.44
            vertices.append((x + math.cos(angle) * size, y + math.sin(angle) * size))
        commands = [("M", *vertices[0])]
        commands.extend(("L", *vertex) for vertex in vertices[1:])
        commands.append(("Z",))
        self.path(commands, fill, outline, 1.4)

    def finish(self) -> Image.Image:
        return self.image.resize(IMAGE_SIZE, Image.Resampling.LANCZOS)


def _filled_path(
    painter: _Painter,
    points: list[tuple],
    fill: tuple[int, int, int, int],
    outline: tuple[int, int, int, int] = _OUTLINE,
    width: float = 2.2,
) -> None:
    painter.path(points, fill=fill, outline=outline, width=width)


def _draw_body(
    painter: _Painter,
    skin: tuple[int, int, int, int],
    shadow: tuple[int, int, int, int],
    highlight: tuple[int, int, int, int],
    face_shape: str,
) -> None:
    _filled_path(
        painter,
        [("M", 155, 320), ("C", 149, 353, 151, 392, 156, 415),
         ("C", 160, 427, 180, 430, 185, 415), ("L", 194, 350),
         ("L", 194, 321), ("Z",)],
        skin,
    )
    _filled_path(
        painter,
        [("M", 190, 321), ("L", 190, 350), ("L", 199, 415),
         ("C", 204, 430, 224, 427, 228, 415), ("C", 233, 392, 235, 353, 229, 320),
         ("Z",)],
        skin,
    )
    painter.path([("M", 164, 342), ("C", 159, 369, 161, 397, 164, 409)],
                 outline=highlight, width=3)
    painter.path([("M", 218, 343), ("C", 223, 370, 221, 397, 218, 409)],
                 outline=shadow, width=3)
    _filled_path(
        painter,
        [("M", 144, 230), ("C", 126, 238, 116, 258, 107, 283),
         ("L", 96, 310), ("C", 95, 322, 106, 328, 115, 320),
         ("L", 136, 288), ("L", 160, 256), ("Z",)],
        skin,
    )
    _filled_path(
        painter,
        [("M", 240, 230), ("C", 258, 238, 268, 258, 277, 283),
         ("L", 288, 310), ("C", 289, 322, 278, 328, 269, 320),
         ("L", 248, 288), ("L", 224, 256), ("Z",)],
        skin,
    )
    painter.ellipse((91, 304, 119, 334), skin, _OUTLINE, 2.8)
    painter.ellipse((265, 304, 293, 334), skin, _OUTLINE, 2.8)
    painter.path([("M", 103, 315), ("Q", 107, 320, 112, 318)], outline=shadow, width=2)
    painter.path([("M", 271, 318), ("Q", 276, 320, 281, 315)], outline=shadow, width=2)
    _filled_path(
        painter,
        [("M", 164, 181), ("C", 166, 207, 165, 229, 159, 246),
         ("C", 173, 260, 211, 260, 225, 246), ("C", 219, 226, 218, 204, 220, 181),
         ("Z",)],
        skin,
    )
    painter.path([("M", 173, 197), ("C", 178, 207, 207, 207, 212, 197)],
                 outline=shadow, width=2.2)
    painter.ellipse((91, 91, 132, 147), skin, _OUTLINE, 3)
    painter.ellipse((253, 91, 294, 147), skin, _OUTLINE, 3)
    painter.ellipse((101, 104, 124, 135), shadow, None)
    painter.ellipse((261, 104, 284, 135), shadow, None)

    if face_shape == "face_heart":
        head = [
            ("M", 192, 25), ("C", 246, 25, 281, 66, 279, 119),
            ("C", 276, 163, 249, 191, 224, 207),
            ("C", 207, 218, 197, 224, 192, 226),
            ("C", 187, 224, 177, 218, 160, 207),
            ("C", 135, 191, 108, 163, 105, 119),
            ("C", 103, 66, 138, 25, 192, 25), ("Z",),
        ]
    elif face_shape == "face_oval":
        head = [
            ("M", 192, 24), ("C", 239, 24, 268, 63, 270, 116),
            ("C", 272, 171, 242, 211, 192, 221),
            ("C", 142, 211, 112, 171, 114, 116),
            ("C", 116, 63, 145, 24, 192, 24), ("Z",),
        ]
    elif face_shape == "face_diamond":
        head = [
            ("M", 192, 24), ("C", 242, 31, 277, 72, 278, 116),
            ("C", 278, 147, 259, 179, 238, 198),
            ("C", 222, 213, 206, 222, 192, 224),
            ("C", 178, 222, 162, 213, 146, 198),
            ("C", 125, 179, 106, 147, 106, 116),
            ("C", 107, 72, 142, 31, 192, 24), ("Z",),
        ]
    elif face_shape == "face_soft_square":
        head = [
            ("M", 163, 27), ("C", 180, 21, 204, 21, 221, 27),
            ("C", 258, 39, 279, 72, 278, 119),
            ("C", 277, 166, 254, 198, 226, 212),
            ("C", 206, 222, 178, 222, 158, 212),
            ("C", 130, 198, 107, 166, 106, 119),
            ("C", 105, 72, 126, 39, 163, 27), ("Z",),
        ]
    else:
        head = [
            ("M", 192, 23), ("C", 243, 23, 279, 62, 279, 116),
            ("C", 279, 169, 245, 207, 192, 221),
            ("C", 139, 207, 105, 169, 105, 116),
            ("C", 105, 62, 141, 23, 192, 23), ("Z",),
        ]
    _filled_path(painter, head, skin, _OUTLINE, 3)
    painter.path(
        [("M", 123, 132), ("C", 128, 171, 151, 194, 177, 204)],
        outline=highlight,
        width=4,
    )
    painter.path(
        [("M", 263, 132), ("C", 257, 168, 239, 190, 218, 199)],
        outline=shadow,
        width=3,
    )
    painter.ellipse((133, 87, 153, 107), (255, 232, 209, 130), None)
    painter.ellipse((231, 87, 251, 107), (255, 232, 209, 130), None)


def _draw_hair_back(
    painter: _Painter, style: str, colors: tuple[tuple[int, int, int, int], ...]
) -> None:
    base, shade, shine = colors
    if style in {"hair_long", "hair_wavy"}:
        commands = [
            ("M", 112, 104), ("C", 101, 50, 137, 16, 192, 15),
            ("C", 247, 16, 283, 50, 272, 104),
            ("C", 284, 150, 271, 202, 278, 248),
            ("C", 280, 273, 260, 282, 244, 262),
            ("C", 225, 237, 230, 197, 236, 166),
            ("C", 207, 190, 174, 190, 147, 166),
            ("C", 153, 205, 158, 241, 140, 266),
            ("C", 124, 284, 104, 272, 108, 246),
            ("C", 115, 201, 100, 152, 112, 104), ("Z",),
        ]
        _filled_path(painter, commands, base)
        painter.path([("M", 119, 102), ("C", 115, 154, 134, 185, 121, 245)],
                     outline=shine, width=3.5)
        painter.path([("M", 263, 100), ("C", 270, 147, 250, 188, 265, 250)],
                     outline=shade, width=4)
        if style == "hair_wavy":
            painter.path([("M", 116, 198), ("C", 144, 213, 106, 242, 130, 264)],
                         outline=shine, width=5)
            painter.path([("M", 267, 197), ("C", 239, 213, 278, 242, 254, 264)],
                         outline=shine, width=5)
    elif style == "hair_ponytail":
        _filled_path(
            painter,
            [("M", 241, 69), ("C", 285, 53, 301, 82, 286, 115),
             ("C", 275, 136, 289, 156, 273, 179), ("C", 255, 201, 235, 175, 251, 147),
             ("C", 263, 122, 238, 111, 241, 69), ("Z",)],
            base,
        )
        painter.path([("M", 273, 88), ("C", 278, 118, 258, 145, 265, 166)],
                     outline=shine, width=4)
    elif style == "hair_twintails":
        for side in (-1, 1):
            if side < 0:
                cmds = [("M", 134, 76), ("C", 100, 70, 89, 103, 105, 134),
                        ("C", 116, 154, 95, 185, 112, 222), ("C", 126, 252, 149, 239, 145, 211),
                        ("C", 141, 181, 161, 137, 147, 102), ("Z",)]
            else:
                cmds = [("M", 250, 76), ("C", 284, 70, 295, 103, 279, 134),
                        ("C", 268, 154, 289, 185, 272, 222), ("C", 258, 252, 235, 239, 239, 211),
                        ("C", 243, 181, 223, 137, 236, 102), ("Z",)]
            _filled_path(painter, cmds, base)
            painter.path(
                [("M", 110 if side < 0 else 274, 118),
                 ("Q", 130 if side < 0 else 254, 165, 110 if side < 0 else 274, 198)],
                outline=shine,
                width=4,
            )
    elif style == "hair_braid":
        _filled_path(
            painter,
            [("M", 109, 89), ("C", 112, 34, 153, 15, 194, 17),
             ("C", 243, 18, 279, 51, 274, 104), ("C", 281, 153, 264, 196, 256, 218),
             ("C", 247, 237, 270, 245, 260, 259), ("C", 248, 277, 229, 264, 236, 246),
             ("C", 242, 229, 225, 219, 233, 201), ("L", 241, 167),
             ("C", 209, 188, 171, 184, 145, 162), ("C", 154, 202, 149, 234, 133, 259),
             ("C", 116, 277, 99, 264, 104, 244), ("C", 114, 201, 98, 144, 109, 89), ("Z",)],
            base,
        )
        for y in (222, 238, 253):
            painter.ellipse((238, y - 10, 260, y + 7), shine, shade, 1.5)
    elif style == "hair_bun":
        painter.ellipse((219, 3, 283, 64), base, _OUTLINE, 2.5)
        painter.path([("M", 235, 18), ("C", 251, 7, 267, 19, 269, 34)],
                     outline=shine, width=4)
    elif style == "hair_side_swept":
        _filled_path(
            painter,
            [("M", 106, 94), ("C", 99, 39, 145, 14, 192, 16),
             ("C", 245, 17, 282, 52, 275, 104), ("C", 281, 141, 272, 178, 260, 201),
             ("C", 248, 220, 231, 212, 235, 185), ("C", 241, 148, 229, 125, 208, 111),
             ("C", 185, 92, 157, 104, 140, 130), ("C", 128, 153, 112, 141, 106, 94), ("Z",)],
            base,
        )
    elif style == "hair_curly":
        for box in ((104, 57, 158, 117), (126, 22, 184, 82), (168, 13, 222, 77),
                    (207, 23, 262, 86), (236, 59, 281, 120), (104, 115, 139, 184),
                    (245, 113, 280, 182)):
            painter.ellipse(box, base, _OUTLINE, 2.5)
        for box in ((129, 34, 168, 77), (177, 23, 217, 67), (220, 40, 250, 76)):
            painter.arc(box, 195, 330, shine, 3.5)
    elif style == "hair_bob":
        _filled_path(
            painter,
            [("M", 108, 93), ("C", 105, 37, 143, 15, 192, 15),
             ("C", 241, 15, 279, 39, 276, 93), ("C", 280, 128, 277, 176, 256, 202),
             ("C", 244, 217, 225, 208, 229, 184), ("L", 232, 127),
             ("C", 211, 147, 174, 146, 151, 128), ("L", 149, 184),
             ("C", 151, 209, 132, 219, 121, 202), ("C", 105, 177, 102, 129, 108, 93), ("Z",)],
            base,
        )
    else:
        _filled_path(
            painter,
            [("M", 108, 92), ("C", 106, 37, 145, 14, 192, 15),
             ("C", 239, 14, 278, 39, 276, 92), ("C", 280, 134, 263, 173, 244, 184),
             ("C", 225, 168, 208, 156, 192, 156), ("C", 176, 156, 159, 168, 140, 184),
             ("C", 121, 173, 104, 134, 108, 92), ("Z",)],
            base,
        )
    painter.path([("M", 130, 70), ("C", 149, 32, 180, 27, 204, 30)],
                 outline=shine, width=4)


def _draw_hair_front(
    painter: _Painter, style: str, colors: tuple[tuple[int, int, int, int], ...]
) -> None:
    base, shade, shine = colors
    if style == "hair_curly":
        for box in ((106, 40, 154, 96), (132, 15, 183, 78), (172, 11, 222, 75),
                    (210, 24, 258, 82), (239, 50, 279, 100)):
            painter.ellipse(box, base, _OUTLINE, 2.2)
        fringe = [("M", 111, 80), ("C", 127, 73, 129, 107, 147, 106),
                  ("C", 166, 106, 161, 80, 180, 82), ("C", 197, 83, 194, 110, 211, 107),
                  ("C", 230, 104, 226, 77, 248, 79), ("L", 272, 101),
                  ("L", 260, 120), ("L", 126, 120), ("Z",)]
    elif style == "hair_side_swept":
        fringe = [("M", 108, 105), ("C", 112, 56, 133, 22, 182, 16),
                  ("C", 222, 12, 258, 33, 275, 76), ("L", 266, 109),
                  ("C", 231, 92, 196, 85, 162, 100), ("C", 140, 110, 122, 132, 109, 145), ("Z",)]
    elif style == "hair_ponytail":
        fringe = [("M", 108, 105), ("C", 109, 52, 140, 17, 192, 15),
                  ("C", 244, 16, 274, 51, 276, 101), ("L", 260, 113),
                  ("C", 244, 93, 231, 90, 215, 108), ("C", 197, 126, 184, 87, 165, 99),
                  ("C", 147, 112, 129, 97, 116, 119), ("Z",)]
    elif style == "hair_twintails":
        fringe = [("M", 108, 104), ("C", 110, 49, 143, 15, 192, 15),
                  ("C", 242, 15, 274, 49, 276, 104), ("L", 262, 116),
                  ("C", 247, 93, 231, 108, 216, 112), ("C", 199, 117, 202, 91, 187, 93),
                  ("C", 169, 92, 170, 114, 151, 113), ("C", 137, 111, 124, 94, 115, 117), ("Z",)]
    elif style == "hair_braid":
        fringe = [("M", 108, 104), ("C", 109, 53, 141, 17, 192, 15),
                  ("C", 245, 15, 274, 50, 276, 102), ("L", 260, 118),
                  ("C", 244, 91, 229, 100, 214, 113), ("C", 197, 127, 184, 91, 168, 105),
                  ("C", 150, 118, 133, 94, 116, 119), ("Z",)]
    else:
        bangs = {
            "hair_short": (106, 115, 109, 92),
            "hair_long": (107, 115, 112, 84),
            "hair_bob": (106, 118, 111, 92),
            "hair_bun": (107, 115, 112, 90),
            "hair_wavy": (107, 117, 109, 89),
        }[style]
        fringe = [
            ("M", 108, 104), ("C", bangs[0], 53, 143, 15, 192, 15),
            ("C", 242, 15, 276, 50, 276, 102), ("L", 262, bangs[1]),
            ("C", 245, 96, 234, bangs[3], 216, 108),
            ("C", 197, 124, 187, 89, 170, 104),
            ("C", 150, 121, 132, 91, 116, bangs[2]), ("Z",),
        ]
    _filled_path(painter, fringe, base, _OUTLINE, 2.5)
    painter.path([("M", 132, 52), ("C", 151, 27, 181, 21, 199, 27)],
                 outline=shine, width=4)
    painter.path([("M", 240, 51), ("C", 257, 67, 260, 79, 263, 92)],
                 outline=shade, width=2.5)
    if style == "hair_bun":
        painter.ellipse((218, 1, 282, 64), base, _OUTLINE, 2.5)
        painter.arc((231, 9, 273, 49), 200, 330, shine, 4)
    if style == "hair_twintails":
        painter.ellipse((105, 77, 126, 103), (216, 103, 130, 255), _OUTLINE, 2)
        painter.ellipse((258, 77, 279, 103), (216, 103, 130, 255), _OUTLINE, 2)


def _draw_eyes(painter: _Painter, style: str) -> None:
    iris = {
        "eyes_shine": (95, 145, 172, 255),
        "eyes_soft": (104, 112, 153, 255),
        "eyes_star": (151, 104, 177, 255),
        "eyes_cat": (82, 153, 138, 255),
        "eyes_wink": (83, 132, 171, 255),
        "eyes_sapphire": (65, 101, 177, 255),
    }[style]
    if style == "eyes_wink":
        painter.ellipse((143, 100, 182, 151), _CREAM, _OUTLINE, 2.5)
        painter.ellipse((151, 108, 175, 146), iris, None)
        painter.ellipse((156, 112, 165, 123), (255, 255, 255, 255), None)
        painter.path([("M", 207, 129), ("C", 219, 116, 231, 116, 243, 128)],
                     outline=_OUTLINE, width=4)
        painter.path([("M", 207, 123), ("L", 204, 118)], outline=_OUTLINE, width=2)
        return
    for x in (143, 205):
        if style == "eyes_soft":
            painter.path(
                [("M", x, 127), ("C", x + 7, 94, x + 35, 94, x + 40, 127),
                 ("C", x + 30, 144, x + 12, 145, x, 127), ("Z",)],
                fill=_CREAM,
                outline=_OUTLINE,
                width=2.4,
            )
            painter.ellipse((x + 11, 107, x + 31, 139), iris, None)
        elif style == "eyes_cat":
            painter.path(
                [("M", x - 1, 128), ("C", x + 11, 98, x + 31, 95, x + 41, 118),
                 ("C", x + 31, 145, x + 12, 148, x - 1, 128), ("Z",)],
                fill=_CREAM,
                outline=_OUTLINE,
                width=3,
            )
            painter.ellipse((x + 13, 106, x + 28, 140), iris, None)
            painter.ellipse((x + 18, 107, x + 24, 137), _OUTLINE, None)
        else:
            height = 55 if style in {"eyes_sapphire", "eyes_shine"} else 48
            painter.ellipse((x, 97, x + 40, 97 + height), _CREAM, _OUTLINE, 2.5)
            painter.ellipse((x + 8, 106, x + 32, 145), iris, None)
            painter.ellipse((x + 12, 110, x + 27, 141), _OUTLINE, None)
            painter.ellipse((x + 14, 111, x + 23, 122), (255, 255, 255, 255), None)
            painter.ellipse((x + 25, 129, x + 30, 135), (255, 255, 255, 215), None)
        painter.path([("M", x - 2, 107), ("C", x + 5, 92, x + 28, 89, x + 41, 102)],
                     outline=_OUTLINE, width=3)
        if style == "eyes_star":
            painter.star((x + 21, 127), 8, _PALE_GOLD, points=5)
        elif style == "eyes_shine":
            painter.ellipse((x + 5, 120, x + 10, 125), (255, 201, 208, 255), None)
    if style in {"eyes_shine", "eyes_sapphire"}:
        painter.path([("M", 145, 92), ("C", 155, 82, 168, 83, 178, 91)],
                     outline=(123, 74, 93, 255), width=2.4)
        painter.path([("M", 207, 91), ("C", 217, 83, 230, 82, 240, 92)],
                     outline=(123, 74, 93, 255), width=2.4)


def _draw_mouth(painter: _Painter, style: str) -> None:
    color = (141, 62, 87, 255)
    if style == "mouth_neutral":
        painter.path([("M", 183, 164), ("Q", 192, 167, 201, 164)], outline=color, width=3.5)
    elif style == "mouth_cat":
        painter.path([("M", 181, 157), ("L", 192, 164), ("L", 203, 157)],
                     outline=color, width=3)
        painter.path([("M", 181, 164), ("C", 184, 179, 200, 179, 203, 164)],
                     outline=color, width=3)
        painter.path([("M", 174, 161), ("L", 181, 164)], outline=color, width=2)
        painter.path([("M", 203, 164), ("L", 210, 161)], outline=color, width=2)
    elif style == "mouth_open":
        painter.ellipse((183, 154, 201, 177), (129, 50, 75, 255), color, 2)
        painter.ellipse((187, 166, 198, 174), (235, 112, 133, 255), None)
    elif style == "mouth_pout":
        painter.path(
            [("M", 181, 163), ("C", 184, 153, 190, 158, 192, 162),
             ("C", 194, 158, 200, 153, 203, 163), ("C", 199, 172, 185, 172, 181, 163)],
            fill=(165, 74, 96, 255),
            outline=color,
            width=2,
        )
    elif style == "mouth_laugh":
        painter.path(
            [("M", 178, 155), ("C", 185, 161, 199, 161, 206, 155),
             ("C", 205, 176, 180, 181, 178, 155), ("Z",)],
            fill=(146, 50, 78, 255),
            outline=color,
            width=2.2,
        )
        painter.path([("M", 182, 159), ("C", 189, 164, 197, 164, 202, 159)],
                     outline=(255, 227, 220, 255), width=3)
    else:
        painter.path(
            [("M", 179, 159), ("C", 184, 168, 200, 168, 205, 159)],
            outline=color,
            width=3.5,
        )
        painter.path([("M", 184, 169), ("C", 190, 175, 197, 175, 201, 169)],
                     outline=(203, 105, 121, 255), width=2)


def _draw_expression(painter: _Painter, expression: str) -> None:
    blush = (246, 124, 143, 145)
    if expression in {"expression_joy", "expression_shy"}:
        painter.ellipse((122, 144, 145, 155), blush, None)
        painter.ellipse((239, 144, 262, 155), blush, None)
    if expression == "expression_joy":
        painter.path([("M", 146, 90), ("C", 153, 85, 163, 85, 170, 89)],
                     outline=(119, 71, 83, 255), width=2.2)
        painter.path([("M", 214, 89), ("C", 221, 85, 231, 85, 238, 90)],
                     outline=(119, 71, 83, 255), width=2.2)
        painter.star((131, 103), 4, _PALE_GOLD)
        painter.star((251, 102), 4, _PALE_GOLD)
    elif expression == "expression_calm":
        painter.path([("M", 146, 91), ("Q", 157, 86, 168, 90)],
                     outline=(125, 82, 89, 255), width=2)
        painter.path([("M", 216, 90), ("Q", 227, 86, 238, 91)],
                     outline=(125, 82, 89, 255), width=2)
        painter.ellipse((130, 149, 136, 152), (236, 129, 137, 160), None)
        painter.ellipse((248, 149, 254, 152), (236, 129, 137, 160), None)
    elif expression == "expression_confident":
        painter.path([("M", 144, 87), ("L", 166, 92)], outline=_OUTLINE, width=3)
        painter.path([("M", 217, 92), ("L", 239, 87)], outline=_OUTLINE, width=3)
        painter.star((132, 122), 4.5, (255, 224, 135, 255))
    elif expression == "expression_shy":
        for x in (128, 138, 246, 256):
            painter.line([(x, 146), (x + 2, 150)], (192, 87, 110, 190), 2)
        painter.ellipse((120, 155, 127, 158), (215, 104, 122, 175), None)
        painter.ellipse((257, 155, 264, 158), (215, 104, 122, 175), None)
    elif expression == "expression_surprised":
        painter.path([("M", 145, 86), ("Q", 156, 77, 168, 85)],
                     outline=_OUTLINE, width=2.8)
        painter.path([("M", 216, 85), ("Q", 228, 77, 239, 86)],
                     outline=_OUTLINE, width=2.8)
        painter.ellipse((119, 101, 129, 113), (145, 204, 222, 255), None)
        painter.ellipse((254, 101, 264, 113), (145, 204, 222, 255), None)


def _draw_top(painter: _Painter, item: str) -> None:
    base, shade, light, trim = _TOP_PALETTES[item]
    hem = 362 if item in {"top_mage_robe", "top_healer_tunic"} else (
        354 if item in {"top_robe", "top_alchemist_coat"} else 340
    )
    torso = [
        ("M", 150, 220), ("C", 163, 210, 176, 213, 192, 225),
        ("C", 208, 213, 221, 210, 234, 220), ("C", 247, 249, 246, 294, 239, hem),
        ("C", 218, hem + 7, 166, hem + 7, 145, hem),
        ("C", 138, 294, 137, 249, 150, 220), ("Z",),
    ]
    sleeve_left = [
        ("M", 151, 224), ("C", 137, 222, 127, 229, 122, 243),
        ("L", 105, 287), ("C", 103, 297, 114, 304, 125, 301),
        ("L", 151, 265), ("Z",),
    ]
    sleeve_right = [
        ("M", 233, 224), ("C", 247, 222, 257, 229, 262, 243),
        ("L", 279, 287), ("C", 281, 297, 270, 304, 259, 301),
        ("L", 233, 265), ("Z",),
    ]
    if item == "top_sailor_uniform":
        sleeve_fill = (231, 239, 238, 255)
    elif item == "top_royal_dress":
        sleeve_fill = (233, 147, 176, 255)
    else:
        sleeve_fill = base
    _filled_path(painter, sleeve_left, sleeve_fill)
    _filled_path(painter, sleeve_right, sleeve_fill)
    _filled_path(painter, torso, base, _OUTLINE, 2.8)
    painter.path([("M", 151, 237), ("C", 145, 260, 148, 297, 151, hem - 8)],
                 outline=light, width=3)
    painter.path([("M", 232, 238), ("C", 239, 267, 236, 304, 232, hem - 9)],
                 outline=shade, width=2.4)

    if item == "top_warrior_armor":
        _filled_path(
            painter,
            [("M", 159, 220), ("L", 176, 215), ("L", 192, 230), ("L", 208, 215),
             ("L", 225, 220), ("L", 238, 250), ("L", 226, 267), ("L", 221, 340),
             ("C", 205, 348, 179, 348, 163, 340), ("L", 158, 267), ("L", 146, 250), ("Z",)],
            base,
        )
        painter.path([("M", 168, 238), ("L", 192, 253), ("L", 216, 238),
                      ("L", 211, 295), ("L", 173, 295), ("Z",)],
                     fill=light, outline=shade, width=2.2)
        painter.path([("M", 192, 254), ("L", 182, 276), ("L", 192, 287),
                      ("L", 202, 276), ("Z",)],
                     fill=trim, outline=_OUTLINE, width=1.5)
        painter.path([("M", 174, 301), ("L", 210, 301), ("L", 218, 335),
                      ("C", 204, 342, 180, 342, 166, 335), ("Z",)],
                     fill=shade, outline=_OUTLINE, width=1.8)
        for side in (True, False):
            x = 151 if side else 233
            _filled_path(
                painter,
                [("M", x, 237), ("L", x + (14 if side else -14), 231),
                 ("L", x + (22 if side else -22), 257),
                 ("L", x + (10 if side else -10), 271), ("Z",)],
                trim,
            )
        painter.star((192, 279), 7, (255, 242, 211, 255), _OUTLINE)
    elif item == "top_mage_robe":
        painter.path([("M", 157, 221), ("L", 174, 215), ("L", 192, 239),
                      ("L", 210, 215), ("L", 227, 221), ("L", 241, 252),
                      ("L", 227, 266), ("L", 238, 354), ("C", 210, 366, 174, 366, 146, 354),
                      ("L", 157, 266), ("L", 143, 252), ("Z",)],
                     fill=shade, outline=_OUTLINE, width=2.8)
        painter.path([("M", 174, 218), ("L", 192, 241), ("L", 184, 276),
                      ("L", 165, 246), ("Z",)],
                     fill=base, outline=_OUTLINE, width=1.8)
        painter.path([("M", 210, 218), ("L", 192, 241), ("L", 200, 276),
                      ("L", 219, 246), ("Z",)],
                     fill=base, outline=_OUTLINE, width=1.8)
        painter.path([("M", 192, 243), ("L", 192, 354)], outline=trim, width=3)
        painter.path([("M", 151, 329), ("C", 174, 340, 210, 340, 233, 329)],
                     outline=light, width=3)
        for y in (286, 311, 337):
            painter.star((192, y), 5, trim)
        painter.line([(108, 286), (126, 295)], light, 4)
        painter.line([(276, 286), (258, 295)], light, 4)
    elif item == "top_archer_doublet":
        painter.path([("M", 155, 222), ("L", 177, 214), ("L", 192, 235),
                      ("L", 207, 214), ("L", 229, 222), ("L", 241, 252),
                      ("L", 225, 268), ("L", 229, 339), ("C", 207, 348, 176, 348, 155, 339),
                      ("L", 159, 268), ("L", 143, 252), ("Z",)],
                     fill=base, outline=_OUTLINE, width=2.8)
        painter.path([("M", 157, 233), ("L", 192, 251), ("L", 226, 233),
                      ("L", 216, 268), ("L", 192, 283), ("L", 168, 268), ("Z",)],
                     fill=shade, outline=_OUTLINE, width=2)
        painter.path([("M", 163, 240), ("L", 192, 256), ("L", 220, 240)],
                     outline=light, width=3)
        painter.path([("M", 176, 254), ("L", 192, 282), ("L", 206, 254)],
                     fill=trim, outline=_OUTLINE, width=1.6)
        painter.path([("M", 226, 260), ("L", 213, 302), ("L", 226, 342)],
                     outline=trim, width=5)
        painter.path([("M", 155, 317), ("L", 229, 317)], outline=shade, width=4)
        painter.ellipse((185, 308, 199, 322), trim, _OUTLINE, 1.4)
        painter.line([(112, 286), (127, 294)], light, 3)
        painter.line([(272, 286), (257, 294)], shade, 3)
    elif item == "top_healer_tunic":
        painter.path([("M", 157, 220), ("L", 177, 214), ("L", 192, 235),
                      ("L", 207, 214), ("L", 227, 220), ("L", 241, 251),
                      ("L", 227, 270), ("L", 239, 354), ("C", 210, 365, 174, 365, 145, 354),
                      ("L", 157, 270), ("L", 143, 251), ("Z",)],
                     fill=base, outline=_OUTLINE, width=2.8)
        painter.path([("M", 176, 218), ("L", 192, 239), ("L", 184, 276),
                      ("L", 165, 247), ("Z",)],
                     fill=light, outline=_OUTLINE, width=1.8)
        painter.path([("M", 208, 218), ("L", 192, 239), ("L", 200, 276),
                      ("L", 219, 247), ("Z",)],
                     fill=light, outline=_OUTLINE, width=1.8)
        painter.path([("M", 185, 268), ("L", 199, 268), ("L", 199, 292),
                      ("L", 214, 292), ("L", 214, 307), ("L", 199, 307),
                      ("L", 199, 328), ("L", 185, 328), ("L", 185, 307),
                      ("L", 170, 307), ("L", 170, 292), ("L", 185, 292), ("Z",)],
                     fill=trim, outline=_OUTLINE, width=1.5)
        painter.path([("M", 153, 335), ("C", 174, 344, 210, 344, 231, 335)],
                     outline=shade, width=3)
        painter.line([(109, 285), (128, 294)], trim, 4)
        painter.line([(275, 285), (256, 294)], trim, 4)
    elif item == "top_school_blazer":
        painter.path([("M", 169, 217), ("L", 190, 257), ("L", 180, 285), ("L", 158, 239), ("Z",)],
                     fill=(238, 235, 219, 255), outline=_OUTLINE, width=1.8)
        painter.path([("M", 215, 217), ("L", 194, 257), ("L", 204, 285), ("L", 226, 239), ("Z",)],
                     fill=(238, 235, 219, 255), outline=_OUTLINE, width=1.8)
        painter.line([(192, 267), (192, 331)], shade, 2)
        for y in (279, 300, 321):
            painter.ellipse((198, y, 204, y + 6), trim, _OUTLINE, 1)
        painter.path([("M", 213, 287), ("L", 228, 287), ("L", 228, 310), ("L", 213, 310), ("Z",)],
                     fill=shade, outline=_OUTLINE, width=1.5)
        painter.star((220, 298), 4, trim)
    elif item == "top_sailor_uniform":
        painter.path([("M", 158, 220), ("L", 192, 250), ("L", 226, 220),
                      ("L", 236, 262), ("L", 213, 274), ("L", 192, 256),
                      ("L", 171, 274), ("L", 148, 262), ("Z",)],
                     fill=(56, 104, 162, 255), outline=_OUTLINE, width=2)
        painter.path([("M", 166, 230), ("L", 192, 251), ("L", 218, 230)],
                     outline=(250, 247, 229, 255), width=3)
        painter.path([("M", 179, 253), ("L", 192, 275), ("L", 205, 253), ("L", 200, 290), ("L", 184, 290), ("Z",)],
                     fill=(201, 73, 97, 255), outline=_OUTLINE, width=1.5)
        painter.star((192, 278), 4, trim)
        painter.line([(115, 284), (128, 291)], (255, 245, 225, 255), 3)
        painter.line([(269, 284), (256, 291)], (255, 245, 225, 255), 3)
    elif item == "top_sports_jersey":
        for x in (156, 228):
            painter.line([(x, 233), (x + (6 if x == 156 else -6), 258)],
                         trim, 4)
        painter.line([(151, 324), (232, 324)], light, 4)
        painter.line([(151, 331), (232, 331)], shade, 2)
        painter.line([(183, 270), (202, 270)], trim, 3)
        painter.line([(202, 270), (184, 296)], trim, 3)
        painter.line([(184, 296), (204, 296)], trim, 3)
    elif item == "top_hoodie":
        painter.path([("M", 159, 222), ("C", 164, 198, 220, 198, 225, 222),
                      ("L", 216, 247), ("C", 205, 239, 180, 239, 168, 247), ("Z",)],
                     fill=shade, outline=_OUTLINE, width=2.5)
        painter.arc((160, 205, 224, 255), 10, 170, light, 2.2)
        painter.path([("M", 181, 243), ("L", 181, 272)], outline=trim, width=2.3)
        painter.path([("M", 203, 243), ("L", 203, 272)], outline=trim, width=2.3)
        painter.path([("M", 162, 293), ("C", 174, 282, 210, 282, 222, 293),
                      ("L", 219, 319), ("C", 208, 327, 176, 327, 165, 319), ("Z",)],
                     fill=shade, outline=_OUTLINE, width=1.8)
        painter.line([(115, 285), (125, 291)], light, 2)
        painter.line([(269, 285), (259, 291)], light, 2)
    elif item == "top_cardigan":
        painter.path([("M", 157, 219), ("L", 179, 226), ("L", 192, 244),
                      ("L", 178, 270), ("L", 166, 251), ("L", 160, 333), ("L", 145, 339), ("Z",)],
                     fill=light, outline=_OUTLINE, width=2)
        painter.path([("M", 227, 219), ("L", 205, 226), ("L", 192, 244),
                      ("L", 206, 270), ("L", 218, 251), ("L", 224, 333), ("L", 239, 339), ("Z",)],
                     fill=light, outline=_OUTLINE, width=2)
        for y in (273, 294, 315):
            painter.ellipse((197, y, 203, y + 6), trim, _OUTLINE, 1)
        painter.path([("M", 150, 322), ("C", 168, 330, 216, 330, 234, 322)],
                     outline=shade, width=2)
        painter.star((164, 289), 4, trim)
    elif item == "top_royal_dress":
        painter.path([("M", 156, 226), ("C", 166, 208, 181, 214, 192, 233),
                      ("C", 203, 214, 218, 208, 228, 226), ("L", 235, 255),
                      ("C", 212, 270, 172, 270, 149, 255), ("Z",)],
                     fill=light, outline=_OUTLINE, width=2.5)
        painter.path([("M", 171, 251), ("C", 180, 264, 204, 264, 213, 251),
                      ("L", 221, 335), ("C", 206, 344, 178, 344, 163, 335), ("Z",)],
                     fill=base, outline=_OUTLINE, width=2.5)
        painter.path([("M", 182, 257), ("L", 192, 274), ("L", 202, 257)],
                     fill=trim, outline=_OUTLINE, width=1.4)
        painter.star((192, 302), 8, trim)
        for y in (238, 245, 252):
            painter.ellipse((115, y, 126, y + 11), light, _OUTLINE, 1)
            painter.ellipse((258, y, 269, y + 11), light, _OUTLINE, 1)
    elif item == "top_robe":
        painter.path([("M", 174, 218), ("L", 192, 239), ("L", 210, 218),
                      ("L", 221, 343), ("L", 163, 343), ("Z",)],
                     fill=shade, outline=_OUTLINE, width=2)
        painter.path([("M", 174, 218), ("L", 192, 240), ("L", 184, 281), ("L", 169, 250), ("Z",)],
                     fill=base, outline=_OUTLINE, width=1.8)
        painter.path([("M", 210, 218), ("L", 192, 240), ("L", 200, 281), ("L", 215, 250), ("Z",)],
                     fill=base, outline=_OUTLINE, width=1.8)
        for y in (292, 313, 334):
            painter.star((192, y), 5, trim)
        painter.line([(149, 306), (235, 306)], trim, 4)
        painter.ellipse((183, 298, 201, 316), trim, _OUTLINE, 1.4)
    elif item == "top_armor":
        painter.path([("M", 147, 232), ("C", 150, 218, 164, 215, 177, 224),
                      ("L", 184, 243), ("L", 192, 249), ("L", 200, 243),
                      ("L", 207, 224), ("C", 220, 215, 234, 218, 237, 232),
                      ("L", 229, 265), ("L", 221, 284), ("L", 223, 337),
                      ("C", 206, 345, 178, 345, 161, 337), ("L", 163, 284),
                      ("L", 155, 265), ("Z",)],
                     fill=base, outline=_OUTLINE, width=3)
        painter.path([("M", 166, 245), ("L", 192, 257), ("L", 218, 245),
                      ("L", 214, 304), ("L", 170, 304), ("Z",)],
                     fill=light, outline=shade, width=2)
        painter.path([("M", 169, 307), ("L", 215, 307), ("L", 219, 333),
                      ("C", 204, 340, 180, 340, 165, 333), ("Z",)],
                     fill=shade, outline=_OUTLINE, width=1.8)
        painter.star((192, 279), 11, trim, _OUTLINE)
        painter.path([("M", 154, 241), ("L", 143, 251), ("L", 149, 278), ("L", 163, 267), ("Z",)],
                     fill=trim, outline=_OUTLINE, width=2)
        painter.path([("M", 230, 241), ("L", 241, 251), ("L", 235, 278), ("L", 221, 267), ("Z",)],
                     fill=trim, outline=_OUTLINE, width=2)
    elif item == "top_alchemist_coat":
        painter.path([("M", 158, 219), ("L", 179, 224), ("L", 192, 243),
                      ("L", 205, 224), ("L", 226, 219), ("L", 237, 351),
                      ("C", 209, 360, 175, 360, 147, 351), ("Z",)],
                     fill=base, outline=_OUTLINE, width=2.8)
        painter.path([("M", 177, 224), ("L", 192, 243), ("L", 183, 283),
                      ("L", 164, 247), ("Z",)],
                     fill=light, outline=_OUTLINE, width=1.8)
        painter.path([("M", 207, 224), ("L", 192, 243), ("L", 201, 283),
                      ("L", 220, 247), ("Z",)],
                     fill=light, outline=_OUTLINE, width=1.8)
        painter.line([(192, 246), (192, 343)], shade, 2.5)
        for y in (273, 295, 317):
            painter.ellipse((185, y, 191, y + 6), trim, _OUTLINE, 1)
        painter.path([("M", 150, 303), ("L", 170, 303), ("L", 170, 328), ("L", 150, 328), ("Z",)],
                     fill=shade, outline=_OUTLINE, width=1.6)
        painter.star((160, 314), 4.5, trim)
    else:
        painter.path([("M", 173, 214), ("L", 192, 238), ("L", 211, 214),
                      ("L", 226, 240), ("L", 242, 286), ("L", 226, 296),
                      ("L", 222, 342), ("C", 204, 350, 180, 350, 162, 342),
                      ("L", 158, 296), ("L", 142, 286), ("L", 158, 240), ("Z",)],
                     fill=base, outline=_OUTLINE, width=2.8)
        painter.path([("M", 173, 215), ("L", 192, 240), ("L", 181, 255), ("L", 162, 234)],
                     fill=trim, outline=_OUTLINE, width=1.8)
        painter.path([("M", 211, 215), ("L", 192, 240), ("L", 203, 255), ("L", 222, 234)],
                     fill=trim, outline=_OUTLINE, width=1.8)
        painter.line([(143, 286), (159, 294)], light, 3)
        painter.line([(241, 286), (225, 294)], shade, 3)
        for y in (269, 291, 313):
            painter.ellipse((188, y, 196, y + 8), trim, _OUTLINE, 1)
    painter.path([("M", 155, 334), ("C", 173, 342, 211, 342, 229, 334)],
                 outline=shade, width=2)
    if item not in {"top_sailor_uniform", "top_royal_dress", "top_armor"}:
        painter.path([("M", 180, 218), ("Q", 192, 230, 204, 218)],
                     outline=trim, width=3)


def _draw_bottom(painter: _Painter, item: str) -> None:
    base, shade, light = _BOTTOM_PALETTES[item]
    if item in {"bottom_skirt", "bottom_long_skirt", "bottom_mage_robe", "bottom_healer"}:
        hem = 398 if item in {"bottom_long_skirt", "bottom_mage_robe"} else (
            388 if item == "bottom_healer" else 376
        )
        _filled_path(
            painter,
            [("M", 151, 312), ("C", 168, 319, 216, 319, 233, 312),
             ("C", 238, 339, 248, 365, 259, hem),
             ("C", 220, hem + 9, 164, hem + 9, 125, hem),
             ("C", 136, 365, 146, 339, 151, 312), ("Z",)],
            base,
        )
        painter.path([("M", 159, 328), ("L", 145, hem - 7)], outline=light, width=2.5)
        painter.path([("M", 177, 330), ("L", 170, hem - 5)], outline=shade, width=2)
        painter.path([("M", 192, 330), ("L", 192, hem - 4)], outline=light, width=2.2)
        painter.path([("M", 207, 330), ("L", 214, hem - 5)], outline=shade, width=2)
        painter.path([("M", 225, 328), ("L", 239, hem - 7)], outline=light, width=2.5)
        painter.line([(150, 316), (234, 316)], shade, 3)
        for x in (164, 192, 220):
            painter.star((x, 350), 4, light)
        if item in {"bottom_long_skirt", "bottom_mage_robe"}:
            painter.line([(129, hem - 10), (255, hem - 10)], light, 3)
        if item == "bottom_mage_robe":
            painter.path([("M", 192, 323), ("L", 192, hem - 10)], outline=shade, width=3)
            for x in (167, 217):
                painter.star((x, 358), 4, light)
        return
    if item == "bottom_shorts":
        _filled_path(
            painter,
            [("M", 150, 310), ("C", 170, 318, 214, 318, 234, 310),
             ("L", 239, 355), ("C", 222, 365, 204, 366, 192, 354),
             ("C", 180, 366, 162, 365, 145, 355), ("Z",)],
            base,
        )
        painter.path([("M", 192, 321), ("L", 192, 354)], outline=shade, width=2.5)
        painter.path([("M", 153, 324), ("L", 158, 348)], outline=light, width=2)
    elif item == "bottom_joggers":
        for left in (True, False):
            x1, x2 = (148, 192) if left else (192, 236)
            _filled_path(
                painter,
                [("M", x1, 309), ("C", x1 + 8, 324, x1 + 6, 355, x1 + 5, 390),
                 ("C", x1 + 7, 403, x2 - 3, 403, x2 - 1, 390),
                 ("L", x2, 322), ("C", x2 - 8, 314, x1 + 8, 314, x1, 309), ("Z",)],
                base,
            )
            painter.line([(x1 + 8, 389), (x2 - 5, 389)], light, 3)
        painter.path([("M", 192, 321), ("L", 192, 376)], outline=shade, width=2)
    elif item == "bottom_leggings":
        painter.path([("M", 151, 311), ("C", 146, 342, 156, 371, 157, 398)],
                     outline=base, width=27)
        painter.path([("M", 232, 311), ("C", 237, 342, 227, 371, 226, 398)],
                     outline=base, width=27)
        painter.path([("M", 160, 333), ("L", 159, 387)], outline=light, width=2.5)
        painter.path([("M", 224, 333), ("L", 225, 387)], outline=shade, width=2)
    elif item == "bottom_overalls":
        painter.path([("M", 156, 314), ("C", 151, 343, 158, 371, 159, 397)],
                     outline=base, width=32)
        painter.path([("M", 228, 314), ("C", 233, 343, 226, 371, 225, 397)],
                     outline=base, width=32)
        painter.path([("M", 153, 318), ("L", 153, 288), ("L", 169, 287), ("L", 171, 318)],
                     fill=base, outline=_OUTLINE, width=2)
        painter.path([("M", 213, 318), ("L", 215, 287), ("L", 231, 288), ("L", 231, 318)],
                     fill=base, outline=_OUTLINE, width=2)
        painter.line([(168, 300), (216, 300)], light, 2.5)
        painter.rounded_rectangle((178, 323, 206, 345), 5, light, _OUTLINE, 1.5)
        painter.star((192, 334), 4, shade)
    else:
        for x1, x2 in ((148, 192), (192, 236)):
            _filled_path(
                painter,
                [("M", x1, 308), ("C", x1 + 9, 324, x1 + 7, 357, x1 + 5, 395),
                 ("C", x1 + 7, 407, x2 - 3, 407, x2 - 1, 395),
                 ("L", x2, 324), ("C", x2 - 9, 314, x1 + 9, 314, x1, 308), ("Z",)],
                base,
            )
        painter.path([("M", 192, 322), ("L", 192, 385)], outline=shade, width=2.2)
        painter.path([("M", 154, 331), ("L", 184, 331)], outline=light, width=2)
        if item == "bottom_ranger":
            painter.path([("M", 149, 350), ("L", 168, 355), ("L", 166, 375), ("L", 147, 371), ("Z",)],
                         fill=shade, outline=_OUTLINE, width=1.5)
            painter.line([(152, 358), (163, 362)], light, 2)
            painter.ellipse((215, 340, 229, 355), (210, 180, 113, 255), _OUTLINE, 1)
        elif item == "bottom_warrior":
            for x in (151, 206):
                painter.path([("M", x, 351), ("L", x + 26, 347), ("L", x + 30, 371),
                              ("L", x + 2, 376), ("Z",)],
                             fill=light, outline=_OUTLINE, width=1.6)
                painter.path([("M", x + 4, 357), ("L", x + 26, 353)],
                             outline=shade, width=2)
                painter.star((x + 14, 363), 4, _PALE_GOLD)
        elif item == "bottom_archer_leggings":
            for x in (149, 215):
                painter.path([("M", x, 343), ("L", x + 20, 349), ("L", x + 17, 375),
                              ("L", x - 2, 369), ("Z",)],
                             fill=shade, outline=_OUTLINE, width=1.5)
                painter.line([(x + 3, 351), (x + 15, 355)], light, 2)
    painter.line([(151, 316), (233, 316)], light, 2.6)
    painter.path([("M", 173, 317), ("L", 170, 327)], outline=shade, width=2)
    painter.path([("M", 211, 317), ("L", 214, 327)], outline=shade, width=2)


def _draw_shoes(painter: _Painter, item: str) -> None:
    base, shade, light = _SHOE_COLORS[item]
    if item == "shoes_sandals":
        for x in (137, 201):
            painter.ellipse((x, 391, x + 48, 428), base, _OUTLINE, 2.8)
        painter.path([("M", 143, 399), ("L", 177, 415)], outline=light, width=6)
        painter.path([("M", 179, 399), ("L", 144, 416)], outline=shade, width=4)
        painter.path([("M", 207, 399), ("L", 241, 415)], outline=light, width=6)
        painter.path([("M", 243, 399), ("L", 208, 416)], outline=shade, width=4)
        return
    if item == "shoes_mary_janes":
        for x in (136, 200):
            _filled_path(
                painter,
                [("M", x + 8, 393), ("C", x + 2, 411, x + 6, 425, x + 22, 427),
                 ("L", x + 40, 424), ("C", x + 49, 418, x + 42, 401, x + 34, 395), ("Z",)],
                base,
            )
            painter.line([(x + 8, 410), (x + 40, 410)], light, 3)
            painter.ellipse((x + 22, 404, x + 29, 411), _PALE_GOLD, _OUTLINE, 1)
    else:
        height = 34 if item in {"shoes_sneakers", "shoes_loafers"} else 43
        top = 388 if height == 43 else 394
        for x in (136, 200):
            _filled_path(
                painter,
                [("M", x + 11, top), ("C", x + 6, top + 8, x + 2, 415, x + 8, 424),
                 ("C", x + 16, 432, x + 39, 431, x + 47, 424),
                 ("C", x + 50, 414, x + 43, top + 7, x + 35, top), ("Z",)],
                base,
            )
            painter.path([("M", x + 12, top + 9), ("C", x + 21, top + 14, x + 34, top + 13, x + 43, top + 8)],
                         outline=light, width=2.2)
            painter.line([(x + 10, 423), (x + 44, 423)], shade, 3)
    if item in {"shoes_high_tops", "shoes_mage_boots", "shoes_greaves", "shoes_boots",
                "shoes_warrior", "shoes_mage", "shoes_archer", "shoes_healer"}:
        for x in (137, 201):
            painter.path([("M", x + 10, 399), ("L", x + 42, 399)], outline=light, width=2.5)
            painter.path([("M", x + 9, 407), ("L", x + 43, 407)], outline=shade, width=2)
    if item in {"shoes_sneakers", "shoes_high_tops"}:
        for x in (136, 200):
            for y in (402, 409, 416):
                painter.ellipse((x + 24, y, x + 28, y + 3), light, None)
            painter.path([("M", x + 16, 402), ("L", x + 31, 413)],
                         outline=light, width=2.5)
    if item in {"shoes_greaves", "shoes_warrior"}:
        for x in (136, 200):
            painter.star((x + 28, 401), 6, light, _OUTLINE)
            painter.path([("M", x + 12, 391), ("L", x + 42, 391)],
                         outline=_PALE_GOLD, width=2.5)
    elif item in {"shoes_mage_boots", "shoes_mage"}:
        for x in (136, 200):
            painter.star((x + 28, 400), 5, _PALE_GOLD)
            painter.path([("M", x + 28, 388), ("L", x + 28, 397)],
                         outline=light, width=2)
    elif item == "shoes_archer":
        for x in (136, 200):
            painter.path([("M", x + 12, 399), ("L", x + 41, 410)],
                         outline=light, width=3)
            painter.ellipse((x + 22, 407, x + 30, 415), _PALE_GOLD, _OUTLINE, 1)
    elif item == "shoes_healer":
        for x in (136, 200):
            painter.path([("M", x + 19, 399), ("L", x + 19, 414)],
                         outline=light, width=3)
            painter.path([("M", x + 12, 406), ("L", x + 27, 406)],
                         outline=light, width=3)


def _draw_style(painter: _Painter, item: str) -> None:
    if item == "style_explorer":
        painter.path([("M", 151, 231), ("C", 132, 246, 128, 274, 126, 303)],
                     outline=(128, 75, 58, 255), width=12)
        painter.path([("M", 233, 231), ("C", 252, 246, 256, 274, 258, 303)],
                     outline=(128, 75, 58, 255), width=12)
        for x in (126, 258):
            painter.ellipse((x - 8, 297, x + 8, 313), _PALE_GOLD, _OUTLINE, 1.4)
    elif item == "style_mage":
        _filled_path(
            painter,
            [("M", 151, 229), ("C", 134, 235, 128, 255, 121, 293),
             ("L", 109, 362), ("C", 126, 378, 145, 375, 157, 355),
             ("L", 169, 278), ("Z",)],
            (95, 74, 158, 255),
        )
        _filled_path(
            painter,
            [("M", 233, 229), ("C", 250, 235, 256, 255, 263, 293),
             ("L", 275, 362), ("C", 258, 378, 239, 375, 227, 355),
             ("L", 215, 278), ("Z",)],
            (95, 74, 158, 255),
        )
        for y in (303, 326, 349):
            painter.star((128, y), 5, _PALE_GOLD)
            painter.star((256, y), 5, _PALE_GOLD)
    elif item == "style_knight":
        for left in (True, False):
            if left:
                cmds = [("M", 144, 235), ("C", 143, 216, 160, 210, 177, 223),
                        ("L", 181, 252), ("L", 158, 266), ("Z",)]
            else:
                cmds = [("M", 240, 235), ("C", 241, 216, 224, 210, 207, 223),
                        ("L", 203, 252), ("L", 226, 266), ("Z",)]
            _filled_path(painter, cmds, (183, 194, 211, 255))
            painter.path(
                [("M", 150 if left else 234, 237),
                 ("L", 165 if left else 219, 243)],
                outline=_PALE_GOLD,
                width=3,
            )
    elif item == "style_scholar":
        painter.path([("M", 146, 235), ("C", 134, 246, 131, 279, 130, 301)],
                     outline=(129, 86, 131, 255), width=14)
        painter.path([("M", 238, 235), ("C", 250, 246, 253, 279, 254, 301)],
                     outline=(129, 86, 131, 255), width=14)
        painter.ellipse((121, 295, 140, 313), _PALE_GOLD, _OUTLINE, 1.5)
        painter.ellipse((244, 295, 263, 313), _PALE_GOLD, _OUTLINE, 1.5)
    elif item == "style_warrior":
        _filled_path(
            painter,
            [("M", 150, 226), ("L", 126, 236), ("L", 113, 279), ("L", 127, 302),
             ("L", 150, 278), ("Z",)],
            (116, 68, 78, 255),
        )
        _filled_path(
            painter,
            [("M", 234, 226), ("L", 258, 236), ("L", 271, 279), ("L", 257, 302),
             ("L", 234, 278), ("Z",)],
            (116, 68, 78, 255),
        )
        for x in (130, 254):
            painter.line([(x, 247), (x, 279)], _PALE_GOLD, 3)
            painter.star((x, 287), 5, _PALE_GOLD)
    elif item == "style_mage_path":
        for left in (True, False):
            if left:
                cmds = [("M", 149, 226), ("L", 125, 239), ("L", 117, 302),
                        ("L", 139, 356), ("L", 159, 340), ("L", 165, 276), ("Z",)]
                x = 134
            else:
                cmds = [("M", 235, 226), ("L", 259, 239), ("L", 267, 302),
                        ("L", 245, 356), ("L", 225, 340), ("L", 219, 276), ("Z",)]
                x = 250
            _filled_path(painter, cmds, (73, 58, 132, 255))
            painter.path([("M", x, 266), ("L", x, 335)], outline=(194, 170, 244, 255), width=3)
            painter.star((x, 296), 5, _PALE_GOLD)
    elif item == "style_archer":
        _filled_path(
            painter,
            [("M", 149, 229), ("L", 128, 238), ("L", 119, 282), ("L", 134, 310),
             ("L", 160, 283), ("Z",)],
            (60, 98, 70, 255),
        )
        _filled_path(
            painter,
            [("M", 235, 229), ("L", 256, 238), ("L", 265, 282), ("L", 250, 310),
             ("L", 224, 283), ("Z",)],
            (60, 98, 70, 255),
        )
        painter.path([("M", 235, 238), ("L", 259, 272), ("L", 267, 311)],
                     outline=(139, 95, 57, 255), width=7)
        _filled_path(
            painter,
            [("M", 258, 273), ("L", 280, 281), ("L", 284, 322), ("L", 263, 318), ("Z",)],
            (137, 91, 56, 255),
        )
        painter.line([(262, 284), (279, 289)], _PALE_GOLD, 2.5)
        painter.line([(263, 294), (281, 299)], _PALE_GOLD, 2.5)
    elif item == "style_healer":
        for left in (True, False):
            if left:
                cmds = [("M", 151, 228), ("L", 130, 239), ("L", 119, 288),
                        ("L", 138, 329), ("L", 158, 307), ("Z",)]
                x = 135
            else:
                cmds = [("M", 233, 228), ("L", 254, 239), ("L", 265, 288),
                        ("L", 246, 329), ("L", 226, 307), ("Z",)]
                x = 249
            _filled_path(painter, cmds, (220, 215, 193, 255))
            painter.path([("M", x, 253), ("L", x, 298)], outline=_PALE_GOLD, width=3)
            painter.star((x, 309), 5, (147, 202, 189, 255))


def _draw_armor(painter: _Painter, item: str) -> None:
    if item == "armor_none":
        return
    if item == "armor_plate":
        metal = (191, 199, 212, 255)
        shade = (110, 124, 149, 255)
        _filled_path(
            painter,
            [("M", 157, 231), ("L", 176, 236), ("L", 192, 248), ("L", 208, 236),
             ("L", 227, 231), ("L", 222, 279), ("L", 211, 298), ("L", 173, 298),
             ("L", 162, 279), ("Z",)],
            metal,
        )
        painter.path([("M", 164, 242), ("L", 192, 256), ("L", 220, 242)],
                     outline=(245, 249, 255, 255), width=3)
        painter.path([("M", 192, 253), ("L", 181, 275), ("L", 192, 288),
                      ("L", 203, 275), ("Z",)],
                     fill=(152, 70, 87, 255), outline=shade, width=1.6)
        painter.path([("M", 176, 291), ("L", 208, 291)], outline=shade, width=2.5)
        for x in (159, 225):
            _filled_path(
                painter,
                [("M", x, 239), ("L", x + (15 if x < 192 else -15), 236),
                 ("L", x + (20 if x < 192 else -20), 260),
                 ("L", x + (8 if x < 192 else -8), 271), ("Z",)],
                (214, 190, 143, 255),
            )
            painter.star((x + (10 if x < 192 else -10), 253), 4, _PALE_GOLD)
    elif item == "armor_arcane":
        _filled_path(
            painter,
            [("M", 161, 236), ("L", 178, 241), ("L", 192, 252), ("L", 206, 241),
             ("L", 223, 236), ("L", 216, 287), ("L", 192, 301), ("L", 168, 287), ("Z",)],
            (93, 79, 156, 255),
        )
        painter.path([("M", 167, 245), ("L", 192, 258), ("L", 217, 245)],
                     outline=(198, 180, 245, 255), width=3)
        painter.star((192, 273), 9, _PALE_GOLD)
        painter.path([("M", 179, 291), ("L", 192, 284), ("L", 205, 291)],
                     outline=(184, 164, 231, 255), width=2.5)
    elif item == "armor_leather":
        _filled_path(
            painter,
            [("M", 159, 233), ("L", 178, 239), ("L", 192, 254), ("L", 206, 239),
             ("L", 225, 233), ("L", 218, 290), ("L", 192, 300), ("L", 166, 290), ("Z",)],
            (133, 91, 57, 255),
        )
        painter.path([("M", 164, 243), ("L", 192, 263), ("L", 220, 243)],
                     outline=(224, 184, 117, 255), width=3)
        painter.path([("M", 169, 273), ("L", 185, 281), ("L", 184, 294)],
                     outline=(86, 60, 53, 255), width=3)
        painter.path([("M", 215, 273), ("L", 199, 281), ("L", 200, 294)],
                     outline=(86, 60, 53, 255), width=3)
        painter.ellipse((187, 270, 197, 280), _PALE_GOLD, _OUTLINE, 1)
    else:
        _filled_path(
            painter,
            [("M", 160, 236), ("L", 178, 241), ("L", 192, 252), ("L", 206, 241),
             ("L", 224, 236), ("L", 217, 284), ("L", 192, 296), ("L", 167, 284), ("Z",)],
            (235, 228, 202, 255),
        )
        painter.path([("M", 166, 244), ("L", 192, 258), ("L", 218, 244)],
                     outline=(255, 250, 232, 255), width=3)
        painter.star((192, 273), 8, (145, 198, 183, 255))
        painter.line([(174, 288), (210, 288)], _PALE_GOLD, 2.5)


def _draw_gloves(painter: _Painter, item: str) -> None:
    if item == "gloves_none":
        return
    if item == "gloves_gauntlets":
        for x in (94, 263):
            _filled_path(
                painter,
                [("M", x + 2, 291), ("L", x + 26, 296), ("L", x + 31, 322),
                 ("L", x + 22, 334), ("L", x + 4, 325), ("Z",)],
                (182, 189, 204, 255),
            )
            painter.path([("M", x + 4, 300), ("L", x + 27, 305)],
                         outline=_PALE_GOLD, width=3)
            painter.line([(x + 10, 308), (x + 16, 329)], (116, 126, 149, 255), 2)
            painter.ellipse((x + 12, 303, x + 20, 311), _PALE_GOLD, _OUTLINE, 1)
    elif item == "gloves_archer":
        for x in (96, 263):
            painter.path([("M", x + 3, 282), ("L", x + 27, 313)],
                         outline=(132, 87, 52, 255), width=9)
            painter.path([("M", x + 6, 285), ("L", x + 29, 314)],
                         outline=(221, 180, 111, 255), width=2)
            painter.path([("M", x + 3, 311), ("L", x + 25, 318)],
                         outline=(93, 67, 55, 255), width=3)
    elif item == "gloves_caster":
        for x in (97, 263):
            _filled_path(
                painter,
                [("M", x + 2, 294), ("L", x + 24, 299), ("L", x + 28, 322),
                 ("L", x + 19, 331), ("L", x + 3, 323), ("Z",)],
                (101, 80, 161, 255),
            )
            painter.star((x + 15, 311), 5, _PALE_GOLD)
    else:
        for x in (97, 263):
            painter.path([("M", x + 2, 294), ("L", x + 26, 301)],
                         outline=(224, 219, 196, 255), width=10)
            painter.path([("M", x + 3, 298), ("L", x + 27, 305)],
                         outline=_PALE_GOLD, width=2.5)
            painter.ellipse((x + 12, 305, x + 20, 313),
                            (145, 198, 183, 255), _OUTLINE, 1)


def _draw_belt(painter: _Painter, item: str) -> None:
    if item == "belt_none":
        return
    colors = {
        "belt_warrior": ((91, 57, 57, 255), (237, 199, 119, 255)),
        "belt_mage": ((70, 54, 113, 255), (204, 181, 250, 255)),
        "belt_archer": ((104, 71, 48, 255), (205, 160, 92, 255)),
        "belt_healer": ((225, 215, 185, 255), (196, 158, 93, 255)),
    }
    leather, trim = colors[item]
    painter.path([("M", 151, 316), ("C", 171, 325, 213, 325, 233, 316)],
                 outline=leather, width=9)
    painter.path([("M", 151, 313), ("C", 171, 322, 213, 322, 233, 313)],
                 outline=trim, width=2.3)
    if item == "belt_warrior":
        painter.rounded_rectangle((183, 313, 201, 331), 3, trim, _OUTLINE, 1.5)
        painter.ellipse((188, 318, 196, 326), (156, 76, 80, 255), _OUTLINE, 1)
        for x in (158, 225):
            painter.path([("M", x, 319), ("L", x + 13, 323), ("L", x + 12, 344),
                          ("L", x - 1, 339), ("Z",)],
                         fill=leather, outline=_OUTLINE, width=1.5)
    elif item == "belt_mage":
        painter.ellipse((183, 313, 201, 331), leather, trim, 2)
        painter.star((192, 322), 6, _PALE_GOLD)
        for x in (173, 211):
            painter.ellipse((x - 3, 319, x + 3, 325), trim, None)
    elif item == "belt_archer":
        painter.rounded_rectangle((182, 313, 202, 331), 4, trim, _OUTLINE, 1.5)
        painter.line([(192, 316), (192, 328)], leather, 2)
        painter.rounded_rectangle((220, 321, 240, 344), 5, leather, _OUTLINE, 1.5)
        painter.path([("M", 223, 327), ("L", 237, 327)], outline=trim, width=2)
    else:
        painter.path([("M", 192, 315), ("L", 178, 329), ("L", 192, 344),
                      ("L", 206, 329), ("Z",)],
                     fill=trim, outline=_OUTLINE, width=1.5)
        painter.ellipse((187, 324, 197, 334), (145, 198, 183, 255), _OUTLINE, 1)


def _draw_weapon(painter: _Painter, item: str) -> None:
    if item == "weapon_none":
        return
    if item == "weapon_sword_shield":
        _filled_path(
            painter,
            [("M", 72, 254), ("C", 93, 263, 116, 261, 135, 250),
             ("L", 131, 322), ("C", 122, 347, 106, 361, 103, 364),
             ("C", 100, 361, 84, 347, 75, 322), ("Z",)],
            (63, 91, 133, 255),
            _OUTLINE,
            3,
        )
        painter.path([("M", 79, 266), ("C", 95, 272, 112, 271, 128, 263),
                      ("L", 125, 318), ("C", 118, 336, 107, 346, 103, 350),
                      ("C", 99, 346, 88, 336, 81, 318), ("Z",)],
                     fill=(171, 188, 211, 255), outline=(238, 219, 167, 255), width=2)
        painter.path([("M", 103, 274), ("L", 103, 336)], outline=(75, 92, 129, 255), width=4)
        painter.star((103, 303), 13, (190, 76, 89, 255), _OUTLINE)
        painter.path([("M", 278, 316), ("L", 323, 255)], outline=(101, 66, 51, 255), width=8)
        painter.path([("M", 273, 320), ("L", 284, 311)], outline=_PALE_GOLD, width=5)
        painter.path([("M", 318, 261), ("L", 334, 223), ("L", 332, 276),
                      ("L", 290, 316), ("Z",)],
                     fill=(205, 215, 226, 255), outline=_OUTLINE, width=2.5)
        painter.path([("M", 322, 261), ("L", 330, 242), ("L", 326, 273)],
                     outline=(255, 255, 255, 255), width=3)
        painter.path([("M", 311, 269), ("L", 330, 281)],
                     outline=_PALE_GOLD, width=5)
        painter.ellipse((270, 307, 289, 326), (185, 134, 79, 255), _OUTLINE, 2)
    elif item in {"weapon_mage_staff", "weapon_healer_staff"}:
        wood = (111, 78, 59, 255) if item == "weapon_mage_staff" else (137, 100, 59, 255)
        gem = (164, 127, 239, 255) if item == "weapon_mage_staff" else (128, 213, 186, 255)
        painter.path([("M", 276, 322), ("L", 310, 161)], outline=_OUTLINE, width=10)
        painter.path([("M", 276, 322), ("L", 310, 161)], outline=wood, width=6)
        painter.path([("M", 280, 300), ("L", 287, 303)], outline=_PALE_GOLD, width=2.5)
        painter.path([("M", 297, 214), ("L", 306, 216)], outline=_PALE_GOLD, width=3)
        painter.path([("M", 301, 190), ("L", 315, 132), ("L", 329, 188),
                      ("L", 315, 199), ("Z",)],
                     fill=(88, 71, 143, 255) if item == "weapon_mage_staff"
                     else (193, 168, 101, 255),
                     outline=_OUTLINE, width=2.5)
        painter.ellipse((304, 145, 326, 171), gem, (255, 239, 188, 255), 2.5)
        painter.star((315, 158), 8, (255, 250, 225, 255))
        for y in (177, 184):
            painter.ellipse((309, y, 313, y + 4), _PALE_GOLD, None)
    elif item == "weapon_bow":
        painter.path([("M", 104, 242), ("C", 53, 272, 55, 336, 104, 365)],
                     outline=(103, 66, 48, 255), width=9)
        painter.path([("M", 104, 242), ("C", 82, 279, 82, 329, 104, 365)],
                     outline=(214, 164, 85, 255), width=4)
        painter.path([("M", 104, 242), ("L", 113, 315), ("L", 104, 365)],
                     outline=(231, 220, 191, 255), width=2)
        painter.path([("M", 97, 315), ("L", 149, 269)], outline=(106, 79, 59, 255), width=4)
        painter.path([("M", 145, 269), ("L", 156, 264), ("L", 151, 276), ("Z",)],
                     fill=_PALE_GOLD, outline=_OUTLINE, width=1)
        painter.path([("M", 95, 315), ("L", 109, 312)], outline=(218, 185, 122, 255), width=3)


def _draw_magic_effect(painter: _Painter, item: str) -> None:
    if item == "effect_none":
        return
    if item == "effect_arcane":
        painter.ellipse((282, 116, 352, 186), (124, 87, 204, 36),
                        (205, 171, 255, 175), 3)
        painter.ellipse((291, 125, 343, 177), None, (231, 210, 255, 145), 2)
        for x, y, radius in ((287, 142, 5), (347, 157, 6), (302, 111, 4),
                             (339, 121, 4), (296, 184, 5)):
            painter.star((x, y), radius, (218, 188, 255, 220))
    elif item == "effect_heal":
        painter.ellipse((270, 122, 347, 199), (114, 204, 174, 35),
                        (160, 239, 202, 170), 3)
        painter.arc((263, 114, 355, 206), 200, 335, (255, 226, 149, 220), 4)
        painter.star((306, 108), 7, (255, 245, 192, 230))
        painter.star((350, 190), 6, (168, 239, 208, 230))
        painter.path([("M", 276, 161), ("L", 292, 161), ("L", 292, 155),
                      ("L", 302, 155), ("L", 302, 161), ("L", 309, 161),
                      ("L", 309, 170), ("L", 302, 170), ("L", 302, 177),
                      ("L", 292, 177), ("L", 292, 170), ("L", 276, 170), ("Z",)],
                     fill=(187, 244, 216, 205), outline=(238, 255, 239, 230), width=1.2)


def _draw_bag(painter: _Painter, item: str) -> None:
    if item == "bag_none":
        return
    color = _ACCESSORY_COLORS[item]
    if item == "bag_backpack":
        painter.path([("M", 149, 233), ("C", 165, 246, 173, 281, 166, 309)],
                     outline=(101, 72, 69, 255), width=7)
        painter.path([("M", 235, 233), ("C", 219, 246, 211, 281, 218, 309)],
                     outline=(101, 72, 69, 255), width=7)
        _filled_path(painter, [("M", 250, 254), ("C", 273, 249, 291, 265, 290, 296),
                               ("L", 286, 333), ("C", 277, 342, 252, 338, 246, 328), ("Z",)],
                     color)
        painter.path([("M", 254, 278), ("C", 266, 269, 279, 271, 285, 282)],
                     outline=(195, 147, 109, 255), width=3)
        painter.ellipse((260, 297, 276, 313), _PALE_GOLD, _OUTLINE, 1.4)
    elif item == "bag_blossom":
        painter.path([("M", 153, 229), ("C", 178, 266, 233, 283, 263, 322)],
                     outline=(102, 64, 89, 255), width=6)
        _filled_path(painter, [("M", 249, 307), ("C", 277, 306, 292, 323, 286, 350),
                               ("C", 274, 368, 251, 362, 242, 345), ("Z",)], color)
        for x, y in ((256, 329), (269, 324), (277, 338), (264, 346), (251, 340)):
            painter.ellipse((x - 5, y - 5, x + 5, y + 5), (255, 211, 184, 255), None)
        painter.ellipse((260, 331, 269, 340), _PALE_GOLD, None)
    else:
        painter.path([("M", 148, 236), ("C", 181, 273, 236, 292, 265, 330)],
                     outline=(101, 67, 53, 255), width=7)
        _filled_path(painter, [("M", 249, 314), ("C", 269, 306, 291, 321, 291, 348),
                               ("L", 283, 378), ("C", 271, 386, 246, 378, 240, 364), ("Z",)],
                     color)
        painter.path([("M", 248, 340), ("C", 260, 334, 275, 336, 286, 342)],
                     outline=(219, 170, 117, 255), width=3)
        painter.ellipse((260, 350, 274, 364), _PALE_GOLD, _OUTLINE, 1.2)


def _draw_hat(painter: _Painter, item: str) -> None:
    if item == "hat_none":
        return
    color = _ACCESSORY_COLORS[item]
    if item == "hat_wizard":
        _filled_path(painter, [("M", 137, 81), ("C", 151, 37, 173, 9, 191, 2),
                               ("C", 205, 32, 228, 45, 247, 80),
                               ("C", 217, 95, 166, 96, 137, 81), ("Z",)], color)
        painter.ellipse((127, 72, 257, 96), (131, 101, 185, 255), _OUTLINE, 2.5)
        painter.path([("M", 158, 62), ("C", 183, 73, 212, 68, 231, 58)],
                     outline=_PALE_GOLD, width=3)
        painter.star((191, 47), 10, _PALE_GOLD)
        painter.star((218, 76), 4, _CREAM)
    elif item == "hat_crown":
        _filled_path(painter, [("M", 145, 77), ("L", 140, 35), ("L", 167, 56),
                               ("L", 192, 17), ("L", 217, 56), ("L", 244, 35),
                               ("L", 239, 77), ("C", 216, 90, 168, 90, 145, 77), ("Z",)],
                     color)
        painter.line([(148, 78), (236, 78)], (255, 232, 163, 255), 4)
        for x, jewel in ((165, (130, 201, 220, 255)), (192, (207, 91, 134, 255)),
                         (219, (130, 201, 220, 255))):
            painter.star((x, 66), 7, jewel)
    elif item == "hat_beret":
        _filled_path(painter, [("M", 126, 78), ("C", 126, 44, 156, 25, 190, 31),
                               ("C", 223, 20, 254, 42, 259, 75),
                               ("C", 225, 91, 158, 94, 126, 78), ("Z",)], color)
        painter.path([("M", 133, 75), ("C", 166, 87, 218, 84, 251, 72)],
                     outline=(255, 190, 172, 255), width=3)
        painter.ellipse((180, 28, 201, 43), _PALE_GOLD, _OUTLINE, 1.5)
    elif item == "hat_academy":
        _filled_path(painter, [("M", 128, 71), ("L", 192, 36), ("L", 256, 71),
                               ("L", 192, 93), ("Z",)], color)
        painter.path([("M", 142, 74), ("L", 142, 99), ("C", 172, 115, 212, 115, 242, 99), ("L", 242, 74)],
                     fill=(79, 110, 165, 255), outline=_OUTLINE, width=2)
        painter.path([("M", 239, 82), ("L", 250, 116), ("L", 244, 124)],
                     outline=_PALE_GOLD, width=3)
        painter.star((192, 70), 8, _PALE_GOLD)
    elif item == "hat_mage_hood":
        _filled_path(
            painter,
            [("M", 126, 90), ("C", 132, 47, 159, 24, 192, 22),
             ("C", 225, 24, 252, 47, 258, 90),
             ("L", 244, 102), ("C", 218, 91, 166, 91, 140, 102), ("Z",)],
            color,
        )
        painter.path([("M", 131, 84), ("C", 157, 97, 227, 97, 253, 84)],
                     outline=(214, 194, 255, 255), width=4)
        painter.path([("M", 192, 30), ("L", 192, 76)],
                     outline=(149, 127, 211, 255), width=3)
        painter.star((192, 62), 8, _PALE_GOLD)
        painter.ellipse((157, 78, 227, 92), (65, 53, 117, 255), _OUTLINE, 1.5)
    else:
        painter.path([("M", 133, 84), ("C", 152, 50, 229, 50, 251, 84)],
                     outline=color, width=12)
        for x, y in ((154, 62), (169, 48), (192, 42), (216, 50), (235, 65)):
            painter.ellipse((x - 8, y - 8, x + 8, y + 8), color, _OUTLINE, 1.4)
        painter.ellipse((185, 35, 199, 49), _PALE_GOLD, _OUTLINE, 1)


def _draw_glasses(painter: _Painter, item: str) -> None:
    if item == "glasses_none":
        return
    color = _ACCESSORY_COLORS[item]
    if item == "glasses_round":
        painter.ellipse((137, 103, 183, 148), None, color, 4)
        painter.ellipse((201, 103, 247, 148), None, color, 4)
        painter.path([("M", 183, 123), ("C", 189, 118, 195, 118, 201, 123)],
                     outline=color, width=4)
        painter.path([("M", 137, 117), ("L", 127, 112)], outline=color, width=3)
        painter.path([("M", 247, 117), ("L", 257, 112)], outline=color, width=3)
        painter.path([("M", 145, 112), ("L", 155, 109)], outline=(255, 255, 255, 160), width=2)
    elif item == "glasses_star":
        for x in (160, 224):
            painter.star((x, 125), 25, (255, 255, 255, 36), color, 5)
            painter.star((x, 125), 17, None, color, 5)
        painter.line([(180, 125), (204, 125)], color, 4)
    else:
        for x in (160, 224):
            painter.ellipse((x - 24, 103, x + 24, 147), (255, 255, 255, 32), color, 3)
            painter.path([("M", x - 12, 113), ("C", x - 2, 104, x + 10, 106, x + 15, 115)],
                         outline=(255, 255, 255, 205), width=2.5)
        painter.path([("M", 184, 123), ("L", 200, 123)], outline=color, width=3.5)


def _draw_necklace(painter: _Painter, item: str) -> None:
    if item == "necklace_none":
        return
    color = _ACCESSORY_COLORS[item]
    painter.path([("M", 169, 218), ("C", 177, 245, 207, 245, 215, 218)],
                 outline=color, width=3)
    if item == "necklace_pearl":
        for x, y in ((174, 226), (180, 235), (188, 240), (196, 240), (204, 235), (210, 226)):
            painter.ellipse((x - 3, y - 3, x + 3, y + 3), _CREAM, color, 1)
        painter.ellipse((186, 240, 198, 256), color, _OUTLINE, 1.4)
    else:
        jewel = (185, 243, 199, 258)
        if item == "necklace_moon":
            painter.arc((183, 237, 202, 260), 50, 320, color, 4)
            painter.star((199, 243), 4, _PALE_GOLD)
        else:
            painter.star((192, 249), 8, color, _OUTLINE, points=4)
            painter.ellipse(jewel, (255, 255, 255, 100), None)


def _draw_wings(painter: _Painter, item: str) -> None:
    if item == "wings_none":
        return
    color = _ACCESSORY_COLORS[item]
    shade = (color[0] // 2, color[1] // 2, color[2] // 2, color[3])
    if item == "wings_phoenix":
        left = [("M", 145, 239), ("C", 112, 197, 71, 190, 52, 211),
                ("C", 80, 215, 67, 237, 49, 250), ("C", 83, 247, 98, 261, 110, 286),
                ("C", 122, 265, 135, 252, 145, 239), ("Z",)]
        right = [("M", 239, 239), ("C", 272, 197, 313, 190, 332, 211),
                 ("C", 304, 215, 317, 237, 335, 250), ("C", 301, 247, 286, 261, 274, 286),
                 ("C", 262, 265, 249, 252, 239, 239), ("Z",)]
    else:
        left = [("M", 145, 240), ("C", 121, 203, 78, 183, 56, 201),
                ("C", 36, 221, 59, 244, 92, 253), ("C", 59, 254, 52, 281, 75, 294),
                ("C", 100, 303, 127, 270, 145, 240), ("Z",)]
        right = [("M", 239, 240), ("C", 263, 203, 306, 183, 328, 201),
                 ("C", 348, 221, 325, 244, 292, 253), ("C", 325, 254, 332, 281, 309, 294),
                 ("C", 284, 303, 257, 270, 239, 240), ("Z",)]
    _filled_path(painter, left, color, shade, 2)
    _filled_path(painter, right, color, shade, 2)
    for coords in (
        [(140, 244), (95, 214), (63, 208)],
        [(140, 247), (96, 258), (71, 284)],
        [(244, 244), (289, 214), (321, 208)],
        [(244, 247), (288, 258), (313, 284)],
    ):
        painter.path([("M", *coords[0]), ("Q", *coords[1], *coords[2])],
                     outline=(255, 255, 255, 150), width=2.5)


def _draw_hair_accessory(painter: _Painter, item: str) -> None:
    if item == "hair_accessory_none":
        return
    color = _ACCESSORY_COLORS[item]
    if item == "hair_accessory_bow":
        _filled_path(painter, [("M", 244, 76), ("C", 258, 58, 279, 61, 280, 78),
                               ("C", 278, 93, 259, 96, 244, 84), ("Z",)], color)
        _filled_path(painter, [("M", 246, 81), ("C", 230, 61, 215, 69, 218, 83),
                               ("C", 222, 96, 236, 94, 246, 86), ("Z",)],
                     (235, 128, 156, 255))
        painter.ellipse((240, 75, 251, 87), _PALE_GOLD, _OUTLINE, 1)
    elif item == "hair_accessory_flower":
        for angle in range(0, 360, 72):
            x = 245 + math.cos(math.radians(angle)) * 11
            y = 81 + math.sin(math.radians(angle)) * 11
            painter.ellipse((x - 8, y - 8, x + 8, y + 8), color, _OUTLINE, 1)
        painter.ellipse((240, 76, 251, 87), _PALE_GOLD, _OUTLINE, 1)
        painter.path([("M", 243, 94), ("Q", 232, 105, 221, 105)],
                     outline=(95, 145, 105, 255), width=3)
    elif item == "hair_accessory_tiara":
        painter.path([("M", 151, 62), ("L", 163, 36), ("L", 178, 53), ("L", 192, 28),
                      ("L", 207, 53), ("L", 222, 36), ("L", 233, 62)],
                     outline=color, width=5)
        for x in (163, 178, 192, 207, 222):
            painter.star((x, 48 if x == 192 else 55), 4, _PALE_GOLD)
    else:
        painter.path([("M", 122, 83), ("C", 153, 68, 230, 68, 262, 83)],
                     outline=color, width=5)
        painter.path([("M", 240, 76), ("C", 247, 83, 249, 93, 246, 102)],
                     outline=color, width=5)
        painter.path([("M", 132, 79), ("C", 155, 68, 170, 68, 181, 70)],
                     outline=(255, 255, 255, 150), width=2)


def _draw_accessory(painter: _Painter, item: str) -> None:
    if item == "accessory_none":
        return
    color = _ACCESSORY_COLORS[item]
    if item == "accessory_scarf":
        _filled_path(painter, [("M", 169, 210), ("C", 181, 222, 203, 222, 215, 210),
                               ("L", 224, 236), ("C", 205, 255, 179, 255, 160, 236), ("Z",)],
                     color)
        painter.path([("M", 177, 235), ("L", 171, 274), ("L", 187, 265), ("L", 191, 241)],
                     fill=color, outline=_OUTLINE, width=1.8)
        painter.path([("M", 183, 218), ("C", 194, 225, 203, 223, 211, 218)],
                     outline=(255, 192, 168, 255), width=2)
    elif item == "accessory_star":
        for x in (108, 276):
            painter.path([("M", x, 136), ("L", x, 153)], outline=(114, 89, 90, 255), width=2)
            painter.star((x, 160), 11, color, _OUTLINE)
    else:
        painter.path([("M", 108, 139), ("Q", 115, 145, 121, 139)],
                     outline=(115, 75, 86, 255), width=2)
        painter.path([("M", 263, 139), ("Q", 270, 145, 277, 139)],
                     outline=(115, 75, 86, 255), width=2)
        painter.star((111, 149), 6, color)
        painter.star((274, 149), 6, color)


def _draw_empty(_: _Painter) -> None:
    return


def _write_layer(name: str, draw_layer: Callable[[_Painter], None]) -> Path:
    painter = _Painter()
    draw_layer(painter)
    _ASSET_DIRECTORY.mkdir(parents=True, exist_ok=True)
    target = _ASSET_DIRECTORY / f"{name}.png"
    painter.finish().save(target, optimize=True)
    return target


def generate_default_assets() -> list[Path]:
    generated: list[Path] = []
    for skin_key, palette in _SKINS.items():
        for face_key in sorted(_FACE_SHAPES):
            name = f"body_{skin_key}_{face_key}"
            generated.append(
                _write_layer(
                    name,
                    lambda painter, values=palette, face=face_key: _draw_body(
                        painter, values[0], values[1], values[2], face
                    ),
                )
            )
    for style in sorted(_HAIR_STYLES):
        for color_key, palette in _HAIR_COLORS.items():
            generated.append(
                _write_layer(
                    f"back_{style}_{color_key}",
                    lambda painter, shape=style, colors=palette: _draw_hair_back(
                        painter, shape, colors
                    ),
                )
            )
            generated.append(
                _write_layer(
                    f"front_{style}_{color_key}",
                    lambda painter, shape=style, colors=palette: _draw_hair_front(
                        painter, shape, colors
                    ),
                )
            )
    drawers: dict[str, Callable[[_Painter], None]] = {}
    for item in (
        "style_explorer", "style_mage", "style_knight", "style_scholar",
        "style_warrior", "style_mage_path", "style_archer", "style_healer",
    ):
        drawers[item] = lambda painter, value=item: _draw_style(painter, value)
    for item in _EYE_STYLES:
        drawers[item] = lambda painter, value=item: _draw_eyes(painter, value)
    for item in _MOUTH_STYLES:
        drawers[item] = lambda painter, value=item: _draw_mouth(painter, value)
    for item in _EXPRESSIONS:
        drawers[item] = lambda painter, value=item: _draw_expression(painter, value)
    for item in _TOP_PALETTES:
        drawers[item] = lambda painter, value=item: _draw_top(painter, value)
    for item in _BOTTOM_PALETTES:
        drawers[item] = lambda painter, value=item: _draw_bottom(painter, value)
    for item in _SHOE_COLORS:
        drawers[item] = lambda painter, value=item: _draw_shoes(painter, value)
    for item in (
        "hat_none", "hat_wizard", "hat_crown", "hat_beret", "hat_academy",
        "hat_flower", "hat_mage_hood", "glasses_none", "glasses_round", "glasses_star",
        "glasses_moon", "bag_none", "bag_satchel", "bag_backpack", "bag_blossom",
        "necklace_none", "necklace_pearl", "necklace_moon", "necklace_gem",
        "wings_none", "wings_fairy", "wings_phoenix", "wings_moon",
        "hair_accessory_none", "hair_accessory_bow", "hair_accessory_flower",
        "hair_accessory_ribbon", "hair_accessory_tiara", "accessory_none",
        "accessory_scarf", "accessory_star", "accessory_charm",
    ):
        if item.startswith("hat_"):
            drawer = lambda painter, value=item: _draw_hat(painter, value)
        elif item.startswith("glasses_"):
            drawer = lambda painter, value=item: _draw_glasses(painter, value)
        elif item.startswith("bag_"):
            drawer = lambda painter, value=item: _draw_bag(painter, value)
        elif item.startswith("necklace_"):
            drawer = lambda painter, value=item: _draw_necklace(painter, value)
        elif item.startswith("wings_"):
            drawer = lambda painter, value=item: _draw_wings(painter, value)
        elif item.startswith("hair_accessory_"):
            drawer = lambda painter, value=item: _draw_hair_accessory(painter, value)
        else:
            drawer = lambda painter, value=item: _draw_accessory(painter, value)
        drawers[item] = drawer
    for item in ("armor_none", "armor_plate", "armor_arcane", "armor_leather", "armor_healer"):
        drawers[item] = lambda painter, value=item: _draw_armor(painter, value)
    for item in ("gloves_none", "gloves_gauntlets", "gloves_archer", "gloves_caster", "gloves_healer"):
        drawers[item] = lambda painter, value=item: _draw_gloves(painter, value)
    for item in ("belt_none", "belt_warrior", "belt_mage", "belt_archer", "belt_healer"):
        drawers[item] = lambda painter, value=item: _draw_belt(painter, value)
    for item in ("weapon_none", "weapon_sword_shield", "weapon_mage_staff",
                 "weapon_bow", "weapon_healer_staff"):
        drawers[item] = lambda painter, value=item: _draw_weapon(painter, value)
    for item in ("effect_none", "effect_arcane", "effect_heal"):
        drawers[item] = lambda painter, value=item: _draw_magic_effect(painter, value)
    for name, drawer in drawers.items():
        generated.append(_write_layer(name, drawer))
    return generated


def validate_custom_layer(data: bytes) -> Image.Image:
    if not isinstance(data, bytes) or not data or len(data) > 2_000_000:
        raise ValueError("A PNG layer must be provided and be no larger than 2 MB.")
    try:
        image = Image.open(BytesIO(data))
        if image.format != "PNG" or image.mode != "RGBA" or image.size != IMAGE_SIZE:
            raise ValueError(
                "Character layers must be transparent RGBA PNGs sized 384 × 512."
            )
        image.load()
    except (OSError, Image.DecompressionBombError) as error:
        raise ValueError("The uploaded character layer is not a valid PNG.") from error
    return image


def save_custom_layer(asset_key: str, data: bytes) -> Path:
    if not re.fullmatch(r"custom_[a-z0-9_]{1,60}", asset_key):
        raise ValueError("The custom image key is invalid.")
    image = validate_custom_layer(data)
    _ASSET_DIRECTORY.mkdir(parents=True, exist_ok=True)
    target = _ASSET_DIRECTORY / f"{asset_key}.png"
    try:
        with target.open("xb") as output:
            image.save(output, format="PNG", optimize=True)
    except FileExistsError as error:
        raise ValueError("An image already exists for this item.") from error
    except OSError:
        target.unlink(missing_ok=True)
        raise
    return target


def validate_asset_key(category: str, asset_key: str) -> str:
    if not isinstance(asset_key, str) or not re.fullmatch(
        r"[a-z0-9_]{1,100}", asset_key
    ):
        raise ValueError("The character appearance contains an invalid asset key.")
    if asset_key.startswith("custom_"):
        _load_layer(asset_key)
    elif category == "skin":
        if asset_key not in _SKINS:
            raise ValueError("The selected skin image does not exist.")
    elif category == "face":
        if asset_key not in _FACE_SHAPES:
            raise ValueError("The selected face image does not exist.")
    elif category == "hair":
        if asset_key not in _HAIR_STYLES:
            raise ValueError("The selected hairstyle image does not exist.")
    elif category == "hair_color":
        if asset_key not in _HAIR_COLORS:
            raise ValueError("The selected hair-color image does not exist.")
    else:
        prefix = _CATEGORY_PREFIXES.get(category)
        if prefix is None or not asset_key.startswith(prefix):
            raise ValueError("The image does not match the selected item category.")
        _load_layer(asset_key)
    return asset_key


def _load_layer(name: str) -> Image.Image:
    if not re.fullmatch(r"[a-z0-9_]{1,100}", name):
        raise ValueError("The character appearance contains an invalid asset key.")
    path = _ASSET_DIRECTORY / f"{name}.png"
    image = Image.open(path)
    if image.format != "PNG" or image.mode != "RGBA" or image.size != IMAGE_SIZE:
        raise ValueError(f"Character asset `{name}` has an incompatible format.")
    return image.copy()


def render_character_png(assets_by_category: dict[str, str]) -> bytes:
    base_skin = (
        assets_by_category["skin"]
        if assets_by_category["skin"] in _SKINS
        else "skin_peach"
    )
    base_face = (
        assets_by_category["face"]
        if assets_by_category["face"] in _FACE_SHAPES
        else "face_round"
    )
    hair_style = (
        assets_by_category["hair"]
        if assets_by_category["hair"] in _HAIR_STYLES
        else "hair_short"
    )
    hair_color = (
        assets_by_category["hair_color"]
        if assets_by_category["hair_color"] in _HAIR_COLORS
        else "hair_brown"
    )
    ordered_layers = [
        ("effect", assets_by_category["effect"]),
        ("wings", assets_by_category["wings"]),
        ("style", assets_by_category["style"]),
        ("hair_back", f"back_{hair_style}_{hair_color}"),
        ("bag", assets_by_category["bag"]),
        ("body", f"body_{base_skin}_{base_face}"),
    ]
    for category in ("skin", "face"):
        if assets_by_category[category].startswith("custom_"):
            ordered_layers.append((category, assets_by_category[category]))
    ordered_layers.extend(
        [
            ("bottom", assets_by_category["bottom"]),
            ("top", assets_by_category["top"]),
            ("armor", assets_by_category["armor"]),
            ("belt", assets_by_category["belt"]),
            ("gloves", assets_by_category["gloves"]),
            ("shoes", assets_by_category["shoes"]),
            ("eyes", assets_by_category["eyes"]),
            ("mouth", assets_by_category["mouth"]),
            ("expression", assets_by_category["expression"]),
            ("hair_front", f"front_{hair_style}_{hair_color}"),
            ("hair_accessory", assets_by_category["hair_accessory"]),
            ("hat", assets_by_category["hat"]),
            ("glasses", assets_by_category["glasses"]),
            ("necklace", assets_by_category["necklace"]),
            ("accessory", assets_by_category["accessory"]),
            ("weapon", assets_by_category["weapon"]),
        ]
    )
    for category in ("style", "top", "bottom", "shoes", "eyes", "mouth", "expression",
                    "hair", "hair_color", "hair_accessory", "hat", "glasses", "bag",
                    "necklace", "wings", "accessory", "armor", "gloves",
                    "belt", "weapon", "effect"):
        key = assets_by_category.get(category, "")
        if key.startswith("custom_") and (category, key) not in ordered_layers:
            ordered_layers.append((category, key))
    composite = Image.new("RGBA", IMAGE_SIZE, (0, 0, 0, 0))
    for _category, name in ordered_layers:
        composite.alpha_composite(_load_layer(name))
    output = BytesIO()
    composite.save(output, format="PNG", optimize=True)
    return output.getvalue()


def render_character_stage_png(
    assets_by_category: dict[str, str], zoom: float = 1.0
) -> bytes:
    if (
        not isinstance(zoom, (int, float))
        or isinstance(zoom, bool)
        or not math.isfinite(zoom)
        or not 0.8 <= zoom <= 1.2
    ):
        raise ValueError("Character preview zoom must be between 0.8 and 1.2.")
    stage_size = (576, 704)
    stage = Image.new("RGBA", stage_size, (18, 23, 49, 255))
    pixels = stage.load()
    for y in range(stage_size[1]):
        progress = y / stage_size[1]
        for x in range(stage_size[0]):
            distance = math.sqrt(((x - 288) / 340) ** 2 + ((y - 305) / 430) ** 2)
            glow = max(0, 1 - distance)
            top = (22, 31, 65)
            bottom = (48, 38, 78)
            r = round(top[0] * (1 - progress) + bottom[0] * progress + glow * 12)
            g = round(top[1] * (1 - progress) + bottom[1] * progress + glow * 9)
            b = round(top[2] * (1 - progress) + bottom[2] * progress + glow * 18)
            pixels[x, y] = (min(r, 255), min(g, 255), min(b, 255), 255)
    draw = ImageDraw.Draw(stage)
    draw.ellipse((105, 34, 471, 420), outline=(222, 191, 126, 90), width=2)
    draw.ellipse((123, 52, 453, 402), outline=(184, 171, 227, 70), width=1)
    for index in range(22):
        angle = math.tau * index / 22
        x = round(288 + math.cos(angle) * 183)
        y = round(226 + math.sin(angle) * 183)
        size = 2 if index % 3 else 3
        draw.ellipse((x - size, y - size, x + size, y + size),
                     fill=(255, 223, 151, 150 if index % 2 else 220))
    for x, y, radius in ((62, 116, 5), (506, 124, 4), (70, 330, 3), (504, 352, 5),
                         (117, 466, 3), (459, 471, 4), (289, 30, 3)):
        draw.regular_polygon((x, y, radius), 4, rotation=45,
                             fill=(255, 225, 164, 210))
    draw.ellipse((115, 580, 461, 666), fill=(7, 11, 28, 105))
    draw.ellipse((143, 587, 433, 646), fill=(125, 98, 175, 135),
                 outline=(224, 190, 129, 180), width=2)
    draw.ellipse((169, 592, 407, 635), outline=(217, 204, 245, 115), width=1)
    character = Image.open(BytesIO(render_character_png(assets_by_category))).convert("RGBA")
    bounds = character.getbbox()
    if bounds is None:
        raise ValueError("The character preview has no visible image layers.")
    character = character.crop(bounds)
    target_height = round(500 * zoom)
    target_width = round(character.width * target_height / character.height)
    character = character.resize(
        (target_width, target_height), Image.Resampling.LANCZOS
    )
    stage.alpha_composite(character, ((stage_size[0] - target_width) // 2, 620 - target_height))
    output = BytesIO()
    stage.save(output, format="PNG", optimize=True)
    return output.getvalue()


def thumbnail_png(
    assets_by_category: dict[str, str],
    category: str,
    asset_key: str,
) -> bytes:
    preview = dict(assets_by_category)
    preview[category] = asset_key
    return render_character_png(preview)


if __name__ == "__main__":
    print(f"Generated {len(generate_default_assets())} character layers.")
