from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from src.evaluation.dataset_loader import DatasetLoadError, load_dataset


class DatasetLoaderTests(unittest.TestCase):
    def write_dataset(self, root: Path, rows, *, count=None, files=None):
        files = files or ["routing.json"]
        manifest = {
            "dataset_name": "test",
            "version": "1",
            "schema_version": "1",
            "created_at": "2024-01-01T00:00:00Z",
            "description": "test",
            "source_fingerprint": None,
            "case_files": files,
            "expected_case_count": len(rows) if count is None else count,
            "category_counts": {"routing": len(rows)},
        }
        (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        for name in files:
            if name != "../escape.json":
                (root / name).write_text(json.dumps(rows), encoding="utf-8")

    def row(self, case_id="c1", **overrides):
        row = {
            "case_id": case_id,
            "category": "routing",
            "question": "hello",
            "expected": {"expected_route": "general"},
        }
        row.update(overrides)
        return row

    def test_normal_load_and_disabled_case(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write_dataset(root, [self.row(enabled=False)])
            loaded = load_dataset(root)
            self.assertEqual(len(loaded.cases), 1)
            self.assertFalse(loaded.cases[0].enabled)

    def test_missing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write_dataset(root, [], files=["missing.json"])
            (root / "missing.json").unlink()
            with self.assertRaises(DatasetLoadError):
                load_dataset(root)

    def test_broken_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write_dataset(root, [])
            (root / "routing.json").write_text("{broken", encoding="utf-8")
            with self.assertRaises(DatasetLoadError):
                load_dataset(root)

    def test_manifest_count_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write_dataset(root, [self.row()], count=2)
            with self.assertRaises(DatasetLoadError):
                load_dataset(root)

    def test_duplicate_id_across_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write_dataset(root, [self.row()], count=2, files=["routing.json", "other.json"])
            with self.assertRaises(DatasetLoadError):
                load_dataset(root)

    def test_invalid_category(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write_dataset(root, [self.row(category="bad")])
            with self.assertRaises(DatasetLoadError):
                load_dataset(root)

    def test_case_file_cannot_escape_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write_dataset(root, [], files=["../escape.json"])
            with self.assertRaises(DatasetLoadError):
                load_dataset(root)


if __name__ == "__main__":
    unittest.main()
