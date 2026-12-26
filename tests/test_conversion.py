"""Synthetic PDF → OCR → editable PPTX regression tests (no model download)."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import fitz
import numpy as np
from PIL import Image
from PySide6.QtWidgets import QApplication, QFileDialog
from pptx import Presentation
from pptx.enum.text import PP_ALIGN
from pptx.oxml.ns import qn

import main
from main import InpaintThread, PPTCloneApp
from ppt_export import PPTExporter


class ConversionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.output = self.root / "结果 01.pptx"
        self.window = PPTCloneApp()
        self.addCleanup(self.app.processEvents)
        self.addCleanup(self.window.close)
        self.dialogs = self.enterContext(patch("main.QMessageBox"))
        self.enterContext(patch.object(QFileDialog, "getSaveFileName", return_value=(str(self.output), "")))

    def add_image(self, size, boxes):
        path = str(self.root / f"图 {len(self.window.images)}.png")
        Image.new("RGB", size, "white").save(path)
        self.window._add_image_item(path)
        self.window.box_data[path] = boxes
        return path

    def test_pdf_roi_ocr_and_export_actions(self):
        source = self.root / "输入 01.pdf"
        with fitz.open() as doc:
            for width in (400, 500):
                doc.new_page(width=width, height=400).insert_text((60, 80), "OCR")
            doc.save(str(source))
        with patch.object(QFileDialog, "getOpenFileNames", return_value=([str(source)], "")):
            self.window.act_import_pdfs.trigger()
        first, second = self.window.images
        self.window.roi_by_image[first] = [100, 100, 300, 150]
        self.window.box_data[first] = [{"text": "keep", "rect": [0, 0, 80, 30]}]
        polygon = np.array([[40, 80], [200, 80], [200, 140], [40, 140]])
        self.window.ocr_engine = Mock()
        self.window.ocr_engine.recognize.side_effect = [
            [{"text": "选区", "rect": (40, 80, 160, 60), "bbox": polygon}],
            [{"text": "全页", "rect": (40, 80, 160, 60), "bbox": polygon}],
        ]
        self.window.act_ocr_all.trigger()
        self.assertTrue(self.window.ocr_thread.wait(10000))
        self.app.processEvents()
        self.window.act_export_ppt.trigger()
        self.dialogs.critical.assert_not_called()
        first_slide, second_slide = Presentation(str(self.output)).slides
        self.assertEqual([s.text for s in first_slide.shapes if s.has_text_frame], ["keep", "选区"])
        self.assertEqual(second_slide.shapes[-1].text, "全页")
        unit = PPTExporter.PIXELS_TO_EMU
        self.assertEqual(first_slide.shapes[-1].left, (100 + 120) * unit)  # centered
        for path, x, y in [(first, 120, 140), (second, 20, 40)]:
            box = self.window.box_data[path][-1]
            self.assertEqual(box["rect"], [x, y, 80, 30])
            mask = InpaintThread._create_mask((1000, 800), [box], 0)
            self.assertEqual(mask.getbbox(), (x, y, x + 81, y + 31))

    def test_roi_failure_does_not_replace_edits_outside_roi(self):
        boxes = [{"rect": [20, 20, 80, 30], "text": "keep"}]
        path = self.add_image((800, 1600), boxes)
        self.window.roi_by_image[path] = [300, 200, 120, 80]
        self.window.ocr_engine = Mock()
        self.window.ocr_engine.recognize.side_effect = [RuntimeError("crop failed"), []]
        self.window.act_ocr_all.trigger()
        self.assertTrue(self.window.ocr_thread.wait(10000))
        self.app.processEvents()
        self.assertEqual(self.window.box_data[path], boxes)
        self.window.ocr_engine.recognize.assert_called_once()
        self.dialogs.critical.assert_called_once()

    def test_scaled_results_decode_only_original_for_color(self):
        path = self.add_image((800, 800), [])
        self.window.scale_images_to_1080p()
        with patch("main._imread_any", wraps=main._imread_any) as read:
            self.window.on_ocr_result(path, [{"rect": [10, 10, 90, 60], "text": "A"}])
            read.assert_called_once_with(path)
            read.reset_mock()
            self.window.on_ocr_result(path, [])
            read.assert_not_called()

    def test_multiline_style_and_large_page_scale(self):
        box = {"text": "第一行\nSecond line", "rect": [300, 40, 600, 240],
               "font_family": "Microsoft YaHei", "font_size": 36, "bold": True,
               "align": "right", "text_color": [24, 56, 78]}
        self.add_image((6000, 600), [box])
        self.window.act_export_ppt.trigger()
        shape = Presentation(str(self.output)).slides[0].shapes[-1]
        self.assertEqual(shape.text, box["text"])
        self.assertEqual(shape.left, 250 * PPTExporter.PIXELS_TO_EMU)
        self.assertEqual(box["font_size"], 36)
        for p in shape.text_frame.paragraphs:
            self.assertEqual(p.font.size.pt, 30)
            self.assertTrue(p.font.bold)
            self.assertEqual(p.alignment, PP_ALIGN.RIGHT)
            self.assertEqual(tuple(p.font.color.rgb), (24, 56, 78))
            self.assertEqual(p.font.name, box["font_family"])
            self.assertEqual(p.font._element.find(qn("a:ea")).get("typeface"), box["font_family"])

    def test_missing_background_cannot_overwrite_previous_export(self):
        box = {"rect": [0, 0, 80, 30], "text": "keep"}
        self.add_image((640, 360), [box])
        missing = self.add_image((640, 360), [])
        Path(missing).unlink()
        self.output.write_bytes(b"previous")
        self.window.act_export_ppt.trigger()
        self.assertEqual(self.output.read_bytes(), b"previous")
        self.dialogs.information.assert_not_called()
        self.dialogs.critical.assert_called_once()

    def test_failed_save_preserves_destination_and_cleans_up(self):
        self.output.write_bytes(b"previous")
        exporter = PPTExporter()

        def fail(target):
            if hasattr(target, "write"):
                target.write(b"partial")
            else:
                Path(target).write_bytes(b"partial")
            raise OSError("disk full")

        with patch.object(exporter.prs, "save", side_effect=fail):
            self.assertFalse(exporter.save(str(self.output)))
        self.assertEqual(self.output.read_bytes(), b"previous")
        self.assertEqual(list(self.root.iterdir()), [self.output])

    def test_locked_destination_keeps_previous_file_and_reports_error(self):
        self.add_image((640, 360), [{"text": "A", "rect": [2, 2, 40, 20]}])
        self.output.write_bytes(b"previous")
        before = set(self.root.iterdir())
        with patch("ppt_export.os.replace", side_effect=PermissionError("locked")):
            self.window.act_export_ppt.trigger()
        self.assertEqual(self.output.read_bytes(), b"previous")
        self.assertEqual(set(self.root.iterdir()), before)
        self.dialogs.critical.assert_called_once()
        self.dialogs.information.assert_not_called()

    def test_preview_uses_clean_background_and_fits_auto_size_once(self):
        box = {"text": "Preview", "rect": [30, 30, 600, 240]}
        path = self.add_image((6000, 600), [box])
        clean = self.root / "clean.png"
        Image.new("RGB", (6000, 600), "blue").save(clean)
        self.window.inpaint_variants[path] = str(clean)
        with patch.object(self.window, "fit_font_size_pt_like_ppt", return_value=30) as fit, \
                patch.object(self.window, "_open_path_with_default_app", return_value=True) as open_app:
            self.window.act_preview_ppt.trigger()
        fit.assert_called_once_with("Preview", 500, 200)
        open_app.assert_called_once()
        slide = Presentation(open_app.call_args.args[0]).slides[0]
        self.assertEqual(slide.shapes[0].image.blob, clean.read_bytes())
        self.assertEqual(slide.shapes[1].text_frame.paragraphs[0].font.size.pt, 30)
        self.assertNotIn("font_size", box)

    def test_small_image_centered_without_stretching(self):
        self.add_image((80, 60), [{"text": "A", "rect": [2, 2, 40, 20]}])
        self.window.act_export_ppt.trigger()
        self.dialogs.critical.assert_not_called()
        slide = Presentation(str(self.output)).slides[0]
        unit = PPTExporter.PIXELS_TO_EMU
        self.assertEqual(slide.shapes[0].width, 80 * unit)
        self.assertEqual(slide.shapes[1].left, (8 + 2) * unit)
        self.assertEqual(slide.shapes[1].top, (18 + 2) * unit)


class RecognitionTests(unittest.TestCase):
    def test_filtered_paddle_polygons_and_legacy_fallbacks(self):
        # Use a fixture at the Paddle boundary without loading a model.
        with patch.dict(os.environ, {"PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK": "True"}):
            from ocr_engine import OCREngine

        first = [[1, 1], [21, 1], [21, 11], [1, 11]]
        second = [[51, 1], [71, 1], [71, 11], [51, 11]]
        engine = OCREngine.__new__(OCREngine)
        engine.ocr = Mock()
        engine.version = 3
        page = {"dt_polys": [first, second], "rec_polys": np.array([second]),
                "rec_texts": ["kept"], "rec_scores": [0.9]}
        engine.ocr.predict.return_value = [page]
        self.assertEqual(engine.recognize(__file__)[0]["rect"], (51, 1, 20, 10))
        del page["rec_polys"]
        page["dt_polys"] = [second]
        self.assertEqual(engine.recognize(__file__)[0]["rect"], (51, 1, 20, 10))
        engine.version = 2
        engine.ocr.ocr.return_value = [[[second, ("kept", 0.9)]]]
        self.assertEqual(engine.recognize(__file__)[0]["rect"], (51, 1, 20, 10))
