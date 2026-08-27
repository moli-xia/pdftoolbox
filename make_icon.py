# -*- coding: utf-8 -*-
"""生成 PDF 工具箱的应用图标（assets/icon.png 与 assets/icon.ico）。"""
from __future__ import annotations

import os
from typing import Iterable, Tuple

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "assets")
SCALE = 4
CANVAS = 256 * SCALE


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """优先使用 Windows 自带字体，字体不可用时退回 Pillow 默认字体。"""
    names = [
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
    ]
    for name in names:
        if os.path.exists(name):
            return ImageFont.truetype(name, size)
    return ImageFont.load_default()


def _pts(points: Iterable[Tuple[int, int]]) -> list[Tuple[int, int]]:
    return [(x * SCALE, y * SCALE) for x, y in points]


def _box(box: Tuple[int, int, int, int]) -> Tuple[int, int, int, int]:
    return tuple(value * SCALE for value in box)  # type: ignore[return-value]


def render(size: int = 256) -> Image.Image:
    """绘制高分辨率图稿，再缩小到目标尺寸以保持小图标边缘清晰。"""
    canvas = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))

    shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    shadow_draw = ImageDraw.Draw(shadow)
    shadow_draw.rounded_rectangle(_box((24, 28, 232, 242)), radius=52 * SCALE,
                                  fill=(2, 12, 28, 105))
    shadow = shadow.filter(ImageFilter.GaussianBlur(10 * SCALE))
    canvas.alpha_composite(shadow)

    draw = ImageDraw.Draw(canvas)
    # 深海蓝底色，边缘保留一圈亮色，适配浅色和深色桌面。
    draw.rounded_rectangle(_box((16, 12, 240, 236)), radius=50 * SCALE,
                           fill="#102b4a", outline="#1d4e78", width=2 * SCALE)
    draw.rounded_rectangle(_box((23, 19, 233, 229)), radius=44 * SCALE,
                           fill="#153b63")

    # 文件页阴影与主体。
    page_shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    page_shadow_draw = ImageDraw.Draw(page_shadow)
    page_shadow_draw.rounded_rectangle(_box((61, 39, 195, 220)), radius=12 * SCALE,
                                       fill=(0, 12, 28, 100))
    page_shadow = page_shadow.filter(ImageFilter.GaussianBlur(5 * SCALE))
    canvas.alpha_composite(page_shadow)

    page = [
        (58, 34), (139, 34), (198, 93), (198, 219),
        (58, 219),
    ]
    draw = ImageDraw.Draw(canvas)
    draw.polygon(_pts(page), fill="#f8fbff")
    draw.line(_pts([(58, 34), (139, 34), (198, 93)]), fill="#d8e7f5", width=2 * SCALE)
    draw.line(_pts([(139, 34), (139, 93), (198, 93)]), fill="#c4dcf1", width=2 * SCALE)
    draw.polygon(_pts([(139, 34), (198, 93), (139, 93)]), fill="#c9e6f4")

    # 代表 PDF 的珊瑚色横条与字标。
    draw.rounded_rectangle(_box((76, 74, 180, 91)), radius=7 * SCALE,
                           fill="#f16b5b")
    label_font = _font(49 * SCALE, bold=True)
    label = "PDF"
    bbox = draw.textbbox((0, 0), label, font=label_font)
    label_x = 128 * SCALE - (bbox[2] - bbox[0]) // 2
    draw.text((label_x, 102 * SCALE), label, font=label_font,
              fill="#153b63", stroke_width=1 * SCALE, stroke_fill="#153b63")

    # 页面的工具线条，表达“PDF 工具箱”而不是单纯阅读器。
    for y, width, color in (
        (170, 78, "#79c7d8"),
        (184, 58, "#9fb9d0"),
        (198, 88, "#9fb9d0"),
    ):
        draw.rounded_rectangle(_box((78, y, 78 + width, y + 5)), radius=2 * SCALE,
                               fill=color)

    # 右下角滑杆徽章，缩小后仍能作为标题栏识别点。
    draw.ellipse(_box((151, 164, 216, 229)), fill="#0b223d", outline="#f8fbff",
                 width=3 * SCALE)
    draw.ellipse(_box((157, 170, 210, 223)), fill="#0d9488")
    for y, knob_x in ((183, 174), (196, 193), (209, 181)):
        draw.line(_pts([(167, y), (201, y)]), fill="#f8fbff", width=3 * SCALE)
        draw.ellipse(_box((knob_x - 4, y - 4, knob_x + 4, y + 4)), fill="#f8fbff")

    resampling = getattr(Image, "Resampling", Image)
    icon = canvas.resize((size, size), resampling.LANCZOS)
    return icon


def main() -> None:
    os.makedirs(OUT, exist_ok=True)
    base = render(256)
    base.save(os.path.join(OUT, "icon.png"), format="PNG", optimize=True)
    base.save(
        os.path.join(OUT, "icon.ico"),
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64),
               (128, 128), (256, 256)],
    )
    print("icon written:", os.path.join(OUT, "icon.png"), os.path.join(OUT, "icon.ico"))


if __name__ == "__main__":
    main()
