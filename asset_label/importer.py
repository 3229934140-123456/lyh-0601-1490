import csv
import os
import re
from typing import List, Dict, Any, Optional, Tuple

from . import database as db


DEFAULT_COLUMN_MAP = {
    "asset_no": ["资产编号", "资产编码", "编号", "asset_no", "assetno", "code", "no"],
    "name": ["资产名称", "名称", "name", "asset_name"],
    "category": ["类别", "资产类别", "分类", "category", "type"],
    "location": ["存放位置", "位置", "地点", "location", "place"],
    "owner": ["责任人", "保管人", "使用人", "负责人", "owner", "manager", "user"],
    "description": ["备注", "说明", "描述", "description", "remark", "note"],
}


def _match_column(headers: List[str], candidates: List[str]) -> Optional[str]:
    header_lower = {h.strip().lower(): h for h in headers if h}
    for c in candidates:
        cl = c.lower()
        if cl in header_lower:
            return header_lower[cl]
        for h in headers:
            if h and cl in h.lower():
                return h
    return None


def build_column_map(headers: List[str]) -> Dict[str, str]:
    col_map = {}
    for field, candidates in DEFAULT_COLUMN_MAP.items():
        matched = _match_column(headers, candidates)
        if matched:
            col_map[field] = matched
    return col_map


def _format_next_no(pattern: str, next_num: int) -> str:
    m = re.search(r"(\d+)$", pattern)
    if m:
        prefix = pattern[: m.start(1)]
        digits = len(m.group(1))
        return f"{prefix}{next_num:0{digits}d}"
    return f"{pattern}{next_num}"


def _parse_no_pattern(asset_no: str) -> Optional[Tuple[str, int]]:
    m = re.search(r"(\d+)$", asset_no)
    if m:
        prefix = asset_no[: m.start(1)]
        num = int(m.group(1))
        return prefix, num
    return None


def generate_continuous_nos(
    assets: List[Dict[str, Any]],
    auto_generate: bool = False,
    prefix: str = "AST-",
    start: int = 1,
    digits: int = 6,
) -> List[Dict[str, Any]]:
    existing_nos = set()
    pattern_ref = None
    for a in assets:
        no = (a.get("asset_no") or "").strip()
        if no:
            existing_nos.add(no)
            if pattern_ref is None:
                parsed = _parse_no_pattern(no)
                if parsed:
                    pattern_ref = parsed

    next_num = start
    if pattern_ref:
        base_prefix, base_num = pattern_ref
        next_num = base_num + 1

    current_num = next_num
    for a in assets:
        no = (a.get("asset_no") or "").strip()
        if no:
            continue
        if not auto_generate:
            continue
        while True:
            if pattern_ref:
                candidate = _format_next_no(f"{pattern_ref[0]}{pattern_ref[1]:06d}", current_num)
                prefix_part = pattern_ref[0]
                m = re.search(r"(\d+)$", candidate)
                if m:
                    prefix_part = candidate[: m.start(1)]
                    digits_count = len(m.group(1))
                    candidate = f"{prefix_part}{current_num:0{digits_count}d}"
            else:
                candidate = f"{prefix}{current_num:0{digits}d}"
            if candidate not in existing_nos:
                a["asset_no"] = candidate
                existing_nos.add(candidate)
                current_num += 1
                break
            current_num += 1
    return assets


def read_csv(file_path: str, encoding: str = "utf-8-sig") -> List[Dict[str, Any]]:
    assets = []
    with open(file_path, "r", encoding=encoding, newline="") as f:
        reader = csv.DictReader(f)
        headers = reader.fieldnames or []
        col_map = build_column_map(headers)
        for idx, row in enumerate(reader, start=2):
            asset = {"_row": idx, "_source": os.path.basename(file_path)}
            for field, col in col_map.items():
                asset[field] = row.get(col, "")
            assets.append(asset)
    return assets


def read_excel(file_path: str) -> List[Dict[str, Any]]:
    from openpyxl import load_workbook

    wb = load_workbook(file_path, read_only=True, data_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return []

    headers = [str(h) if h is not None else "" for h in rows[0]]
    col_map = build_column_map(headers)
    header_idx = {h: i for i, h in enumerate(headers)}

    assets = []
    for idx, row in enumerate(rows[1:], start=2):
        if row is None or all(v is None or str(v).strip() == "" for v in row):
            continue
        asset = {"_row": idx, "_source": os.path.basename(file_path)}
        for field, col_name in col_map.items():
            if col_name in header_idx:
                val = row[header_idx[col_name]]
                asset[field] = str(val) if val is not None else ""
        assets.append(asset)
    wb.close()
    return assets


def import_file(
    file_path: str,
    auto_generate_nos: bool = False,
    prefix: str = "AST-",
    start: int = 1,
    digits: int = 6,
) -> Dict[str, Any]:
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"文件不存在: {file_path}")

    ext = os.path.splitext(file_path)[1].lower()
    if ext in (".csv",):
        raw_assets = read_csv(file_path)
    elif ext in (".xlsx", ".xlsm"):
        raw_assets = read_excel(file_path)
    else:
        raise ValueError(f"不支持的文件格式: {ext}，仅支持 .csv / .xlsx / .xlsm")

    if auto_generate_nos:
        raw_assets = generate_continuous_nos(
            raw_assets,
            auto_generate=True,
            prefix=prefix,
            start=start,
            digits=digits,
        )

    result = db.insert_assets(raw_assets)
    result["total_read"] = len(raw_assets)
    return result


def detect_missing_fields(assets: List[Dict[str, Any]]) -> Dict[str, Any]:
    required = ["asset_no", "name", "category", "location", "owner"]
    missing = []
    field_missing_count = {f: 0 for f in required}

    for a in assets:
        miss_fields = []
        for f in required:
            val = (a.get(f) or "").strip()
            if not val:
                miss_fields.append(f)
                field_missing_count[f] += 1
        if miss_fields:
            missing.append(
                {
                    "asset_no": a.get("asset_no", "(空编号)"),
                    "name": a.get("name", ""),
                    "missing_fields": miss_fields,
                }
            )

    return {
        "total_count": len(assets),
        "complete_count": len(assets) - len(missing),
        "incomplete_count": len(missing),
        "field_missing_count": field_missing_count,
        "incomplete_items": missing,
    }
