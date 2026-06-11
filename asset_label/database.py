import os
import sqlite3
import json
from datetime import datetime
from typing import List, Dict, Optional, Any


DB_FILENAME = "asset_labels.db"


def get_db_path() -> str:
    base_dir = os.getcwd()
    return os.path.join(base_dir, DB_FILENAME)


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    conn = get_connection()
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS assets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                asset_no TEXT UNIQUE NOT NULL,
                name TEXT,
                category TEXT,
                location TEXT,
                owner TEXT,
                description TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS print_batches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                batch_no TEXT UNIQUE NOT NULL,
                label_size TEXT NOT NULL,
                barcode_type TEXT NOT NULL,
                total_count INTEGER NOT NULL,
                printed_count INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'pending',
                remark TEXT,
                created_at TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS print_batch_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                batch_id INTEGER NOT NULL,
                asset_id INTEGER NOT NULL,
                asset_no TEXT NOT NULL,
                reprint INTEGER NOT NULL DEFAULT 0,
                printed_at TEXT,
                FOREIGN KEY (batch_id) REFERENCES print_batches(id) ON DELETE CASCADE,
                FOREIGN KEY (asset_id) REFERENCES assets(id) ON DELETE CASCADE
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_assets_category ON assets(category)
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_assets_asset_no ON assets(asset_no)
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_batch_items_batch ON print_batch_items(batch_id)
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_batch_items_asset ON print_batch_items(asset_no)
        """)
        conn.commit()
    finally:
        conn.close()


def insert_assets(assets: List[Dict[str, Any]]) -> Dict[str, Any]:
    conn = get_connection()
    now = datetime.now().isoformat()
    inserted = []
    skipped = []
    errors = []
    try:
        for asset in assets:
            asset_no = (asset.get("asset_no") or "").strip()
            if not asset_no:
                errors.append({"row": asset.get("_row"), "error": "资产编号为空"})
                continue
            existing = conn.execute(
                "SELECT id FROM assets WHERE asset_no = ?", (asset_no,)
            ).fetchone()
            if existing:
                skipped.append({"asset_no": asset_no, "reason": "编号已存在"})
                continue
            try:
                conn.execute(
                    """
                    INSERT INTO assets (asset_no, name, category, location, owner, description, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        asset_no,
                        (asset.get("name") or "").strip(),
                        (asset.get("category") or "").strip(),
                        (asset.get("location") or "").strip(),
                        (asset.get("owner") or "").strip(),
                        (asset.get("description") or "").strip(),
                        now,
                        now,
                    ),
                )
                inserted.append(asset_no)
            except Exception as e:
                errors.append({"asset_no": asset_no, "error": str(e)})
        conn.commit()
    finally:
        conn.close()
    return {
        "inserted": inserted,
        "skipped": skipped,
        "errors": errors,
        "inserted_count": len(inserted),
        "skipped_count": len(skipped),
        "error_count": len(errors),
    }


def get_assets(
    category: Optional[str] = None,
    asset_nos: Optional[List[str]] = None,
    keyword: Optional[str] = None,
) -> List[Dict[str, Any]]:
    conn = get_connection()
    try:
        sql = "SELECT * FROM assets WHERE 1=1"
        params: List[Any] = []
        if category:
            sql += " AND category = ?"
            params.append(category)
        if asset_nos:
            placeholders = ",".join(["?"] * len(asset_nos))
            sql += f" AND asset_no IN ({placeholders})"
            params.extend(asset_nos)
        if keyword:
            sql += " AND (asset_no LIKE ? OR name LIKE ? OR location LIKE ? OR owner LIKE ?)"
            like = f"%{keyword}%"
            params.extend([like, like, like, like])
        sql += " ORDER BY asset_no ASC"
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_asset_by_no(asset_no: str) -> Optional[Dict[str, Any]]:
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM assets WHERE asset_no = ?", (asset_no,)
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_all_categories() -> List[str]:
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT DISTINCT category FROM assets WHERE category IS NOT NULL AND category != '' ORDER BY category"
        ).fetchall()
        return [r["category"] for r in rows]
    finally:
        conn.close()


