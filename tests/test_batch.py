"""Agent batch jobs must be independent and retain the one-file interface."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import fitz
from PIL import Image
from pptx import Presentation

import agent


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.output = self.root / "导出 01"
        self.inputs = []
        for name in ("First", "Second"):
            path = self.root / (name + ".pdf")
            with fitz.open() as doc:
                doc.new_page(width=300, height=200).insert_text((20, 40), name)
                doc.save(path)
            self.inputs.append(path)

    def cli(self, *args):
        result = subprocess.run([sys.executable, agent.__file__, *map(str, args)],
                                capture_output=True, timeout=45)
        return result.returncode, json.loads(result.stdout)

    def test_batch_export_continues_after_bad_input_and_preserves_order(self):
        a, b = self.inputs
        bad = self.root / "坏文件.pdf"
        bad.write_bytes(b"not PDF")
        status, report = self.cli("--batch", a, bad, b, "--output-dir", self.output)
        self.assertEqual(status, 1)
        self.assertEqual(report["failed"], 1)
        self.assertEqual([r["ok"] for r in report["files"]], [True, False, True])
        self.assertIn("error", report["files"][1])
        self.assertEqual([r["input"] for r in report["files"]], [a.name, bad.name, b.name])
        for index in (0, 2):
            item = report["files"][index]
            self.assertNotIn("items", item["pages"][0])
            slide = Presentation(self.output / item["output"]).slides[0]
            self.assertEqual(slide.shapes[1].text, Path(item["input"]).stem)
        self.assertFalse((self.output / "坏文件.pptx").exists())

    def test_same_stem_rejected_before_writes_even_with_overwrite(self):
        status, report = self.cli("--batch", *self.inputs, "first.png",
                                  "--overwrite", "--output-dir", self.output)
        self.assertEqual(status, 1)
        self.assertIn("Duplicate", report["error"])
        self.assertFalse(self.output.exists())

    def test_existing_output_only_blocks_its_file(self):
        self.output.mkdir()
        existing = self.output / "First.pptx"
        existing.write_bytes(b"keep")
        status, report = self.cli("--batch", *self.inputs, "--output-dir", self.output)
        self.assertEqual((status, report["failed"]), (1, 1))
        self.assertEqual(existing.read_bytes(), b"keep")
        self.assertTrue((self.output / "Second.pptx").is_file())

    def test_single_and_batch_inspections(self):
        status, report = self.cli("--batch", *self.inputs, "--mode", "native", "--text")
        self.assertEqual(status, 0, report)
        self.assertEqual(report["failed"], 0)
        self.assertEqual([r["pages"][0]["items"][0]["text"] for r in report["files"]],
                         ["First", "Second"])
        self.assertFalse(list(self.root.glob("*.pptx")))
        status, single = self.cli(self.inputs[0])
        self.assertEqual(status, 0)
        self.assertEqual(set(single), {"ok", "boxes", "pages"})
        self.assertEqual(self.cli("--batch", *self.inputs, "-o", "out.pptx")[0], 1)
        self.assertEqual(self.cli(self.inputs[0], "--output-dir", self.output)[0], 1)

    def test_one_engine_for_multiple_images_no_cross_file_text(self):
        factory = Mock()
        factory.return_value.recognize.side_effect = [
            [dict(text="one", rect=[10, 10, 80, 40])],
            [dict(text="two", rect=[10, 10, 80, 40])],
        ]
        paths = [self.root / f"截图 {i}.png" for i in range(2)]
        for path in paths:
            Image.new("RGB", (320, 500), "white").save(path)
        stdout = io.StringIO()
        with patch.dict(sys.modules, {"ocr_engine": Mock(OCREngine=factory)}), \
                contextlib.redirect_stdout(stdout):
            code = agent.main(["--batch", str(paths[0]), str(self.inputs[0]), str(paths[1]), "--text"])
        report = json.loads(stdout.getvalue())
        self.assertEqual(code, 0, report)
        factory.assert_called_once_with(use_gpu=False)
        self.assertEqual([r["pages"][0]["items"][0]["text"] for r in report["files"]],
                         ["one", "First", "two"])
