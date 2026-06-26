"""单元测试：plate_validator + db (PlateRepository)。

运行： python -m unittest discover -s tests -v
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import plate_validator as pv
from src.db import PlateRepository


class TestPlateValidator(unittest.TestCase):
    def test_normalize_strips_punctuation_and_uppercases(self):
        self.assertEqual(pv.normalize(" 京 A·1 2-3 4 5 "), "京A12345")
        self.assertEqual(pv.normalize("yu a 12345"), "YUA12345")  # 仍归一化大小写

    def test_valid_normal_plates(self):
        for p in ["京A12345", "粤B88888", "沪AZ999A"]:
            self.assertTrue(pv.is_valid(p), f"应合法: {p}")

    def test_valid_new_energy_plates(self):
        for p in ["京AD12345", "粤AF12345"]:
            self.assertTrue(pv.is_valid(p), f"应合法: {p}")

    def test_invalid_plates(self):
        for p in ["", "A12345", "京a12345" if False else "京A1234", "京A123456789"]:
            self.assertFalse(pv.is_valid(p), f"应不合法: {p}")

    def test_describe_error_returns_none_for_valid(self):
        self.assertIsNone(pv.describe_error("京A12345"))

    def test_describe_error_reports_length(self):
        err = pv.describe_error("京A1234")
        self.assertIsNotNone(err)
        self.assertIn("位数", err)


class TestPlateRepository(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self._tmp.close()
        self.repo = PlateRepository(self._tmp.name)

    def tearDown(self):
        os.unlink(self._tmp.name)

    def test_add_and_list(self):
        rec = self.repo.add("京A12345", confidence=0.95, image_path="/tmp/x.jpg")
        self.assertIsNotNone(rec.id)
        self.assertEqual(rec.plate_no, "京A12345")
        self.assertFalse(rec.corrected)
        all_rows = self.repo.list_all()
        self.assertEqual(len(all_rows), 1)

    def test_immutability_with_correction(self):
        rec = self.repo.add("京A12345", 0.9, None)
        new_rec = rec.with_correction("京A12346", note="OCR错误")
        # 原对象不变
        self.assertEqual(rec.plate_no, "京A12345")
        self.assertFalse(rec.corrected)
        # 新对象有更新
        self.assertEqual(new_rec.plate_no, "京A12346")
        self.assertTrue(new_rec.corrected)

    def test_update_plate(self):
        rec = self.repo.add("京A12345", 0.9, None)
        self.repo.update_plate(rec.id, "京A99999", note="人工修正")
        rows = self.repo.list_all()
        self.assertEqual(rows[0].plate_no, "京A99999")
        self.assertTrue(rows[0].corrected)
        self.assertEqual(rows[0].note, "人工修正")

    def test_update_plate_rejects_empty(self):
        rec = self.repo.add("京A12345", 0.9, None)
        with self.assertRaises(ValueError):
            self.repo.update_plate(rec.id, "", note=None)

    def test_delete(self):
        rec = self.repo.add("京A12345", 0.9, None)
        self.repo.delete(rec.id)
        self.assertEqual(len(self.repo.list_all()), 0)

    def test_export_csv(self):
        self.repo.add("京A12345", 0.9, None)
        self.repo.add("粤B88888", 0.8, "/tmp/x.jpg")
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "out.csv"
            n = self.repo.export_csv(out)
            self.assertEqual(n, 2)
            content = out.read_text(encoding="utf-8-sig")
            self.assertIn("京A12345", content)
            self.assertIn("粤B88888", content)
            self.assertIn("车牌号", content)  # 表头中文


if __name__ == "__main__":
    unittest.main()