def create_print_batch(
    label_size: str,
    barcode_type: str,
    asset_ids: List[int],
    remark: Optional[str] = None,
) -> Dict[str, Any]:
    conn = get_connection()
    now = datetime.now().isoformat()
    batch_no = "B" + datetime.now().strftime("%Y%m%d%H%M%S")
    try:
        cur = conn.execute(
            """
            INSERT INTO print_batches (batch_no, label_size, barcode_type, total_count, status, remark, created_at)
            VALUES (?, ?, ?, ?, 'pending', ?, ?)
            """,
            (batch_no, label_size, barcode_type, len(asset_ids), remark, now),
        )
        batch_id = cur.lastrowid
        for aid in asset_ids:
            row = conn.execute(
                "SELECT asset_no FROM assets WHERE id = ?", (aid,)
            ).fetchone()
            if row:
                conn.execute(
                    """
                    INSERT INTO print_batch_items (batch_id, asset_id, asset_no, reprint)
                    VALUES (?, ?, ?, 0)
                    """,
                    (batch_id, aid, row["asset_no"]),
                )
        conn.commit()
        return {
            "batch_id": batch_id,
            "batch_no": batch_no,
            "total_count": len(asset_ids),
        }
    finally:
        conn.close()


def mark_batch_printed(batch_id: int, item_ids: Optional[List[int]] = None) -> None:
    conn = get_connection()
    now = datetime.now().isoformat()
    try:
        if item_ids:
            placeholders = ",".join(["?"] * len(item_ids))
            conn.execute(
                f"UPDATE print_batch_items SET printed_at = ? WHERE id IN ({placeholders})",
                [now] + item_ids,
            )
            row = conn.execute(
                "SELECT COUNT(*) as c FROM print_batch_items WHERE batch_id = ? AND printed_at IS NOT NULL",
                (batch_id,),
            ).fetchone()
            conn.execute(
                "UPDATE print_batches SET printed_count = ?, status = 'partial' WHERE id = ?",
                (row["c"], batch_id),
            )
        else:
            conn.execute(
                "UPDATE print_batch_items SET printed_at = ? WHERE batch_id = ?",
                (now, batch_id),
            )
            row = conn.execute(
                "SELECT COUNT(*) as c FROM print_batch_items WHERE batch_id = ?",
                (batch_id,),
            ).fetchone()
            conn.execute(
                "UPDATE print_batches SET printed_count = ?, status = 'printed' WHERE id = ?",
                (row["c"], batch_id),
            )
        conn.commit()
    finally:
        conn.close()


def get_batch(batch_id_or_no: Any) -> Optional[Dict[str, Any]]:
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM print_batches WHERE id = ? OR batch_no = ?",
            (batch_id_or_no, batch_id_or_no),
        ).fetchone()
        if not row:
            return None
        batch = dict(row)
        items = conn.execute(
            "SELECT * FROM print_batch_items WHERE batch_id = ? ORDER BY id",
            (batch["id"],),
        ).fetchall()
        batch["items"] = [dict(i) for i in items]
        return batch
    finally:
        conn.close()


def list_batches(limit: int = 50) -> List[Dict[str, Any]]:
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM print_batches ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def add_reprint_items(
    batch_id: int, asset_nos: List[str]
) -> List[Dict[str, Any]]:
    conn = get_connection()
    now = datetime.now().isoformat()
    added = []
    try:
        batch = conn.execute(
            "SELECT * FROM print_batches WHERE id = ?", (batch_id,)
        ).fetchone()
        if not batch:
            raise ValueError(f"批次不存在: {batch_id}")
        for an in asset_nos:
            asset = conn.execute(
                "SELECT * FROM assets WHERE asset_no = ?", (an,)
            ).fetchone()
            if not asset:
                continue
            max_reprint = conn.execute(
                "SELECT MAX(reprint) as m FROM print_batch_items WHERE batch_id = ? AND asset_no = ?",
                (batch_id, an),
            ).fetchone()
            next_reprint = (max_reprint["m"] or 0) + 1
            cur = conn.execute(
                """
                INSERT INTO print_batch_items (batch_id, asset_id, asset_no, reprint)
                VALUES (?, ?, ?, ?)
                """,
                (batch_id, asset["id"], an, next_reprint),
            )
            added.append(
                {
                    "id": cur.lastrowid,
                    "asset_no": an,
                    "name": asset["name"],
                    "reprint": next_reprint,
                }
            )
        if added:
            conn.execute(
                "UPDATE print_batches SET total_count = total_count + ? WHERE id = ?",
                (len(added), batch_id),
            )
        conn.commit()
    finally:
        conn.close()
    return added


def delete_all_data() -> None:
    conn = get_connection()
    try:
        conn.execute("DELETE FROM print_batch_items")
        conn.execute("DELETE FROM print_batches")
        conn.execute("DELETE FROM assets")
        conn.commit()
    finally:
        conn.close()
