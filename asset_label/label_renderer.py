import os
from typing import Dict, Any, List, Tuple, Optional

from PIL import Image, ImageDraw, ImageFont

from .barcode_generator import generate_code_image


MM_TO_PX = 300 / 25.4


LABEL_SIZES = {
    "small": {"name": "小标签 (40×30mm)", "width_mm": 40, "height_mm": 30},
    "medium": {"name": "中标签 (60×40mm)", "width_mm": 60, "height_mm": 40},
    "large": {"name": "大标签 (80×50mm)", "width_mm": 80, "height_mm": 50},
    "xlarge": {"name": "特大标签 (100×60mm)", "width_mm": 100, "height_mm": 60},
    "a7": {"name": "A7纸 (74×105mm)", "width_mm": 74, "height_mm": 105},
}


def mm_to_px(mm: float, dpi: int = 300) -> int:
    return int(mm * dpi / 25.4 + 0.5)


def get_label_size_px(size_key: str, dpi: int = 300) -> Tuple[int, int]:
    size = LABEL_SIZES.get(size_key, LABEL_SIZES["medium"])
    return mm_to_px(size["width_mm"], dpi), mm_to_px(size["height_mm"], dpi)


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = []
    if bold:
        candidates = [
            "C:/Windows/Fonts/msyhbd.ttc",
            "C:/Windows/Fonts/simhei.ttf",
            "/System/Library/Fonts/PingFang.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        ]
    else:
        candidates = [
            "C:/Windows/Fonts/msyh.ttc",
            "C:/Windows/Fonts/simsun.ttc",
            "/System/Library/Fonts/PingFang.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    try:
        return ImageFont.truetype("DejaVuSans.ttf", size=size)
    except Exception:
        return ImageFont.load_default()


def _truncate_text(
    text: str, font: ImageFont.ImageFont, max_width: int
) -> str:
    if not text:
        return ""
    try:
        bbox = font.getbbox(text)
        w = bbox[2] - bbox[0]
    except Exception:
        w = len(text) * (font.size if hasattr(font, "size") else 10)
    if w <= max_width:
        return text
    truncated = text
    while len(truncated) > 1:
        truncated = truncated[:-1]
        test = truncated + "…"
        try:
            bbox = font.getbbox(test)
            w = bbox[2] - bbox[0]
        except Exception:
            w = len(test) * (font.size if hasattr(font, "size") else 10)
        if w <= max_width:
            return test
    return truncated


def _render_text_area(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    width: int,
    lines: List[Dict[str, Any]],
) -> int:
    cur_y = y
    for line_cfg in lines:
        text = line_cfg.get("text", "") or ""
        font = line_cfg["font"]
        fill = line_cfg.get("fill", "black")
        try:
            bbox = font.getbbox(text)
            line_h = bbox[3] - bbox[1] + 4
        except Exception:
            line_h = (font.size if hasattr(font, "size") else 12) + 4
        max_w = line_cfg.get("max_width", width)
        text = _truncate_text(text, font, max_w)
        draw.text((x, cur_y), text, font=font, fill=fill)
        cur_y += line_h
    return cur_y


def render_label(
    asset: Dict[str, Any],
    size_key: str = "medium",
    barcode_type: str = "qrcode",
    reprint_count: int = 0,
    dpi: int = 300,
    show_logo: bool = True,
) -> Image.Image:
    size = LABEL_SIZES.get(size_key, LABEL_SIZES["medium"])
    w_px = mm_to_px(size["width_mm"], dpi)
    h_px = mm_to_px(size["height_mm"], dpi)
    img = Image.new("RGB", (w_px, h_px), "white")
    draw = ImageDraw.Draw(img)

    border_w = max(2, int(0.3 * MM_TO_PX * dpi / 300))
    draw.rectangle([0, 0, w_px - 1, h_px - 1], outline="black", width=border_w)

    pad = int(2 * MM_TO_PX * dpi / 300)

    size_w = size["width_mm"]
    if size_w <= 40:
        title_size = int(3.5 * MM_TO_PX * dpi / 300)
        label_size = int(2.2 * MM_TO_PX * dpi / 300)
        value_size = int(2.8 * MM_TO_PX * dpi / 300)
        code_w = int(18 * MM_TO_PX * dpi / 300)
        code_h = int(18 * MM_TO_PX * dpi / 300)
    elif size_w <= 60:
        title_size = int(4.5 * MM_TO_PX * dpi / 300)
        label_size = int(2.6 * MM_TO_PX * dpi / 300)
        value_size = int(3.2 * MM_TO_PX * dpi / 300)
        code_w = int(28 * MM_TO_PX * dpi / 300)
        code_h = int(26 * MM_TO_PX * dpi / 300)
    elif size_w <= 80:
        title_size = int(5.5 * MM_TO_PX * dpi / 300)
        label_size = int(3 * MM_TO_PX * dpi / 300)
        value_size = int(3.8 * MM_TO_PX * dpi / 300)
        code_w = int(38 * MM_TO_PX * dpi / 300)
        code_h = int(34 * MM_TO_PX * dpi / 300)
    else:
        title_size = int(6.5 * MM_TO_PX * dpi / 300)
        label_size = int(3.4 * MM_TO_PX * dpi / 300)
        value_size = int(4.2 * MM_TO_PX * dpi / 300)
        code_w = int(48 * MM_TO_PX * dpi / 300)
        code_h = int(42 * MM_TO_PX * dpi / 300)

    title_font = _load_font(title_size, bold=True)
    label_font = _load_font(label_size, bold=True)
    value_font = _load_font(value_size, bold=False)
    small_font = _load_font(int(label_size * 0.9), bold=False)

    header_y = pad
    asset_no = asset.get("asset_no", "")
    title_text = asset_no
    if reprint_count and reprint_count > 0:
        title_text = f"{asset_no} (补#{reprint_count})"
    draw.text((pad, header_y), title_text, font=title_font, fill="black")

    try:
        bbox = title_font.getbbox(title_text)
        title_h = bbox[3] - bbox[1]
    except Exception:
        title_h = title_size
    header_bottom = header_y + title_h + pad

    inner_x = pad
    inner_y = header_bottom
    inner_w = w_px - pad * 2
    inner_h = h_px - pad - inner_y

    code_x = w_px - pad - code_w
    code_y = inner_y
    code_data = asset_no
    code_img = generate_code_image(code_data, code_type=barcode_type, size=(code_w, code_h))
    img.paste(code_img, (code_x, code_y))

    text_x = inner_x
    text_y = inner_y
    text_w = code_x - text_x - pad

    info_lines = [
        {"key": "name", "label": "名称"},
        {"key": "category", "label": "类别"},
        {"key": "location", "label": "位置"},
        {"key": "owner", "label": "责任人"},
    ]

    cur_y = text_y
    for info in info_lines:
        val = (asset.get(info["key"]) or "").strip()
        if not val:
            continue
        try:
            lb_bbox = label_font.getbbox(info["label"] + "：")
            lb_w = lb_bbox[2] - lb_bbox[0]
            lb_bbox_h = lb_bbox[3] - lb_bbox[1]
        except Exception:
            lb_w = len(info["label"]) * label_size
            lb_bbox_h = label_size
        draw.text((text_x, cur_y), info["label"] + "：", font=label_font, fill="#333333")
        remaining = max(10, text_w - lb_w)
        val_text = _truncate_text(val, value_font, remaining)
        draw.text((text_x + lb_w, cur_y - 1), val_text, font=value_font, fill="black")
        cur_y += lb_bbox_h + 4

    desc = (asset.get("description") or "").strip()
    if desc:
        try:
            sm_h = (small_font.getbbox("A")[3] - small_font.getbbox("A")[1]) + 2
        except Exception:
            sm_h = label_size
        desc_text = _truncate_text(desc, small_font, text_w)
        draw.text((text_x, cur_y + 2), "备注：" + desc_text, font=small_font, fill="#555555")
        cur_y += sm_h

    return img


def render_labels_sheet(
    assets: List[Dict[str, Any]],
    size_key: str = "medium",
    barcode_type: str = "qrcode",
    paper_size: str = "a4",
    columns: int = 2,
    rows: int = 5,
    margin_mm: float = 8,
    gap_mm: float = 3,
    dpi: int = 300,
    reprint_counts: Optional[Dict[str, int]] = None,
) -> List[Image.Image]:
    reprint_counts = reprint_counts or {}
    label_w_mm = LABEL_SIZES[size_key]["width_mm"]
    label_h_mm = LABEL_SIZES[size_key]["height_mm"]

    if paper_size.lower() == "a4":
        pw_mm, ph_mm = 210, 297
    elif paper_size.lower() == "a5":
        pw_mm, ph_mm = 148, 210
    else:
        pw_mm, ph_mm = 210, 297

    margin_px = mm_to_px(margin_mm, dpi)
    gap_px = mm_to_px(gap_mm, dpi)
    label_w_px = mm_to_px(label_w_mm, dpi)
    label_h_px = mm_to_px(label_h_mm, dpi)

    pw_px = mm_to_px(pw_mm, dpi)
    ph_px = mm_to_px(ph_mm, dpi)

    sheets = []
    per_sheet = columns * rows
    total = len(assets)

    for sheet_idx in range((total + per_sheet - 1) // per_sheet):
        sheet = Image.new("RGB", (pw_px, ph_px), "white")
        start = sheet_idx * per_sheet
        end = min(start + per_sheet, total)
        for pos in range(start, end):
            offset = pos - start
            col = offset % columns
            row = offset // columns
            x = margin_px + col * (label_w_px + gap_px)
            y = margin_px + row * (label_h_px + gap_px)
            asset = assets[pos]
            an = asset.get("asset_no", "")
            rcount = reprint_counts.get(f"{pos}:{an}", 0)
            label_img = render_label(
                asset,
                size_key=size_key,
                barcode_type=barcode_type,
                reprint_count=rcount,
                dpi=dpi,
            )
            sheet.paste(label_img, (x, y))
        sheets.append(sheet)

    return sheets
