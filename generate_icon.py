from pathlib import Path
import math
import struct
import zlib


SIZE = 256
ROOT = Path(__file__).resolve().parent
PNG_PATH = ROOT / "app_icon.png"
ICO_PATH = ROOT / "app_icon.ico"


def clamp(value, low=0, high=255):
    return max(low, min(high, int(value)))


def blend(base, top):
    tr, tg, tb, ta = top
    br, bg, bb, ba = base
    alpha = ta / 255.0
    inv = 1.0 - alpha
    return (
        clamp(tr * alpha + br * inv),
        clamp(tg * alpha + bg * inv),
        clamp(tb * alpha + bb * inv),
        255,
    )


pixels = [[(0, 0, 0, 0) for _ in range(SIZE)] for _ in range(SIZE)]


def set_pixel(x, y, color):
    if 0 <= x < SIZE and 0 <= y < SIZE:
        pixels[y][x] = blend(pixels[y][x], color)


def fill_rounded_rect(x0, y0, x1, y1, radius, color_fn):
    for y in range(y0, y1):
        for x in range(x0, x1):
            dx = 0
            dy = 0
            if x < x0 + radius:
                dx = x0 + radius - x
            elif x >= x1 - radius:
                dx = x - (x1 - radius - 1)
            if y < y0 + radius:
                dy = y0 + radius - y
            elif y >= y1 - radius:
                dy = y - (y1 - radius - 1)
            if dx * dx + dy * dy <= radius * radius:
                color = color_fn(x, y) if callable(color_fn) else color_fn
                set_pixel(x, y, color)


def fill_circle(cx, cy, radius, color):
    r2 = radius * radius
    for y in range(cy - radius, cy + radius + 1):
        for x in range(cx - radius, cx + radius + 1):
            dx = x - cx
            dy = y - cy
            if dx * dx + dy * dy <= r2:
                set_pixel(x, y, color)


def draw_line(x0, y0, x1, y1, width, color):
    half = width / 2.0
    min_x = int(min(x0, x1) - width - 1)
    max_x = int(max(x0, x1) + width + 1)
    min_y = int(min(y0, y1) - width - 1)
    max_y = int(max(y0, y1) + width + 1)
    dx = x1 - x0
    dy = y1 - y0
    length_sq = dx * dx + dy * dy or 1

    for y in range(min_y, max_y + 1):
        for x in range(min_x, max_x + 1):
            t = ((x - x0) * dx + (y - y0) * dy) / length_sq
            t = max(0.0, min(1.0, t))
            px = x0 + t * dx
            py = y0 + t * dy
            dist = math.hypot(x - px, y - py)
            if dist <= half:
                set_pixel(x, y, color)


def write_png(path):
    rows = []
    for row in pixels:
        rows.append(b"\x00" + b"".join(bytes(pixel) for pixel in row))
    raw = b"".join(rows)

    def chunk(tag, data):
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw, 9))
    png += chunk(b"IEND", b"")
    path.write_bytes(png)
    return png


def write_ico(path, png_bytes):
    header = struct.pack("<HHH", 0, 1, 1)
    entry = struct.pack(
        "<BBBBHHII",
        0,
        0,
        0,
        0,
        1,
        32,
        len(png_bytes),
        6 + 16,
    )
    path.write_bytes(header + entry + png_bytes)


def main():
    background = (245, 248, 255, 255)
    for y in range(SIZE):
        for x in range(SIZE):
            pixels[y][x] = background

    fill_circle(64, 72, 44, (15, 23, 42, 18))
    fill_circle(205, 198, 60, (59, 130, 246, 14))

    shadow_offset = 10
    fill_rounded_rect(
        28 + shadow_offset,
        28 + shadow_offset,
        228 + shadow_offset,
        228 + shadow_offset,
        52,
        lambda _x, _y: (15, 23, 42, 34),
    )

    def card_color(_x, y):
        ratio = (y - 28) / 200.0
        top = (24, 40, 72)
        bottom = (37, 99, 235)
        return tuple(
            clamp(top[i] * (1 - ratio) + bottom[i] * ratio) for i in range(3)
        ) + (255,)

    fill_rounded_rect(28, 28, 228, 228, 52, card_color)

    fill_circle(76, 70, 22, (255, 255, 255, 22))
    fill_circle(182, 178, 30, (255, 255, 255, 16))

    envelope_fill = (255, 255, 255, 255)
    fill_rounded_rect(58, 78, 198, 182, 18, envelope_fill)

    flap_color = (219, 234, 254, 255)
    for y in range(88, 148):
        t = (y - 88) / 60.0
        left = int(66 + 58 * t)
        right = int(190 - 58 * t)
        for x in range(left, right + 1):
            set_pixel(x, y, flap_color)

    line = (37, 99, 235, 255)
    draw_line(66, 94, 128, 142, 10, line)
    draw_line(190, 94, 128, 142, 10, line)
    draw_line(66, 166, 112, 132, 8, line)
    draw_line(190, 166, 144, 132, 8, line)

    accent = (24, 40, 72, 255)
    draw_line(104, 108, 104, 154, 12, accent)
    draw_line(152, 108, 152, 154, 12, accent)
    draw_line(104, 131, 152, 131, 12, accent)

    png_bytes = write_png(PNG_PATH)
    write_ico(ICO_PATH, png_bytes)
    print(PNG_PATH)
    print(ICO_PATH)


if __name__ == "__main__":
    main()
