
from __future__ import annotations

from functools import lru_cache
from functools import lru_cache
from io import BytesIO
from pathlib import Path

from PIL import Image


_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_ART_DIR = _PROJECT_ROOT / "assets" / "games" / "quiz_battle"

_ARENA_PATH = _ART_DIR / "quiz_battle_arena.png"
_SLIME_PATH = _ART_DIR / "quiz_battle_slime.png"


@lru_cache(maxsize=1)
def _load_arena() -> Image.Image:
    with Image.open(_ARENA_PATH) as image:
        return image.convert("RGBA")


@lru_cache(maxsize=1)
def _load_slime() -> Image.Image:
    with Image.open(_SLIME_PATH) as image:
        return image.convert("RGBA")


@lru_cache(maxsize=32)
def build_scene(character_png: bytes) -> bytes:
    """Ghép nhân vật và Slime vào đấu trường Quiz Battle."""
    arena = _load_arena().copy()

    with Image.open(BytesIO(character_png)) as image:
        player = image.convert("RGBA")

    slime = _load_slime().copy()

    width, height = arena.size

    # Giữ nguyên tỷ lệ nhân vật, đặt chân nhân vật sát mặt đất.
    player_height = int(height * 0.57)
    player_width = int(player.width * player_height / player.height)
    player = player.resize((player_width, player_height), Image.Resampling.LANCZOS)

    slime_height = int(height * 0.34)
    slime_width = int(slime.width * slime_height / slime.height)
    slime = slime.resize((slime_width, slime_height), Image.Resampling.NEAREST)

    # Vị trí hai nhân vật trong đấu trường.
    player_x = int(width * 0.20)
    player_y = int(height * 0.94) - player.height

    slime_x = int(width * 0.70)
    slime_y = int(height * 0.94) - slime.height

    arena.alpha_composite(player, (player_x, player_y))
    arena.alpha_composite(slime, (slime_x, slime_y))

    output = BytesIO()
    arena.save(output, format="PNG")
    return output.getvalue()
