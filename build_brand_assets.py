from __future__ import annotations

import argparse
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter


def _bezier(points: list[tuple[float, float]], steps: int = 42) -> list[tuple[int, int]]:
    result = []
    for index in range(steps + 1):
        t = index / steps
        u = 1.0 - t
        x = u**3 * points[0][0] + 3*u*u*t * points[1][0] + 3*u*t*t * points[2][0] + t**3 * points[3][0]
        y = u**3 * points[0][1] + 3*u*u*t * points[1][1] + 3*u*t*t * points[2][1] + t**3 * points[3][1]
        result.append((round(x), round(y)))
    return result


def make_icon(size: int = 512) -> Image.Image:
    """Transparent ABYSS shield with an A crest, glowing tide, and sonar core."""
    scale = size / 512.0

    def p(x, y):
        return (round(x * scale), round(y * scale))

    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    shield = [p(256, 14), p(438, 112), p(420, 356), p(256, 494), p(92, 356), p(74, 112)]

    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).polygon(shield, fill=255)
    gradient = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gradient_draw = ImageDraw.Draw(gradient)
    for y in range(size):
        t = y / max(size - 1, 1)
        gradient_draw.line(
            (0, y, size, y),
            fill=(round(5 + 4 * (1-t)), round(24 + 27 * (1-t)),
                  round(46 + 34 * (1-t)), 255),
        )
    canvas.alpha_composite(Image.composite(
        gradient, Image.new("RGBA", (size, size), (0, 0, 0, 0)), mask
    ))

    glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(glow).line(
        shield + [shield[0]], fill=(32, 221, 243, 190),
        width=max(3, round(19 * scale)), joint="curve",
    )
    canvas.alpha_composite(glow.filter(ImageFilter.GaussianBlur(max(2, round(12 * scale)))))

    draw = ImageDraw.Draw(canvas)
    draw.line(shield + [shield[0]], fill=(53, 225, 244, 255),
              width=max(2, round(8 * scale)), joint="curve")
    inner = [p(256, 45), p(406, 130), p(390, 342), p(256, 455), p(122, 342), p(106, 130)]
    draw.line(inner + [inner[0]], fill=(25, 112, 151, 255),
              width=max(2, round(4 * scale)), joint="curve")

    # A-shaped crest with a dark bevel, blue edge, and cyan face.
    a_points = [p(151, 390), p(256, 120), p(361, 390)]
    draw.line(a_points, fill=(2, 13, 28, 255), width=round(94 * scale), joint="curve")
    draw.line(a_points, fill=(25, 120, 195, 255), width=round(72 * scale), joint="curve")
    draw.line(a_points, fill=(61, 220, 243, 255), width=round(34 * scale), joint="curve")
    crossbar = [p(202, 305), p(256, 295), p(310, 305)]
    draw.line(crossbar, fill=(4, 29, 50, 255), width=round(58 * scale), joint="curve")
    draw.line(crossbar, fill=(72, 188, 235, 255), width=round(27 * scale), joint="curve")

    # Bioluminescent wave flowing across the base of the shield.
    wave = _bezier([p(112, 363), p(198, 293), p(309, 426), p(400, 352)])
    draw.line(wave, fill=(2, 22, 38, 255), width=round(63 * scale), joint="curve")
    wave_glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(wave_glow).line(
        wave, fill=(35, 214, 241, 190), width=round(30 * scale), joint="curve"
    )
    canvas.alpha_composite(wave_glow.filter(ImageFilter.GaussianBlur(max(2, round(8 * scale)))))
    ImageDraw.Draw(canvas).line(
        wave, fill=(75, 239, 249, 255), width=round(16 * scale), joint="curve"
    )

    # Sonar rings and a focal point.
    draw = ImageDraw.Draw(canvas)
    for radius, color, width in (
        (47, (40, 145, 211, 190), 5),
        (32, (46, 194, 229, 220), 4),
        (17, (78, 227, 243, 255), 4),
    ):
        x0, y0 = p(256-radius, 240-radius)
        x1, y1 = p(256+radius, 240+radius)
        draw.ellipse((x0, y0, x1, y1), outline=color, width=max(1, round(width * scale)))
    cx, cy = p(256, 240)
    radius = max(3, round(9 * scale))
    halo = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(halo).ellipse(
        (cx-radius*3, cy-radius*3, cx+radius*3, cy+radius*3),
        fill=(90, 245, 255, 90),
    )
    canvas.alpha_composite(halo.filter(ImageFilter.GaussianBlur(max(2, round(radius * 1.4)))))
    ImageDraw.Draw(canvas).ellipse(
        (cx-radius, cy-radius, cx+radius, cy+radius), fill=(185, 255, 255, 255)
    )
    return canvas


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate the ABYSS CLIENT Windows and runtime icons.")
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    output_dir = Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    icon = make_icon(512)
    png_path = output_dir / "abyss_runtime_icon.png"
    ico_path = output_dir / "abyss_icon.ico"
    icon.save(png_path, format="PNG", optimize=True)
    icon.save(ico_path, format="ICO", sizes=[
        (16, 16), (24, 24), (32, 32), (48, 48),
        (64, 64), (128, 128), (256, 256),
    ])

    with Image.open(png_path) as check_png:
        if check_png.mode != "RGBA" or check_png.size != (512, 512):
            raise RuntimeError("Runtime icon failed the PNG/alpha verification.")
    with Image.open(ico_path) as check_ico:
        if check_ico.format != "ICO":
            raise RuntimeError("Windows icon is not a valid ICO.")
    print(f"Generated transparent runtime icon: {png_path}")
    print(f"Generated multi-size Windows EXE icon: {ico_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
