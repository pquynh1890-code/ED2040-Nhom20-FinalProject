from __future__ import annotations

import random
from pathlib import Path

from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "assets" / "visuals"
SIZE = (320, 180)
SCALE = 3

NIGHT = "#0B1226"
NAVY = "#121D39"
BLUE = "#1D2D52"
PURPLE = "#342D5D"
PURPLE_LIGHT = "#66528D"
EMERALD = "#246452"
GREEN = "#3C8669"
GOLD = "#E8BD62"
GOLD_LIGHT = "#FFE39A"
STONE = "#45456B"
STONE_LIGHT = "#777494"
PAPER = "#E2C985"
PAPER_LIGHT = "#F5E7B8"
WOOD = "#50364A"
WOOD_LIGHT = "#875348"
INK = "#263451"


def _canvas() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    image = Image.new("RGB", SIZE, NIGHT)
    return image, ImageDraw.Draw(image)


def _stars(draw: ImageDraw.ImageDraw, seed: int = 41) -> None:
    randomizer = random.Random(seed)
    for _ in range(70):
        x = randomizer.randrange(4, SIZE[0] - 4)
        y = randomizer.randrange(5, 95)
        color = GOLD if randomizer.randrange(5) == 0 else "#8790B8"
        size = 2 if randomizer.randrange(4) == 0 else 1
        draw.rectangle((x, y, x + size, y + size), fill=color)


def _save(image: Image.Image, name: str) -> None:
    destination = OUTPUT / name
    OUTPUT.mkdir(parents=True, exist_ok=True)
    image.resize((SIZE[0] * SCALE, SIZE[1] * SCALE), Image.Resampling.NEAREST).save(
        destination,
        format="PNG",
        optimize=True,
    )


