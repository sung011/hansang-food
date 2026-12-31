"""
식판 사진에 곡류, 국, 단백질, 채소, 수저 상자를 지정한 색으로 그린다.
"""

from __future__ import annotations

import importlib
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

constants = importlib.import_module("class.tray.constants")
# 한글 이름표에 쓰는 글꼴. 맥 시스템 글꼴 경로를 쓰지 않는다.
FONT_PATH = Path(__file__).resolve().parents[2] / "assets" / "fonts" / "NanumGothic-Regular.ttf"


def _font(size: int):
    """프로젝트 한글 글꼴을 연다. 열지 못하면 기본 글꼴을 쓴다."""
    try:
        return ImageFont.truetype(str(FONT_PATH), size)
    except Exception:
        return ImageFont.load_default()


def draw_boxes(image: Image.Image, rows: list, spoon_boxes: list) -> Image.Image:
    """음식 상자와 수저 상자를 그리고, 번호·묶음·이름 이름표를 붙인 사진을 돌려준다."""
    img = image.copy()
    draw = ImageDraw.Draw(img)
    font_size = max(16, img.size[0] // 50)
    font = _font(font_size)
    seen = {}
    for row in rows:
        x1, y1, x2, y2 = row["box"]
        group = row.get("group") or constants.food_group(row.get("food"))
        style = constants.style_for(row.get("food"), group)
        bg = constants.hex_rgb(style["bg"])
        fg = constants.hex_rgb(style["fg"])
        key = (x1 // 40, y1 // 40)
        stack = seen.get(key, 0)
        seen[key] = stack + 1
        draw.rectangle([x1, y1, x2, y2], outline=bg, width=4)
        text = constants.food_label(row)
        text_w = draw.textlength(text, font=font)
        # 이름표가 겹치면 아래로 조금씩 내려 그린다.
        top = max(0, y1 - font_size - 8) + stack * (font_size + 10)
        draw.rectangle([x1, top, x1 + text_w + 10, top + font_size + 8], fill=bg)
        draw.text((x1 + 5, top + 3), text, fill=fg, font=font)
    for xyxy, _score in spoon_boxes[:1]:
        style = constants.CLASS_STYLE["수저"]
        bg = constants.hex_rgb(style["bg"])
        fg = constants.hex_rgb(style["fg"])
        box = list(map(int, xyxy))
        draw.rectangle(box, outline=bg, width=4)
        text = constants.spoon_label()
        text_w = draw.textlength(text, font=font)
        top = max(0, box[1] - font_size - 8)
        draw.rectangle([box[0], top, box[0] + text_w + 10, top + font_size + 8], fill=bg)
        draw.text((box[0] + 5, top + 3), text, fill=fg, font=font)
    if not spoon_boxes:
        _draw_missing_spoon(draw, img, font_size)
    return img


def _draw_missing_spoon(draw: ImageDraw.ImageDraw, img: Image.Image, font_size: int) -> None:
    """숟가락이 없으면 사진 아래에 없다, 있어야 한다는 문장을 적는다."""
    style = constants.CLASS_STYLE["수저"]
    bg = constants.hex_rgb(style["bg"])
    fg = constants.hex_rgb(style["fg"])
    text = constants.spoon_missing_message()
    font = _font(font_size)
    max_width = max(40, img.size[0] - 24)
    while font_size > 12 and draw.textlength(text, font=font) > max_width:
        font_size -= 1
        font = _font(font_size)
    text_w = draw.textlength(text, font=font)
    pad_x = 8
    pad_y = 6
    box_w = min(img.size[0] - 8, int(text_w) + pad_x * 2)
    box_h = font_size + pad_y * 2
    left = 8
    top = max(0, img.size[1] - box_h - 8)
    draw.rectangle([left, top, left + box_w, top + box_h], fill=bg)
    draw.text((left + pad_x, top + pad_y - 1), text, fill=fg, font=font)
