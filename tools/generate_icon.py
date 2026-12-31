"""Generate the System Info application icon in PNG, ICO and ICNS formats.

The icon is a rounded teal-to-blue gradient tile holding a white desktop
monitor with a processor chip on its screen and an amber information badge.

Run from the repository root:

    python tools/generate_icon.py
"""

from __future__ import annotations

import io
import struct
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
PACKAGE = ROOT / "src" / "system_info"
PACKAGING_ICON = ROOT / "packaging" / "linux" / "system-info.png"

S = 2048
FINAL_SIZE = 1024
PACKAGE_SIZE = 256
ABOUT_SIZE = 96

GRADIENT_START = (15, 118, 110)   # teal-700
GRADIENT_END = (37, 99, 235)      # blue-600
INK = (15, 23, 42, 255)           # slate-900
AMBER = (251, 191, 36, 255)       # amber-400


def lerp(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    """Linearly interpolate between two RGB colors."""
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def diagonal_gradient(size: int) -> Image.Image:
    """Top-left to bottom-right color gradient."""
    small = 256
    gradient = Image.new("RGB", (small, small))
    pixels = gradient.load()
    for y in range(small):
        for x in range(small):
            pixels[x, y] = lerp(
                GRADIENT_START, GRADIENT_END, (x + y) / (2 * (small - 1))
            )
    return gradient.resize((size, size), Image.Resampling.BICUBIC)


def rounded_mask(width: int, height: int, radius: int) -> Image.Image:
    """Anti-aliased rounded-rectangle mask."""
    mask = Image.new("L", (width, height), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [0, 0, width - 1, height - 1], radius=radius, fill=255
    )
    return mask


def draw_icon(size: int = S) -> Image.Image:
    """Render the icon at the given (supersampled) size."""
    background = diagonal_gradient(size).convert("RGBA")
    tile_radius = int(size * 0.22)
    tile_mask = rounded_mask(size, size, tile_radius)
    background.putalpha(tile_mask)

    highlight = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(highlight).ellipse(
        [int(-0.35 * size), int(-0.55 * size), int(0.95 * size), int(0.45 * size)],
        fill=(255, 255, 255, 44),
    )
    highlight = highlight.filter(ImageFilter.GaussianBlur(int(0.04 * size)))
    highlight.putalpha(ImageChops.multiply(highlight.getchannel("A"), tile_mask))
    background = Image.alpha_composite(background, highlight)

    # Monitor shadow.
    shadow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        [
            int(0.18 * size),
            int(0.23 * size),
            int(0.82 * size),
            int(0.68 * size),
        ],
        radius=int(0.05 * size),
        fill=(8, 15, 35, 95),
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(int(0.018 * size)))
    background = Image.alpha_composite(background, shadow)

    draw = ImageDraw.Draw(background)

    # Monitor body.
    body = [
        int(0.17 * size),
        int(0.19 * size),
        int(0.83 * size),
        int(0.64 * size),
    ]
    draw.rounded_rectangle(body, radius=int(0.045 * size), fill=(255, 255, 255, 255))

    # Screen.
    inset = int(0.035 * size)
    screen = [
        body[0] + inset,
        body[1] + inset,
        body[2] - inset,
        body[3] - inset,
    ]
    draw.rounded_rectangle(screen, radius=int(0.024 * size), fill=(15, 23, 42, 255))

    # Stand neck and base.
    draw.rounded_rectangle(
        [
            int(0.445 * size),
            int(0.64 * size),
            int(0.555 * size),
            int(0.745 * size),
        ],
        radius=int(0.018 * size),
        fill=(226, 232, 240, 255),
    )
    draw.rounded_rectangle(
        [
            int(0.34 * size),
            int(0.735 * size),
            int(0.66 * size),
            int(0.79 * size),
        ],
        radius=int(0.02 * size),
        fill=(255, 255, 255, 255),
    )

    # Processor chip on the left of the screen.
    chip_cx = int(0.40 * size)
    chip_cy = int(0.415 * size)
    chip_half = int(0.105 * size)
    chip_width = max(6, int(0.024 * size))
    draw.rounded_rectangle(
        [
            chip_cx - chip_half,
            chip_cy - chip_half,
            chip_cx + chip_half,
            chip_cy + chip_half,
        ],
        radius=int(0.024 * size),
        outline=(255, 255, 255, 255),
        width=chip_width,
    )
    inner = int(0.045 * size)
    draw.rounded_rectangle(
        [
            chip_cx - inner,
            chip_cy - inner,
            chip_cx + inner,
            chip_cy + inner,
        ],
        radius=int(0.014 * size),
        fill=AMBER,
    )
    pin_length = int(0.045 * size)
    pin_width = int(0.016 * size)
    pin_inset = int(0.062 * size)
    for offset in (-pin_inset, 0, pin_inset):
        # Top and bottom pins.
        for direction in (-1, 1):
            y_edge = chip_cy + direction * chip_half
            y_tip = y_edge + direction * pin_length
            draw.rounded_rectangle(
                [
                    chip_cx + offset - pin_width // 2,
                    min(y_edge, y_tip),
                    chip_cx + offset + pin_width // 2,
                    max(y_edge, y_tip),
                ],
                radius=pin_width // 2,
                fill=(255, 255, 255, 255),
            )
        # Left and right pins.
        for direction in (-1, 1):
            x_edge = chip_cx + direction * chip_half
            x_tip = x_edge + direction * pin_length
            draw.rounded_rectangle(
                [
                    min(x_edge, x_tip),
                    chip_cy + offset - pin_width // 2,
                    max(x_edge, x_tip),
                    chip_cy + offset + pin_width // 2,
                ],
                radius=pin_width // 2,
                fill=(255, 255, 255, 255),
            )

    # Three information bars beside the chip.
    bar_x = int(0.57 * size)
    bar_height = int(0.022 * size)
    for offset, width, color in (
        (-0.072, 0.155, (103, 232, 249, 255)),
        (0.0, 0.115, (255, 255, 255, 255)),
        (0.072, 0.135, AMBER),
    ):
        y_center = chip_cy + int(offset * size)
        draw.rounded_rectangle(
            [
                bar_x,
                y_center - bar_height // 2,
                bar_x + int(width * size),
                y_center + bar_height // 2,
            ],
            radius=bar_height // 2,
            fill=color,
        )

    # Information badge in the lower-right corner.
    badge_radius = int(0.145 * size)
    badge_x = int(0.735 * size)
    badge_y = int(0.745 * size)
    ring_radius = badge_radius + max(4, int(0.020 * size))
    draw.ellipse(
        [
            badge_x - ring_radius,
            badge_y - ring_radius,
            badge_x + ring_radius,
            badge_y + ring_radius,
        ],
        fill=(255, 255, 255, 255),
    )
    draw.ellipse(
        [
            badge_x - badge_radius,
            badge_y - badge_radius,
            badge_x + badge_radius,
            badge_y + badge_radius,
        ],
        fill=AMBER,
    )
    dot_radius = int(0.020 * size)
    dot_y = badge_y - int(0.060 * size)
    draw.ellipse(
        [
            badge_x - dot_radius,
            dot_y - dot_radius,
            badge_x + dot_radius,
            dot_y + dot_radius,
        ],
        fill=INK,
    )
    stem_width = int(0.036 * size)
    stem_top = badge_y - int(0.018 * size)
    stem_bottom = badge_y + int(0.078 * size)
    draw.rounded_rectangle(
        [
            badge_x - stem_width // 2,
            stem_top,
            badge_x + stem_width // 2,
            stem_bottom,
        ],
        radius=stem_width // 2,
        fill=INK,
    )

    return background.resize((FINAL_SIZE, FINAL_SIZE), Image.Resampling.LANCZOS)


