import io
import os
from typing import List, Dict, Any, Optional, Tuple

from PIL import Image
from reportlab.lib.pagesizes import A4, A5
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdfcanvas
from reportlab.lib.utils import ImageReader

from . import database as db
from .label_renderer import (
    render_label,
    render_labels_sheet,
    LABEL_SIZES,
    mm_to_px,
)


PAPER_SIZES = {"a4": A4, "a5": A5}


def _default_layout(size_key: str, paper: str = "a4") -> Tuple[int, int, float, float]:
    size = LABEL_SIZES.get(size_key, LABEL_SIZES["medium"])
    lw = size["width_mm"]
    lh = size["height_mm"]
    pw, ph = (210, 297) if paper.lower() == "a4" else (148, 210)
    margin = 8
    gap = 3
    cols = max(1, int((pw - 2 * margin + gap) // (lw + gap)))
    rows = max(1, int((ph - 2 * margin + gap) // (lh + gap)))
    return cols, rows, margin, gap


def export_pdf(
    assets: List[Dict[str, Any]],
    output_path: str,
    size_key: str = "medium",
    barcode_type: str = "qrcode",
    paper_size: str = "a4",
    columns: Optional[int] = None,
    rows: Optional[int] = None,
    margin_mm: Optional[float] = None,
    gap_mm: Optional[float] = None,
    dpi: int = 300,
    reprint_counts: Optional[Dict[str, int]] = None,
) -> str:
    reprint_counts = reprint_counts or {}
    size = LABEL_SIZES.get(size_key, LABEL_SIZES["medium"])
    lw = size["width_mm"] * mm
    lh = size["height_mm"] * mm
    ps = PAPER_SIZES.get(paper_size.lower(), A4)

    d_cols, d_rows, d_margin, d_gap = _default_layout(size_key, paper_size)
    cols = columns if columns is not None else d_cols
    rs = rows if rows is not None else d_rows
    margin = (margin_mm if margin_mm is not None else d_margin) * mm
    gap = (gap_mm if gap_mm is not None else d_gap) * mm

    os.makedirs(os.path.dirname(os.path.abspath(output_path)) or ".", exist_ok=True)
    c = pdfcanvas.Canvas(output_path, pagesize=ps)
    pw, ph = ps

    per_page = cols * rs
    total = len(assets)
    for page_idx in range((total + per_page - 1) // per_page):
        start = page_idx * per_page
        end = min(start + per_page, total)
        for pos in range(start, end):
            offset = pos - start
            col = offset % cols
            row = offset // cols
            x = margin + col * (lw + gap)
            y = ph - margin - lh - row * (lh + gap)
            asset = assets[pos]
            an = asset.get("asset_no", "")
            rcount = reprint_counts.get(f"{pos}:{an}", 0)
            lbl_img = render_label(
                asset,
                size_key=size_key,
                barcode_type=barcode_type,
                reprint_count=rcount,
                dpi=dpi,
            )
            buf = io.BytesIO()
            lbl_img.save(buf, format="PNG", dpi=(dpi, dpi))
            buf.seek(0)
            c.drawImage(
                ImageReader(buf),
                x,
                y,
                width=lw,
                height=lh,
                mask="auto",
                preserveAspectRatio=True,
                anchor="c",
            )
        c.showPage()
    c.save()
    return output_path


def export_images(
    assets: List[Dict[str, Any]],
    output_dir: str,
    size_key: str = "medium",
    barcode_type: str = "qrcode",
    dpi: int = 300,
    prefix: str = "label_",
    reprint_counts: Optional[Dict[str, int]] = None,
) -> List[str]:
    reprint_counts = reprint_counts or {}
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    for idx, asset in enumerate(assets):
        an = asset.get("asset_no", "") or f"asset{idx+1}"
        safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in an)
        rcount = reprint_counts.get(f"{idx}:{an}", 0)
        fname = f"{prefix}{safe}"
        if rcount > 0:
            fname += f"_reprint{rcount}"
        fname += ".png"
        fpath = os.path.join(output_dir, fname)
        img = render_label(
            asset,
            size_key=size_key,
            barcode_type=barcode_type,
            reprint_count=rcount,
            dpi=dpi,
        )
        img.save(fpath, format="PNG", dpi=(dpi, dpi))
        paths.append(fpath)
    return paths


def export_sheet_images(
    assets: List[Dict[str, Any]],
    output_dir: str,
    size_key: str = "medium",
    barcode_type: str = "qrcode",
    paper_size: str = "a4",
    columns: Optional[int] = None,
    rows: Optional[int] = None,
    margin_mm: Optional[float] = None,
    gap_mm: Optional[float] = None,
    dpi: int = 300,
    prefix: str = "sheet_",
    reprint_counts: Optional[Dict[str, int]] = None,
) -> List[str]:
    reprint_counts = reprint_counts or {}
    os.makedirs(output_dir, exist_ok=True)
    d_cols, d_rows, d_margin, d_gap = _default_layout(size_key, paper_size)
    cols = columns if columns is not None else d_cols
    rs = rows if rows is not None else d_rows
    margin = margin_mm if margin_mm is not None else d_margin
    gap = gap_mm if gap_mm is not None else d_gap

    sheets = render_labels_sheet(
        assets,
        size_key=size_key,
        barcode_type=barcode_type,
        paper_size=paper_size,
        columns=cols,
        rows=rs,
        margin_mm=margin,
        gap_mm=gap,
        dpi=dpi,
        reprint_counts=reprint_counts,
    )
    paths = []
    for i, s in enumerate(sheets, start=1):
        fpath = os.path.join(output_dir, f"{prefix}{i:03d}.png")
        s.save(fpath, format="PNG", dpi=(dpi, dpi))
        paths.append(fpath)
    return paths


def print_labels(
    asset_ids: List[int],
    size_key: str = "medium",
    barcode_type: str = "qrcode",
    output_path: Optional[str] = None,
    remark: Optional[str] = None,
    format: str = "pdf",
) -> Dict[str, Any]:
    all_assets = db.get_assets()
    id_set = set(asset_ids)
    assets = [a for a in all_assets if a["id"] in id_set]
    id_order = {aid: idx for idx, aid in enumerate(asset_ids)}
    assets.sort(key=lambda a: id_order.get(a["id"], 0))

    if not assets:
        raise ValueError("没有找到可打印的资产记录")

    batch = db.create_print_batch(size_key, barcode_type, asset_ids, remark=remark)

    if output_path is None:
        ts = batch["batch_no"]
        output_path = os.path.join(os.getcwd(), "output", f"labels_{ts}.{format.lower()}")

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    fmt = format.lower()
    out_files: List[str] = []

    if fmt == "pdf":
        export_pdf(
            assets,
            output_path,
            size_key=size_key,
            barcode_type=barcode_type,
        )
        out_files.append(output_path)
    elif fmt in ("png", "image", "images"):
        out_dir = os.path.splitext(output_path)[0] + "_images"
        out_files = export_images(
            assets, out_dir, size_key=size_key, barcode_type=barcode_type
        )
    elif fmt == "sheet":
        out_dir = os.path.splitext(output_path)[0] + "_sheets"
        out_files = export_sheet_images(
            assets, out_dir, size_key=size_key, barcode_type=barcode_type
        )
    else:
        raise ValueError(f"不支持的输出格式: {format}")

    return {
        "batch": batch,
        "assets": assets,
        "output_files": out_files,
    }


def reprint_labels(
    batch_id_or_no: Any,
    asset_nos: Optional[List[str]] = None,
    all_items: bool = False,
    size_key: Optional[str] = None,
    barcode_type: Optional[str] = None,
    output_path: Optional[str] = None,
    format: str = "pdf",
) -> Dict[str, Any]:
    batch = db.get_batch(batch_id_or_no)
    if not batch:
        raise ValueError(f"批次不存在: {batch_id_or_no}")

    use_size = size_key or batch["label_size"]
    use_barcode = barcode_type or batch["barcode_type"]

    items = batch["items"]
    target_items = []
    if all_items:
        target_items = items
    elif asset_nos:
        nos_set = set(asset_nos)
        for it in items:
            if it["asset_no"] in nos_set:
                target_items.append(it)
    else:
        raise ValueError("请指定补打资产编号或使用 --all 补打整批")

    if not target_items:
        raise ValueError("没有匹配到需要补打的标签")

    added = db.add_reprint_items(batch["id"], [t["asset_no"] for t in target_items])
    asset_map = {a["asset_no"]: a for a in db.get_assets()}

    assets_out: List[Dict[str, Any]] = []
    reprint_counts: Dict[str, int] = {}
    for idx, (t, add) in enumerate(zip(target_items, added)):
        a = asset_map.get(t["asset_no"])
        if a:
            assets_out.append(a)
            reprint_counts[f"{idx}:{t['asset_no']}"] = add["reprint"]

    if output_path is None:
        ts = batch["batch_no"]
        rp_nos = "_".join(
            "".join(c if c.isalnum() else "_" for c in n) for n in [t["asset_no"] for t in target_items[:3]]
        )
        if len(target_items) > 3:
            rp_nos += f"_more{len(target_items)-3}"
        output_path = os.path.join(
            os.getcwd(), "output", f"reprint_{ts}_{rp_nos}.{format.lower()}"
        )

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    fmt = format.lower()
    out_files: List[str] = []

    if fmt == "pdf":
        export_pdf(
            assets_out,
            output_path,
            size_key=use_size,
            barcode_type=use_barcode,
            reprint_counts=reprint_counts,
        )
        out_files.append(output_path)
    elif fmt in ("png", "image", "images"):
        out_dir = os.path.splitext(output_path)[0] + "_images"
        out_files = export_images(
            assets_out,
            out_dir,
            size_key=use_size,
            barcode_type=use_barcode,
            reprint_counts=reprint_counts,
        )
    else:
        raise ValueError(f"不支持的输出格式: {format}")

    item_ids_mark = [a["id"] for a in added]
    db.mark_batch_printed(batch["id"], item_ids_mark)

    return {
        "batch": batch,
        "reprinted_items": added,
        "output_files": out_files,
    }
