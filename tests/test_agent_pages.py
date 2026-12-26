"""Offline tests for partial exports, mixed pages and concurrent writers."""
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


class PageTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.root / "page selection.pdf"
        self.output = self.root / "result.pptx"
        with fitz.open() as pdf, fitz.open() as raster:
            page = pdf.new_page(width=400.1, height=250.1)
            page.insert_text((25, 32), "Native", fontname="hebo", fontsize=18.5, color=(1, 0, 0))
            photo = raster.new_page(width=140, height=50)
            photo.insert_text((10, 36), "Photo", fontsize=28)
            page.insert_image(fitz.Rect(20, 80, 160, 130), stream=photo.get_pixmap().tobytes("png"))
            pdf.new_page(width=380, height=200)
            pdf.new_page(width=350, height=180).insert_text((25, 42), "End")
            pdf.new_page(width=900, height=650).insert_text((20, 32), "Excluded")
            pdf.save(self.source)

    def test_cli_selects_pages_before_sizing_and_skips_empty_page(self):
        run = subprocess.run([sys.executable, agent.__file__, str(self.source), "--pages", "2-3",
                              "--mode", "hybrid", "-o", str(self.output)], capture_output=True, timeout=40)
        report = json.loads(run.stdout)
        self.assertEqual(run.returncode, 0, report)
        self.assertEqual([(p["page"], p["method"]) for p in report["pages"]],
                         [(2, "blank"), (3, "native")])
        deck = Presentation(self.output)
        self.assertEqual(deck.slide_width, 760 * 9525)
        self.assertEqual(len(deck.slides), 2)
        self.assertEqual(len(deck.slides[0].shapes), 1)
        self.assertEqual(deck.slides[1].shapes[1].text, "End")
        with self.assertRaisesRegex(ValueError, "Page 2"):
            agent.convert(self.source, mode="native", pages="2")

    def test_rejects_bad_ranges_before_output(self):
        for selection in ("", "1,1", "0", "2-1", "1, 3, 2", "1-2,2-4", "1-999999999", "1,,3"):
            with self.subTest(selection=selection), self.assertRaises(ValueError):
                agent.convert(self.source, pages=selection, output=self.output)
        self.assertFalse(self.output.exists())

    def test_hybrid_preserves_native_styles_and_only_cleans_raster_text(self):
        original = self.source.read_bytes()
        auto = agent.convert(self.source, pages="1", output=self.output)
        self.assertEqual(auto["boxes"], 1)
        self.assertEqual(Presentation(self.output).slide_width, 801 * 9525)
        engine = Mock()

        def recognize(path):
            with Image.open(path) as image:
                # Coordinates below are fractions of the actual resized OCR input.
                w, h = image.size
                self.assertEqual(image.crop((0, 0, w, h // 4)).convert("L").getextrema(), (255, 255))
                self.assertLess(image.convert("L").getextrema()[0], 50)
                return [dict(text="Photo", rect=[int(x * w / 801) for x in (58, 180, 156, 62)])]

        engine.recognize.side_effect = recognize
        with patch.dict(sys.modules, {"ocr_engine": Mock(OCREngine=Mock(return_value=engine))}), \
                patch.object(agent, "_fill", wraps=agent._fill) as fill:
            result = agent.convert(self.source, mode="hybrid", pages="1,3-4",
                                   output=self.output, include_text=True)
            engine.recognize.assert_called_once()
            self.assertEqual([b["text"] for b in fill.call_args.args[1]], ["Photo"])
        first = result["pages"][0]
        self.assertEqual((first["method"], first["background"]), ("hybrid", "native+fill"))
        self.assertEqual([p["page"] for p in result["pages"]], [1, 3, 4])
        self.assertEqual(first["items"][0]["text_color"], [255, 0, 0])
        shapes = Presentation(self.output).slides[0].shapes
        self.assertEqual([s.text for s in list(shapes)[1:]], ["Native", "Photo"])
        font = shapes[1].text_frame.paragraphs[0].font
        self.assertEqual((font.name, font.size.pt, font.bold), ("Arial", 27.75, True))
        self.assertEqual(self.source.read_bytes(), original)

    def test_late_competing_file_is_not_overwritten(self):
        save = agent.PPTExporter.save

        def competing_write(exporter, path, **options):
            Path(path).write_bytes(b"another job")
            return save(exporter, path, **options)

        stdout = io.StringIO()
        with patch.object(agent.PPTExporter, "save", competing_write), \
                contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(io.StringIO()):
            status = agent.main([str(self.source), "--pages", "1", "-o", str(self.output)])
        self.assertEqual(status, 1)
        self.assertFalse(json.loads(stdout.getvalue())["ok"])
        self.assertEqual(self.output.read_bytes(), b"another job")
        self.assertEqual(list(self.root.glob("*.pptx")), [self.output])
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(agent.main([str(self.source), "--pages", "1", "-o", str(self.output),
                                         "--overwrite"]), 0)
        self.assertEqual(Presentation(self.output).slides[0].shapes[1].text, "Native")
