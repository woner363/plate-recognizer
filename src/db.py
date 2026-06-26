"""车牌识别记录的持久化存储 (SQLite)。

表结构：
    plates(id, plate_no, confidence, captured_at, image_path, corrected, note)
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Iterable, Optional


SCHEMA = """
CREATE TABLE IF NOT EXISTS plates (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    plate_no     TEXT NOT NULL,
    confidence   REAL NOT NULL DEFAULT 0.0,
    captured_at  TEXT NOT NULL,
    image_path   TEXT,
    corrected    INTEGER NOT NULL DEFAULT 0,
    note         TEXT
);
CREATE INDEX IF NOT EXISTS idx_plates_time ON plates(captured_at);
"""


@dataclass(frozen=True)
class PlateRecord:
    """不可变车牌记录。字段更改返回新实例 (replace)。"""
    id: Optional[int]
    plate_no: str
    confidence: float
    captured_at: str
    image_path: Optional[str]
    corrected: bool
    note: Optional[str]

    def with_correction(self, new_plate: str, note: Optional[str] = None) -> "PlateRecord":
        return replace(self, plate_no=new_plate, corrected=True, note=note)


class PlateRepository:
    """车牌记录仓储 (Repository Pattern)。"""

    def __init__(self, db_path: str | Path) -> None:
        self._db_path = str(db_path)
        Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def add(self, plate_no: str, confidence: float, image_path: Optional[str]) -> PlateRecord:
        if not plate_no:
            raise ValueError("plate_no 不能为空")
        captured_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO plates(plate_no, confidence, captured_at, image_path) "
                "VALUES (?,?,?,?)",
                (plate_no, float(confidence), captured_at, image_path),
            )
            new_id = cur.lastrowid
        return PlateRecord(
            id=new_id, plate_no=plate_no, confidence=confidence,
            captured_at=captured_at, image_path=image_path,
            corrected=False, note=None,
        )

    def update_plate(self, record_id: int, new_plate: str, note: Optional[str]) -> None:
        if not new_plate:
            raise ValueError("修正后的车牌不能为空")
        with self._connect() as conn:
            conn.execute(
                "UPDATE plates SET plate_no=?, corrected=1, note=? WHERE id=?",
                (new_plate, note, record_id),
            )

    def delete(self, record_id: int) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM plates WHERE id=?", (record_id,))

    def list_all(self) -> list[PlateRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM plates ORDER BY captured_at DESC"
            ).fetchall()
        return [self._row_to_record(r) for r in rows]

    def export_csv(self, out_path: str | Path) -> int:
        import csv
        records = self.list_all()
        out = Path(out_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["ID", "车牌号", "置信度", "拍摄时间", "图片路径", "已修正", "备注"])
            for r in records:
                writer.writerow([
                    r.id, r.plate_no, f"{r.confidence:.2f}",
                    r.captured_at, r.image_path or "",
                    "是" if r.corrected else "否",
                    r.note or "",
                ])
        return len(records)

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> PlateRecord:
        return PlateRecord(
            id=row["id"],
            plate_no=row["plate_no"],
            confidence=row["confidence"],
            captured_at=row["captured_at"],
            image_path=row["image_path"],
            corrected=bool(row["corrected"]),
            note=row["note"],
        )
