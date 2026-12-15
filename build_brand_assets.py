from __future__ import annotations

import argparse
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter


def make_icon(size: int = 512) -> Image.Image:
    """Render a simple, high-contrast ABYSS A-mark that remains clear at 16px."""
    if size < 16 or size > 2048:
        raise ValueError("Icon size must be between 16 and 2048 pixels.")

    render_size = size * 2
    scale = render_size / 512.0

    def p(x: float, y: float) -> tuple[int, int]:
        return round(x * scale), round(y * scale)

    canvas = Image.new("RGBA", (render_size, render_size), (0, 0, 0, 0))

    circle_mask = Image.new("L", (render_size, render_size), 0)
    ImageDraw.Draw(circle_mask).ellipse(
        (p(28, 28), p(484, 484)), fill=255
    )

    gradient = Image.new("RGBA", (render_size, render_size), (0, 0, 0, 0))
    gradient_draw = ImageDraw.Draw(gradient)
    for y in range(render_size):
        t = y / max(render_size - 1, 1)
        glow = max(0.0, 1.0 - math.sqrt(((render_size * 0.34) / render_size) ** 2 + (t - 0.2) ** 2))
        gradient_draw.line(
            (0, y, render_size, y),
            fill=(
                round(3 + 8 * glow),
                round(17 + 30 * glow),
                round(34 + 48 * glow),
                255,
            ),
        )
    gradient.putalpha(circle_mask)
    canvas.alpha_composite(gradient)

    glow_layer = Image.new("RGBA", (render_size, render_size), (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow_layer)
    glow_draw.ellipse(
        (p(31, 31), p(481, 481)),
        outline=(40, 222, 242, 210),
        width=max(2, round(22 * scale)),
    )
    canvas.alpha_composite(
        glow_layer.filter(ImageFilter.GaussianBlur(max(2, round(14 * scale))))
    )

    draw = ImageDraw.Draw(canvas)
    draw.ellipse(
        (p(31, 31), p(481, 481)),
        outline=(55, 225, 245, 255),
        width=max(2, round(12 * scale)),
    )
    draw.ellipse(
        (p(52, 52), p(460, 460)),
        outline=(26, 106, 145, 255),
        width=max(1, round(4 * scale)),
    )

    # Large A-shaped mark with a dark outline and bright cyan face.
    a_points = [p(154, 365), p(256, 132), p(358, 365)]
    draw.line(a_points, fill=(1, 8, 20, 255),
              width=round(91 * scale), joint="curve")
    draw.line(a_points, fill=(22, 128, 193, 255),
              width=round(70 * scale), joint="curve")
    draw.line(a_points, fill=(92, 238, 250, 255),
              width=round(37 * scale), joint="curve")

    crossbar = [p(204, 290), p(256, 290), p(308, 290)]
    draw.line(crossbar, fill=(1, 8, 20, 255),
              width=round(60 * scale), joint="curve")
    draw.line(crossbar, fill=(83, 210, 241, 255),
              width=round(31 * scale), joint="curve")

    # Two small sonar lights add an underwater cue without cluttering the mark.
    draw.ellipse((p(350, 104), p(379, 133)), fill=(137, 251, 255, 255))
    draw.ellipse((p(388, 147), p(398, 157)), fill=(55, 225, 245, 255))

    return canvas.resize((size, size), Image.Resampling.LANCZOS)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate the ABYSS CLIENT Windows and runtime icons."
    )
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()

    output_dir = Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    icon = make_icon(512)
    png_path = output_dir / "abyss_runtime_icon.png"
    ico_path = output_dir / "abyss_icon.ico"
    icon.save(png_path, format="PNG", optimize=True)
    icon.save(
        ico_path,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48),
               (64, 64), (128, 128), (256, 256)],
    )

    with Image.open(png_path) as check_png:
        if check_png.mode != "RGBA" or check_png.size != (512, 512):
            raise RuntimeError("Runtime icon failed PNG/alpha verification.")
    with Image.open(ico_path) as check_ico:
        if check_ico.format != "ICO":
            raise RuntimeError("Windows icon is not a valid ICO.")
        if not {(16, 16), (32, 32), (48, 48), (256, 256)}.issubset(check_ico.ico.sizes()):
            raise RuntimeError("Windows ICO is missing required small and large sizes.")

    print(f"Generated runtime icon: {png_path}")
    print(f"Generated multi-size Windows EXE icon: {ico_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