def world_hub() -> None:
    image, draw = _canvas()
    for y, color in ((0, NIGHT), (42, "#171C3A"), (82, "#28264F")):
        draw.rectangle((0, y, SIZE[0], y + 42), fill=color)
    _stars(draw)
    draw.rectangle((47, 22, 61, 36), fill=GOLD_LIGHT)
    draw.rectangle((43, 26, 65, 32), fill=GOLD_LIGHT)
    draw.rectangle((55, 17, 61, 41), fill="#D9A954")

    draw.polygon([(0, 115), (60, 53), (122, 116), (176, 65), (245, 120), (290, 76), (320, 110), (320, 180), (0, 180)], fill=BLUE)
    draw.polygon([(0, 134), (72, 81), (128, 132), (189, 84), (252, 139), (310, 93), (320, 103), (320, 180), (0, 180)], fill=NAVY)
    draw.polygon([(0, 153), (78, 118), (150, 151), (232, 112), (320, 150), (320, 180), (0, 180)], fill=PURPLE)

    # A lit academy sits above the valley as the main landmark.
    draw.rectangle((184, 82, 292, 139), fill="#202544")
    draw.rectangle((196, 70, 216, 139), fill=STONE)
    draw.rectangle((260, 70, 280, 139), fill=STONE)
    draw.rectangle((220, 57, 256, 139), fill=STONE_LIGHT)
    draw.polygon([(192, 70), (206, 54), (220, 70)], fill=GOLD)
    draw.polygon([(256, 70), (270, 54), (284, 70)], fill=GOLD)
    draw.polygon([(214, 58), (238, 37), (262, 58)], fill=GOLD_LIGHT)
    draw.rectangle((230, 93, 246, 139), fill=NIGHT)
    draw.rectangle((202, 83, 210, 94), fill=GOLD_LIGHT)
    draw.rectangle((266, 83, 274, 94), fill=GOLD_LIGHT)
    draw.rectangle((228, 70, 234, 80), fill=GOLD)
    draw.rectangle((240, 70, 246, 80), fill=GOLD)
    draw.rectangle((200, 105, 207, 113), fill="#93D7B3")
    draw.rectangle((269, 105, 276, 113), fill="#93D7B3")
    draw.rectangle((233, 104, 243, 139), fill="#453453")
    draw.rectangle((237, 118, 239, 124), fill=GOLD)
    draw.rectangle((182, 136, 294, 142), fill=GOLD)

    # Pixel trees frame a winding path toward the academy.
    for x, y, size in ((18, 123, 15), (43, 135, 12), (91, 126, 16), (119, 144, 12), (301, 127, 17), (275, 145, 11)):
        draw.rectangle((x + size // 2, y + size, x + size // 2 + 3, 170), fill=WOOD)
        draw.rectangle((x, y + 5, x + size, y + size + 8), fill=EMERALD)
        draw.rectangle((x + 3, y, x + size - 3, y + size), fill=GREEN)
        draw.rectangle((x + size // 2 - 2, y + 3, x + size // 2 + 2, y + 7), fill="#74B889")
    draw.polygon([(226, 140), (244, 140), (271, 180), (194, 180)], fill="#796043")
    draw.polygon([(232, 142), (239, 142), (249, 180), (218, 180)], fill=GOLD)
    draw.rectangle((0, 170, 320, 180), fill="#101A31")
    _save(image, "world_hub_pixel.png")


def adventure_journal() -> None:
    image, draw = _canvas()
    for y in range(0, 130, 16):
        for x in range(0, 320, 24):
            shade = STONE if (x // 24 + y // 16) % 2 else "#353955"
            draw.rectangle((x, y, x + 23, y + 15), fill=shade)
            draw.line((x, y + 15, x + 23, y + 15), fill="#292F49", width=2)
    draw.rectangle((0, 127, 320, 180), fill=WOOD)
    draw.rectangle((0, 129, 320, 136), fill=WOOD_LIGHT)
    for y in (149, 169):
        draw.line((0, y, 320, y), fill="#6F4546", width=2)
    for x in (34, 111, 209, 287):
        draw.rectangle((x, 137, x + 3, 180), fill="#3C2C42")

    # A parchment map pinned above a wide, open journal.
    draw.rectangle((26, 28, 102, 98), fill="#252A45")
    draw.rectangle((30, 24, 106, 92), fill=PAPER)
    draw.rectangle((36, 31, 100, 84), fill=PAPER_LIGHT)
    draw.polygon([(39, 72), (54, 46), (65, 61), (77, 42), (96, 70), (96, 83), (39, 83)], fill=GREEN)
    draw.line((42, 75, 58, 68, 67, 74, 84, 55, 95, 61), fill="#B96750", width=3)
    draw.rectangle((65, 59, 71, 65), fill=GOLD)
    draw.rectangle((32, 21, 104, 26), fill=GOLD)

    draw.polygon([(81, 113), (145, 93), (160, 100), (160, 151), (93, 155)], fill="#4B3448")
    draw.polygon([(160, 100), (177, 93), (239, 113), (227, 155), (160, 151)], fill="#4B3448")
    draw.polygon([(87, 108), (145, 91), (157, 97), (157, 145), (96, 149)], fill=PAPER)
    draw.polygon([(163, 97), (176, 91), (233, 108), (224, 149), (163, 145)], fill=PAPER_LIGHT)
    draw.line((160, 99, 160, 147), fill="#9A6B4E", width=3)
    for y, end in ((112, 145), (122, 141), (132, 146), (140, 136)):
        draw.line((103, y, end, y - 9), fill="#AB8A58", width=2)
    for y, end in ((112, 173), (122, 181), (132, 176), (140, 185)):
        draw.line((174, y - 9, end, y), fill="#B19A67", width=2)
    draw.rectangle((172, 115, 190, 121), fill="#B96750")
    draw.rectangle((194, 126, 202, 134), fill=GOLD)
    draw.rectangle((210, 108, 217, 115), fill=EMERALD)
    draw.rectangle((251, 43, 271, 61), fill="#293451")
    draw.rectangle((256, 39, 266, 61), fill=GOLD)
    draw.rectangle((259, 30, 263, 39), fill=GOLD_LIGHT)
    draw.rectangle((250, 58, 272, 64), fill="#B9754A")
    draw.line((272, 98, 293, 51), fill="#D4BA7A", width=3)
    draw.polygon([(291, 48), (299, 44), (296, 54)], fill=GOLD_LIGHT)
    draw.rectangle((113, 157, 207, 163), fill="#30263B")
    _save(image, "adventure_journal_pixel.png")


def hall_of_fame() -> None:
    image, draw = _canvas()
    draw.rectangle((0, 0, 320, 180), fill=NIGHT)
    draw.rectangle((0, 0, 320, 20), fill="#252341")
    draw.rectangle((0, 20, 320, 25), fill=GOLD)
    draw.rectangle((20, 25, 27, 147), fill=STONE_LIGHT)
    draw.rectangle((293, 25, 300, 147), fill=STONE_LIGHT)
    draw.rectangle((13, 25, 34, 32), fill=GOLD)
    draw.rectangle((286, 25, 307, 32), fill=GOLD)
    for x in (72, 246):
        draw.rectangle((x, 30, x + 7, 120), fill=STONE)
        draw.rectangle((x - 5, 30, x + 12, 36), fill=STONE_LIGHT)
        draw.rectangle((x - 5, 116, x + 12, 123), fill=GOLD)
        draw.polygon([(x - 13, 30), (x + 3, 10), (x + 19, 30)], fill=PURPLE)
        draw.rectangle((x - 2, 45, x + 4, 66), fill="#9DDAAE")
    draw.rectangle((30, 144, 290, 180), fill="#3A2D48")
    draw.polygon([(30, 144), (160, 111), (290, 144), (278, 180), (42, 180)], fill="#592F50")
    draw.line((34, 149, 160, 118, 286, 149), fill=GOLD, width=3)
    draw.rectangle((57, 147, 263, 152), fill="#C68C54")

    # Three distinct podium plinths, with the center trophy as the focus.
    draw.rectangle((55, 130, 113, 168), fill="#35405D")
    draw.rectangle((54, 127, 114, 134), fill=STONE_LIGHT)
    draw.rectangle((129, 111, 191, 168), fill="#625142")
    draw.rectangle((127, 107, 193, 116), fill=GOLD)
    draw.rectangle((207, 136, 265, 168), fill="#35405D")
    draw.rectangle((206, 133, 266, 140), fill=STONE_LIGHT)
    for x, label in ((78, "2"), (151, "1"), (229, "3")):
        draw.rectangle((x, 151, x + 13, 164), fill="#1B2540")
        draw.rectangle((x + 3, 154, x + 10, 161), fill=GOLD_LIGHT)
    draw.rectangle((151, 68, 169, 91), fill=GOLD)
    draw.rectangle((145, 66, 151, 82), fill=GOLD)
    draw.rectangle((169, 66, 175, 82), fill=GOLD)
    draw.rectangle((155, 58, 165, 68), fill=GOLD_LIGHT)
    draw.rectangle((146, 89, 174, 95), fill=GOLD)
    draw.rectangle((154, 95, 166, 105), fill="#C58D46")
    draw.rectangle((149, 104, 171, 109), fill=GOLD_LIGHT)
    for x, y in ((103, 45), (116, 35), (202, 39), (218, 49), (132, 52), (188, 53)):
        draw.rectangle((x, y, x + 2, y + 2), fill=GOLD_LIGHT)
    _save(image, "hall_of_fame_pixel.png")


def academy_classroom() -> None:
    image, draw = _canvas()
    draw.rectangle((0, 0, 320, 180), fill="#171B37")
    draw.rectangle((0, 0, 320, 21), fill=PURPLE)
    draw.rectangle((0, 22, 320, 26), fill=GOLD)
    draw.rectangle((18, 30, 302, 119), fill=STONE)
    for x in (34, 128, 222):
        draw.rectangle((x, 35, x + 65, 92), fill="#192746")
        draw.rectangle((x + 5, 40, x + 60, 87), fill="#57718A")
        draw.rectangle((x + 30, 40, x + 34, 88), fill=GOLD)
        draw.rectangle((x + 5, 62, x + 60, 66), fill=GOLD)
        draw.rectangle((x + 11, 51, x + 17, 57), fill=GOLD_LIGHT)
        draw.rectangle((x + 43, 74, x + 51, 82), fill=EMERALD)
    draw.rectangle((67, 102, 253, 135), fill="#242B4A")
    draw.rectangle((74, 108, 246, 128), fill="#42665F")
    draw.rectangle((81, 113, 237, 116), fill=GOLD)
    draw.rectangle((124, 115, 129, 121), fill=GOLD_LIGHT)
    draw.rectangle((188, 111, 199, 123), fill=PURPLE_LIGHT)
    draw.rectangle((0, 137, 320, 180), fill=WOOD)
    draw.rectangle((0, 137, 320, 145), fill=WOOD_LIGHT)
    for x in (35, 112, 190, 267):
        draw.rectangle((x, 113, x + 4, 161), fill="#372E44")
        draw.polygon([(x - 18, 125), (x + 20, 125), (x + 28, 132), (x - 25, 132)], fill="#A8794E")
        draw.rectangle((x - 10, 132, x + 14, 137), fill="#493849")
    _save(image, "academy_classroom_pixel.png")


def knowledge_library() -> None:
    image, draw = _canvas()
    draw.rectangle((0, 0, 320, 180), fill="#11182F")
    draw.rectangle((14, 10, 306, 156), fill=PURPLE)
    for x in (27, 119, 211):
        draw.rectangle((x, 18, x + 78, 140), fill="#1D2543")
        draw.rectangle((x - 4, 16, x + 82, 23), fill=GOLD)
        for y in (38, 73, 108):
            draw.rectangle((x + 4, y + 24, x + 74, y + 28), fill=WOOD_LIGHT)
            for offset, color in ((8, "#7D5263"), (22, "#426A67"), (37, "#B8874E"), (51, "#4E5682"), (64, "#54806D")):
                height = 15 + ((x + y + offset) % 8)
                draw.rectangle((x + offset, y + 25 - height, x + offset + 8, y + 24), fill=color)
                draw.rectangle((x + offset + 2, y + 25 - height, x + offset + 3, y + 22), fill=GOLD_LIGHT)
    draw.rectangle((0, 150, 320, 180), fill="#50394C")
    draw.rectangle((0, 150, 320, 156), fill=GOLD)
    draw.rectangle((137, 113, 183, 162), fill=GOLD)
    draw.polygon([(143, 111), (158, 99), (160, 148), (143, 153)], fill=PAPER)
    draw.polygon([(160, 99), (178, 111), (177, 153), (160, 148)], fill=PAPER_LIGHT)
    draw.line((160, 103, 160, 148), fill=WOOD_LIGHT, width=2)
    draw.rectangle((151, 122, 156, 127), fill=EMERALD)
    draw.rectangle((165, 117, 171, 122), fill=PURPLE_LIGHT)
    draw.rectangle((151, 133, 170, 135), fill="#A78956")
    _save(image, "knowledge_library_pixel.png")


def kindness_garden() -> None:
    image, draw = _canvas()
    draw.rectangle((0, 0, 320, 180), fill="#15213A")
    _stars(draw, seed=18)
    draw.polygon([(0, 108), (56, 68), (112, 112), (174, 58), (246, 112), (291, 77), (320, 100), (320, 180), (0, 180)], fill=BLUE)
    draw.polygon([(0, 128), (74, 98), (145, 130), (221, 88), (320, 129), (320, 180), (0, 180)], fill=EMERALD)
    draw.rectangle((0, 147, 320, 180), fill="#1D493F")
    for x, y in ((27, 92), (70, 116), (258, 96), (292, 120)):
        draw.rectangle((x + 8, y + 19, x + 12, 161), fill=WOOD)
        draw.rectangle((x, y + 7, x + 20, y + 25), fill="#246452")
        draw.rectangle((x + 4, y, x + 16, y + 11), fill=GREEN)
        draw.rectangle((x + 7, y + 4, x + 11, y + 8), fill="#A4D78D")
    draw.polygon([(0, 171), (89, 143), (148, 157), (231, 138), (320, 167), (320, 180), (0, 180)], fill="#98724B")
    draw.polygon([(0, 174), (98, 150), (146, 163), (227, 144), (320, 171), (320, 180), (0, 180)], fill=GOLD)
    for x, y in ((102, 132), (139, 128), (177, 121), (217, 128)):
        draw.rectangle((x, y, x + 5, y + 15), fill=GOLD)
        draw.rectangle((x - 3, y + 14, x + 8, y + 18), fill=WOOD_LIGHT)
        draw.rectangle((x + 2, y + 3, x + 4, y + 9), fill=GOLD_LIGHT)
    draw.rectangle((150, 105, 167, 130), fill="#D6A75A")
    draw.rectangle((157, 89, 160, 106), fill=GREEN)
    draw.rectangle((148, 91, 157, 100), fill="#69B789")
    draw.rectangle((161, 85, 172, 95), fill="#A5D58B")
    _save(image, "kindness_garden_pixel.png")


def game_portals() -> None:
    image, draw = _canvas()
    draw.rectangle((0, 0, 320, 180), fill=NIGHT)
    _stars(draw, seed=73)
    draw.polygon([(0, 138), (61, 110), (121, 138), (194, 102), (254, 137), (320, 106), (320, 180), (0, 180)], fill=PURPLE)
    draw.rectangle((0, 160, 320, 180), fill="#202542")
    portals = ((34, "#A99AF2"), (128, GOLD), (222, "#65C995"))
    for x, glow in portals:
        draw.rectangle((x, 64, x + 61, 147), fill="#20233F")
        draw.rectangle((x + 5, 58, x + 56, 141), fill=glow)
        draw.rectangle((x + 11, 65, x + 50, 134), fill="#131A31")
        draw.rectangle((x + 17, 73, x + 44, 128), fill=glow)
        draw.rectangle((x + 23, 80, x + 38, 118), fill="#1D2340")
        draw.rectangle((x - 4, 141, x + 65, 150), fill=GOLD if x == 128 else STONE_LIGHT)
    draw.rectangle((0, 151, 320, 160), fill="#3D3A54")
    _save(image, "game_center_portals_pixel.png")


def dungeon_corridor() -> None:
    image, draw = _canvas()
    draw.rectangle((0, 0, 320, 180), fill="#111629")
    for y in range(0, 116, 20):
        offset = 0 if (y // 20) % 2 == 0 else 20
        draw.rectangle((0, y, 320, y + 18), fill="#343650")
        for x in range(offset, 340, 40):
            draw.line((x, y, x, y + 18), fill="#242A42", width=2)
    draw.polygon([(0, 112), (112, 72), (208, 72), (320, 112), (320, 180), (0, 180)], fill="#27243E")
    draw.polygon([(0, 130), (120, 97), (200, 97), (320, 130), (320, 180), (0, 180)], fill="#4B3B50")
    draw.rectangle((114, 48, 206, 132), fill="#0B1020")
    draw.rectangle((123, 58, 197, 132), fill="#284C4B")
    draw.rectangle((131, 66, 189, 132), fill="#152D3C")
    draw.rectangle((137, 119, 183, 132), fill="#6F5548")
    for x in (40, 260):
        draw.rectangle((x, 42, x + 12, 101), fill=WOOD)
        draw.rectangle((x - 5, 37, x + 17, 43), fill=STONE_LIGHT)
        draw.polygon([(x - 1, 37), (x + 6, 20), (x + 13, 37)], fill=GOLD)
        draw.rectangle((x + 3, 26, x + 9, 36), fill=GOLD_LIGHT)
    draw.polygon([(136, 132), (184, 132), (241, 180), (79, 180)], fill="#6B5747")
    draw.polygon([(151, 132), (169, 132), (193, 180), (126, 180)], fill="#A27A4D")
    for x, y in ((29, 151), (77, 161), (226, 151), (285, 163)):
        draw.rectangle((x, y, x + 8, y + 3), fill="#C5B28D")
        draw.rectangle((x + 4, y - 4, x + 7, y + 4), fill="#C5B28D")
    _save(image, "dungeon_corridor_pixel.png")


def memory_chamber() -> None:
    image, draw = _canvas()
    draw.rectangle((0, 0, 320, 180), fill="#12172E")
    for y in range(0, 180, 24):
        for x in range(0, 320, 32):
            color = "#252B49" if (x // 32 + y // 24) % 2 else "#1C2541"
            draw.rectangle((x, y, x + 30, y + 22), fill=color)
    draw.rectangle((17, 12, 303, 30), fill=PURPLE)
    draw.rectangle((17, 29, 303, 34), fill=GOLD)
    cards = ((49, 51, "#554A78"), (119, 51, "#315B59"), (189, 51, "#5A425E"), (259, 51, "#3A4B70"),
             (49, 111, "#3A4B70"), (119, 111, "#554A78"), (189, 111, "#315B59"), (259, 111, "#5A425E"))
    glyphs = ("star", "leaf", "moon", "gem", "gem", "star", "leaf", "moon")
    for (x, y, color), glyph in zip(cards, glyphs):
        draw.rectangle((x - 4, y - 4, x + 39, y + 48), fill="#0B1020")
        draw.rectangle((x, y, x + 35, y + 44), fill=color)
        draw.rectangle((x + 4, y + 4, x + 31, y + 40), fill="#1C2340")
        if glyph == "star":
            draw.polygon([(x + 17, y + 8), (x + 21, y + 19), (x + 32, y + 21), (x + 21, y + 25), (x + 17, y + 37), (x + 13, y + 25), (x + 3, y + 21), (x + 13, y + 19)], fill=GOLD_LIGHT)
        elif glyph == "leaf":
            draw.polygon([(x + 9, y + 29), (x + 12, y + 13), (x + 27, y + 8), (x + 25, y + 26), (x + 13, y + 34)], fill="#78CE98")
            draw.line((x + 11, y + 33, x + 25, y + 14), fill="#D1D98A", width=2)
        elif glyph == "moon":
            draw.ellipse((x + 7, y + 8, x + 29, y + 33), fill=GOLD_LIGHT)
            draw.ellipse((x + 14, y + 4, x + 34, y + 27), fill="#1C2340")
        else:
            draw.polygon([(x + 17, y + 7), (x + 29, y + 21), (x + 17, y + 37), (x + 5, y + 21)], fill="#78C7C4")
            draw.polygon([(x + 17, y + 11), (x + 24, y + 21), (x + 17, y + 31)], fill=GOLD_LIGHT)
    _save(image, "memory_chamber_pixel.png")


def login_gate() -> None:
    image, draw = _canvas()
    draw.rectangle((0, 0, 320, 180), fill=NIGHT)
    _stars(draw, seed=103)
    draw.rectangle((69, 35, 250, 159), fill=STONE)
    draw.rectangle((84, 48, 236, 159), fill=PURPLE)
    draw.rectangle((112, 66, 208, 159), fill="#11172C")
    draw.rectangle((119, 72, 201, 159), fill="#A78350")
    draw.rectangle((126, 79, 194, 159), fill="#17233D")
    draw.rectangle((133, 86, 187, 159), fill="#263D50")
    draw.rectangle((141, 93, 179, 159), fill="#3D7568")
    draw.rectangle((150, 104, 170, 124), fill=GOLD_LIGHT)
    draw.rectangle((67, 30, 252, 39), fill=GOLD)
    draw.rectangle((75, 42, 84, 155), fill=GOLD)
    draw.rectangle((236, 42, 245, 155), fill=GOLD)
    draw.rectangle((57, 156, 263, 165), fill=STONE_LIGHT)
    draw.polygon([(116, 66), (160, 28), (204, 66)], fill=GOLD)
    draw.rectangle((156, 18, 164, 34), fill=GOLD_LIGHT)
    draw.rectangle((0, 166, 320, 180), fill="#18233D")
    draw.polygon([(120, 164), (200, 164), (245, 180), (75, 180)], fill="#5A4B57")
    _save(image, "login_gate_pixel.png")


def registration_crest() -> None:
    image, draw = _canvas()
    draw.rectangle((0, 0, 320, 180), fill="#14182F")
    draw.rectangle((18, 18, 302, 162), fill="#252541")
    draw.rectangle((24, 24, 296, 156), fill=PURPLE)
    draw.rectangle((37, 37, 283, 143), fill="#202642")
    draw.polygon([(160, 34), (242, 64), (225, 125), (160, 150), (95, 125), (78, 64)], fill=GOLD)
    draw.polygon([(160, 42), (232, 68), (216, 119), (160, 141), (104, 119), (88, 68)], fill="#405C62")
    draw.polygon([(160, 55), (173, 82), (202, 86), (181, 105), (187, 132), (160, 118), (133, 132), (139, 105), (118, 86), (147, 82)], fill=GOLD_LIGHT)
    draw.rectangle((0, 158, 320, 180), fill=WOOD)
    draw.rectangle((0, 158, 320, 165), fill=WOOD_LIGHT)
    draw.rectangle((43, 138, 277, 146), fill=GOLD)
    draw.rectangle((49, 147, 271, 155), fill="#9E6C45")
    _save(image, "registration_crest_pixel.png")


def admin_tower() -> None:
    image, draw = _canvas()
    draw.rectangle((0, 0, 320, 180), fill="#0E162C")
    _stars(draw, seed=211)
    draw.polygon([(0, 127), (79, 78), (132, 127), (200, 54), (273, 126), (320, 88), (320, 180), (0, 180)], fill=BLUE)
    draw.rectangle((104, 49, 215, 153), fill=STONE)
    draw.rectangle((89, 69, 119, 153), fill="#52506F")
    draw.rectangle((201, 69, 231, 153), fill="#52506F")
    draw.rectangle((129, 32, 190, 153), fill=STONE_LIGHT)
    draw.polygon([(92, 70), (104, 49), (120, 70)], fill=GOLD)
    draw.polygon([(198, 70), (215, 49), (232, 70)], fill=GOLD)
    draw.polygon([(122, 33), (160, 8), (198, 33)], fill=GOLD_LIGHT)
    for x in (98, 210, 140, 171):
        draw.rectangle((x, 82, x + 8, 96), fill=GOLD)
    draw.rectangle((147, 108, 173, 153), fill="#11172C")
    draw.rectangle((154, 119, 158, 124), fill=GOLD_LIGHT)
    draw.rectangle((0, 153, 320, 180), fill="#18213A")
    draw.polygon([(139, 153), (181, 153), (219, 180), (101, 180)], fill="#6D5847")
    draw.line((160, 0, 160, 8), fill=GOLD, width=3)
    _save(image, "admin_tower_pixel.png")


if __name__ == "__main__":
    world_hub()
    adventure_journal()
    hall_of_fame()
    academy_classroom()
    knowledge_library()
    kindness_garden()
    game_portals()
    dungeon_corridor()
    memory_chamber()
    login_gate()
    registration_crest()
    admin_tower()