def write_icns(image: Image.Image, path: Path) -> None:
    """Write an ICNS container with standard PNG-based chunk types."""
    chunks = []
    for size, chunk_type in (
        (16, b"icp4"),
        (32, b"icp5"),
        (64, b"icp6"),
        (128, b"ic07"),
        (256, b"ic08"),
        (512, b"ic09"),
        (1024, b"ic10"),
    ):
        buffer = io.BytesIO()
        image.resize((size, size), Image.Resampling.LANCZOS).save(
            buffer, format="PNG"
        )
        payload = buffer.getvalue()
        chunks.append(chunk_type + struct.pack(">I", len(payload) + 8) + payload)

    body = b"".join(chunks)
    path.write_bytes(b"icns" + struct.pack(">I", len(body) + 8) + body)


def main() -> None:
    """Generate every icon artifact."""
    ASSETS.mkdir(exist_ok=True)
    PACKAGE.mkdir(parents=True, exist_ok=True)
    PACKAGING_ICON.parent.mkdir(parents=True, exist_ok=True)

    icon = draw_icon()
    icon.save(ASSETS / "icon.png", optimize=True)
    icon.save(
        ASSETS / "icon.ico",
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    write_icns(icon, ASSETS / "icon.icns")
    small = icon.resize((PACKAGE_SIZE, PACKAGE_SIZE), Image.Resampling.LANCZOS)
    small.save(PACKAGE / "icon.png", optimize=True)
    small.save(PACKAGING_ICON, optimize=True)
    about = icon.resize((ABOUT_SIZE, ABOUT_SIZE), Image.Resampling.LANCZOS)
    about.save(PACKAGE / "icon-about.png", optimize=True)

    print(f"Wrote {ASSETS / 'icon.png'}")
    print(f"Wrote {ASSETS / 'icon.ico'}")
    print(f"Wrote {ASSETS / 'icon.icns'}")
    print(f"Wrote {PACKAGE / 'icon.png'}")
    print(f"Wrote {PACKAGE / 'icon-about.png'}")
    print(f"Wrote {PACKAGING_ICON}")


if __name__ == "__main__":
    main()
