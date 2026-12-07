
from pathlib import Path
from PIL import Image, ImageDraw

# Thư mục gốc của EDUQUEST
ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "assets" / "games" / "quiz_battle"
OUTPUT.mkdir(parents=True, exist_ok=True)

SCALE = 4


def new_canvas(width, height, color):
    return Image.new("RGB", (width, height), color)


def save_pixel_art(image, filename):
    image = image.resize(
        (image.width * SCALE, image.height * SCALE),
        Image.Resampling.NEAREST,
    )
    image.save(OUTPUT / filename)


def draw_arena():
    width, height = 320, 180
    image = new_canvas(width, height, "#26345C")
    draw = ImageDraw.Draw(image)

    # Bầu trời và ánh sáng
    draw.rectangle((0, 0, width, 95), fill="#354A78")
    draw.rectangle((0, 95, width, 125), fill="#526B87")

    # Mặt trăng
    draw.ellipse((245, 17, 277, 49), fill="#FFE9A8")
    draw.ellipse((255, 11, 283, 39), fill="#354A78")

    # Các ngôi sao
    stars = [
        (28, 22), (78, 42), (135, 18), (190, 35),
        (215, 65), (55, 73), (290, 80),
    ]
    for x, y in stars:
        draw.rectangle((x, y, x + 3, y + 3), fill="#FFF2B2")

    # Lâu đài phía xa
    draw.rectangle((20, 55, 75, 115), fill="#596B91")
    draw.rectangle((30, 42, 43, 115), fill="#7889AD")
    draw.rectangle((58, 48, 70, 115), fill="#7889AD")
    draw.polygon([(27, 43), (36, 29), (46, 43)], fill="#C47B83")
    draw.polygon([(55, 49), (64, 35), (73, 49)], fill="#C47B83")
    draw.rectangle((43, 78, 53, 99), fill="#F6D58A")

    # Mặt đất
    draw.rectangle((0, 125, width, height), fill="#315B4A")
    draw.rectangle((0, 125, width, 132), fill="#65A66B")
    draw.rectangle((0, 151, width, 155), fill="#274738")

    # Các bụi cỏ
    for x in range(8, width, 25):
        draw.rectangle((x, 120, x + 4, 127), fill="#9AD477")
        draw.rectangle((x + 5, 123, x + 9, 127), fill="#9AD477")

    # Sàn đấu
    draw.ellipse((42, 126, 278, 169), fill="#263E50")
    draw.ellipse((50, 127, 270, 162), fill="#718A91")
    draw.ellipse((65, 132, 255, 155), fill="#9CB6A5")
    draw.ellipse((83, 137, 237, 151), fill="#B5C9AC")

    # Viền trang trí
    draw.rectangle((0, 0, width - 1, height - 1), outline="#182746", width=3)

    save_pixel_art(image, "quiz_battle_arena.png")


def draw_slime():
    width, height = 96, 96
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    # Bóng đổ
    draw.ellipse((15, 78, 82, 91), fill=(15, 35, 40, 90))

    # Thân Slime
    draw.ellipse((12, 30, 84, 86), fill="#238D62")
    draw.rectangle((19, 53, 77, 76), fill="#36BD80")
    draw.ellipse((19, 25, 77, 77), fill="#36BD80")

    # Viền và phần đáy
    draw.arc((12, 30, 84, 86), 180, 360, fill="#176D50", width=4)
    draw.rectangle((20, 72, 76, 79), fill="#279C6C")

    # Ánh sáng trên thân
    draw.ellipse((26, 36, 43, 51), fill="#9CF5B9")
    draw.rectangle((31, 32, 42, 35), fill="#C4FFD0")
    draw.rectangle((23, 45, 27, 53), fill="#79EBA6")

    # Mắt
    draw.ellipse((35, 54, 43, 65), fill="#173D43")
    draw.ellipse((57, 54, 65, 65), fill="#173D43")
    draw.rectangle((37, 55, 39, 58), fill="#FFFFFF")
    draw.rectangle((59, 55, 61, 58), fill="#FFFFFF")

    # Má hồng
    draw.ellipse((27, 65, 35, 70), fill="#F58D9A")
    draw.ellipse((65, 65, 73, 70), fill="#F58D9A")

    # Miệng cười
    draw.arc((43, 61, 57, 74), 10, 170, fill="#14533F", width=2)

    # Chiếc lá nhỏ trên đầu
    draw.polygon(
        [(47, 29), (49, 15), (57, 8), (59, 20), (53, 29)],
        fill="#A8E66B",
    )
    draw.line((49, 26, 56, 13), fill="#4F9E50", width=2)

    # Viền pixel
    draw.rectangle((16, 72, 22, 76), fill="#238D62")
    draw.rectangle((72, 72, 78, 76), fill="#238D62")

    image = image.resize(
        (width * SCALE, height * SCALE),
        Image.Resampling.NEAREST,
    )
    image.save(OUTPUT / "quiz_battle_slime.png")


if __name__ == "__main__":
    draw_arena()
    draw_slime()
    print("Đã tạo xong hình Pixel Art:")
    print(OUTPUT / "quiz_battle_arena.png")
    print(OUTPUT / "quiz_battle_slime.png")
