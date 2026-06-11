import io
from typing import Optional, Tuple

from PIL import Image


def generate_qrcode(data: str, box_size: int = 6, border: int = 1) -> Image.Image:
    import qrcode
    from qrcode.constants import ERROR_CORRECT_M

    qr = qrcode.QRCode(
        version=None,
        error_correction=ERROR_CORRECT_M,
        box_size=box_size,
        border=border,
    )
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    if not isinstance(img, Image.Image):
        img = img.convert("RGB")
    return img


def generate_barcode(
    data: str,
    barcode_type: str = "code128",
    height: int = 60,
    dpi: int = 300,
) -> Image.Image:
    import barcode as pybarcode
    from barcode.writer import ImageWriter

    type_lower = barcode_type.lower()
    supported = {
        "code128": "code128",
        "code39": "code39",
        "ean13": "ean13",
        "ean8": "ean8",
        "upca": "upca",
        "ean": "ean13",
    }
    code_type = supported.get(type_lower, "code128")
    try:
        cls = pybarcode.get_barcode_class(code_type)
    except Exception:
        cls = pybarcode.get_barcode_class("code128")

    writer = ImageWriter()
    options = {
        "module_height": height,
        "quiet_zone": 2,
        "dpi": dpi,
        "write_text": True,
        "font_size": 8,
        "text_distance": 1.5,
    }
    rv = io.BytesIO()
    try:
        if code_type in ("ean13", "ean8", "upca"):
            digits_only = "".join(c for c in data if c.isdigit())
            if code_type == "ean13":
                digits_only = (digits_only[:12].ljust(12, "0"))
            elif code_type == "ean8":
                digits_only = (digits_only[:7].ljust(7, "0"))
            elif code_type == "upca":
                digits_only = (digits_only[:11].ljust(11, "0"))
            code = cls(digits_only, writer=writer)
        else:
            code = cls(data, writer=writer)
        code.write(rv, options=options)
    except Exception:
        cls = pybarcode.get_barcode_class("code128")
        code = cls(data, writer=writer)
        code.write(rv, options=options)

    rv.seek(0)
    img = Image.open(rv)
    img.load()
    return img


def generate_code_image(
    data: str,
    code_type: str = "qrcode",
    size: Optional[Tuple[int, int]] = None,
) -> Image.Image:
    ct = (code_type or "qrcode").lower()
    if ct == "qrcode":
        img = generate_qrcode(data)
    elif ct == "barcode" or ct.startswith("code") or ct in ("ean13", "ean8", "upca"):
        bar_type = "code128" if ct == "barcode" else ct
        img = generate_barcode(data, barcode_type=bar_type)
    else:
        img = generate_qrcode(data)

    if size is not None:
        w, h = size
        img_w, img_h = img.size
        ratio = min(w / img_w, h / img_h)
        new_w = max(1, int(img_w * ratio))
        new_h = max(1, int(img_h * ratio))
        if img.mode != "RGBA" and img.mode != "RGB":
            img = img.convert("RGB")
        resized = img.resize((new_w, new_h), Image.LANCZOS)
        canvas = Image.new("RGB", (w, h), "white")
        off_x = (w - new_w) // 2
        off_y = (h - new_h) // 2
        canvas.paste(resized, (off_x, off_y))
        return canvas
    if img.mode != "RGB":
        img = img.convert("RGB")
    return img
