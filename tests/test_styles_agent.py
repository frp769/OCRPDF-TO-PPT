"""Exercise the GUI and the headless path with synthetic local data only."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import fitz
from PIL import Image, ImageDraw, ImageFont
from PySide6.QtCore import QMimeData, QUrl
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QApplication, QMessageBox
from pptx import Presentation

import agent
import main
from persistence import atomic_write_json, load_json_with_backup
from style_match import infer_raster_style, match_pdf_styles, pdf_boxes


class StyleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.pdf = self.root / "样本 01.pdf"
        self.dst = self.root / "输出 01.pptx"
        with fitz.open() as doc:
            page = doc.new_page(width=400, height=250)
            page.draw_rect(page.rect, color=None, fill=(0, 0, 1))
            page.insert_text((30, 64), "Hello", fontname="hebo", fontsize=18.5, color=(1, 1, 1))
            page.insert_text((30, 130), "World", fontname="tiit", fontsize=16, color=(1, 0, 0))
            page = doc.new_page(width=400, height=250)
            page.insert_text((24, 62), "中文", fontname="china-s", fontsize=22)
            doc.save(self.pdf)

    def window(self):
        with patch.object(main.PPTCloneApp, "load_settings", return_value={"ui_lang": "zh"}):
            w = main.PPTCloneApp()
        self.addCleanup(self.app.processEvents)
        self.addCleanup(w.close)
        self.dialog = self.enterContext(patch("main.QMessageBox"))
        w._import_pdf_paths([str(self.pdf)])
        return w

    def test_wide_pdf_uses_same_scale_in_editor_and_agent(self):
        path = self.root / "plan.pdf"
        with fitz.open() as pdf:
            page = pdf.new_page(width=12000, height=250)
            page.insert_text((11000, 100), "East", fontsize=48)
            pdf.save(path)
        w = self.window()
        self.assertEqual(w._import_pdf_paths([str(path)]), 1)
        w.btn_native.click()
        img = w.images[-1]
        with Image.open(img) as source, Image.open(w.inpaint_variants[img]) as clean:
            self.assertEqual(source.size, (8192, 171))
            self.assertEqual(clean.size, source.size)
            self.assertEqual(clean.convert("L").getextrema(), (255, 255))
        page = agent.convert(path, output=self.dst, include_text=True)["pages"][0]
        self.assertAlmostEqual(page["pdf_zoom"], 8192 / 12000)
        self.assertEqual(w.box_data[img][0]["rect"], page["items"][0]["rect"])
        shape = Presentation(self.dst).slides[0].shapes[1]
        self.assertAlmostEqual(shape.left / 9525, 11000 * 5000 / 12000, delta=1)
        self.assertAlmostEqual(shape.text_frame.paragraphs[0].font.size.pt, 15, delta=.02)

    def test_wide_strips_have_bounded_ocr_rasters_and_inverse_coordinates(self):
        from image_utils import ocr_image_size
        for w, h, size in [(800, 800, (1600, 1600)), (800, 1700, (800, 1700)),
                           (3200, 4000, (1920, 2400)), (1, 9000, (1, 2400)),
                           (100000, 1, (8192, 1)), (8192, 8, (8192, 8))]:
            self.assertEqual(ocr_image_size(w, h), size)
        path = str(self.root / "strip.png")
        Image.new("RGB", (4096, 32), "white").save(path)
        w = self.window()
        w.scale_images_to_1080p([path])
        with Image.open(w.scaled_images[path]) as scaled:
            self.assertEqual(scaled.size, (8192, 64))
        self.assertEqual(w._ocr_scales[path], (.5, .5))

    def test_failed_pdf_import_does_not_count_as_a_slide(self):
        w = self.window()
        with patch.object(fitz.Page, "get_pixmap", side_effect=ValueError("failed")):
            self.assertEqual(w._import_pdf_paths([str(self.pdf)]), 0)
        self.assertEqual(len(w.images), 2)
        self.assertEqual(self.dialog.warning.call_count, 2)

    def test_native_background_and_fractional_styles(self):
        original = self.pdf.read_bytes()
        report = agent.convert(self.pdf, output=self.dst, include_text=True)
        self.assertEqual(report["boxes"], 3)
        self.assertEqual(self.pdf.read_bytes(), original)
        slides = Presentation(self.dst).slides
        self.assertEqual(slides[1].shapes[1].text, "中文")
        page = slides[0]
        bg = Image.open(io.BytesIO(page.shapes[0].image.blob))
        self.assertEqual(bg.getcolors(), [(800 * 500, (0, 0, 255))])
        title = page.shapes[1].text_frame.paragraphs[0].font
        self.assertTrue(title.bold)
        self.assertEqual(title.name, "Arial")
        self.assertAlmostEqual(title.size.pt, 27.75)
        self.assertTrue(page.shapes[2].text_frame.paragraphs[0].font.italic)

    def test_agent_json_and_no_overwrite(self):
        def run(*args):
            r = subprocess.run([sys.executable, str(Path(agent.__file__)), str(self.pdf), *args],
                               capture_output=True, timeout=40)
            return r.returncode, json.loads(r.stdout)
        status, report = run()
        self.assertEqual(status, 0)
        self.assertNotIn("items", report["pages"][0])
        status, report = run("--text", "-o", str(self.dst))
        self.assertEqual(report["pages"][0]["items"][0]["text"], "Hello")
        original = self.dst.read_bytes()
        status, report = run("-o", str(self.dst))
        self.assertNotEqual(status, 0)
        self.assertFalse(report["ok"])
        self.assertEqual(self.dst.read_bytes(), original)
        self.assertFalse(run("--mode", "unknown")[1]["ok"])

    def test_ocr_mode_without_external_service(self):
        image = self.root / "photo.png"
        Image.new("RGB", (800, 800), "white").save(image)
        engine = Mock()
        engine.recognize.return_value = [{"text": "TEST", "rect": [40, 40, 100, 50]}]
        with patch.dict(sys.modules, {"ocr_engine": Mock(OCREngine=Mock(return_value=engine))}), \
                patch("requests.post", side_effect=AssertionError("network")):
            result = agent.convert(image, output=self.dst, include_text=True)
        self.assertEqual(result["pages"][0]["background"], "fill")
        self.assertEqual(result["pages"][0]["items"][0]["rect"], [20, 20, 50, 25])
        self.assertEqual(Presentation(self.dst).slides[0].shapes[-1].text, "TEST")

    def test_extract_skips_edits_and_supports_undo(self):
        w = self.window()
        first, second = w.images
        w.box_data[second] = [{"text": "keep", "rect": [10, 20, 160, 60]}]
        w.btn_native.click()
        self.assertEqual(w.box_data[second][0]["text"], "keep")
        self.assertIn(first, w.inpaint_variants)
        self.assertNotIn(second, w.inpaint_variants)
        w.undo()
        self.assertFalse(w.box_data[first])
        self.assertFalse(w.inpaint_variants)
        w.redo()
        self.assertTrue(w.inpaint_variants)
        self.dialog.warning.assert_not_called()

    def test_manual_zoom_survives_resize_and_tab_change(self):
        w = self.window()
        w.zoom_slider.setValue(130)
        w.tabs.setCurrentIndex(1)
        w.resize(1024, 700)
        w._fit_if_automatic()
        self.assertAlmostEqual(w.view.transform().m11(), 1.30)
        w.fit_view_to_window()
        self.assertTrue(w._auto_fit)

    def test_source_changes_do_not_replace_existing_pages(self):
        w = self.window()
        self.pdf.unlink()
        w.use_pdf_text()
        self.dialog.warning.assert_called_once()
        self.assertFalse(any(w.box_data.values()))
        self.assertFalse(w.inpaint_variants)

    def test_edit_and_brush_preserve_manual_color_and_size(self):
        w = self.window()
        w.use_pdf_text()
        first, second = sorted((i for i in w.scene.items() if isinstance(i, main.CanvasTextBox)),
                               key=lambda item: item.model_index)
        w.on_item_clicked(first)
        w.font_picker.setCurrentFont(QFont("Arial"))
        w.size_input.setValue(27.25)
        w.chk_italic.click()
        w.btn_align_right.click()
        with patch.object(main.QColorDialog, "getColor", return_value=QColor(22, 132, 181)):
            w.btn_text_color.click()
        w.activate_format_brush()
        w.on_item_clicked(second)
        w.switch_slide(1)
        w.switch_slide(0)
        self.assertTrue(w._export_ppt_to_path(str(self.dst)))
        for shape in list(Presentation(self.dst).slides[0].shapes)[1:]:
            font = shape.text_frame.paragraphs[0].font
            self.assertEqual(tuple(font.color.rgb), (22, 132, 181))
            self.assertTrue(font.italic)
            self.assertEqual(font.size.pt, 27.25)

    def test_delete_slide_undo_and_drop(self):
        w = self.window()
        self.dialog.Yes = QMessageBox.Yes
        self.dialog.question.return_value = QMessageBox.Yes
        path = Path(w.images[0])
        w.delete_slide()
        w.undo()
        self.assertTrue(path.is_file())
        self.assertEqual(len(w.images), 2)
        image = self.root / "拖入 图片.png"
        Image.new("RGB", (100, 150), "blue").save(image)
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(image))])
        event = Mock()
        event.mimeData.return_value = mime
        w.dropEvent(event)
        event.acceptProposedAction.assert_called_once()
        self.assertEqual(Path(w.images[-1]), image)

    def test_only_transfer_style_for_matching_position(self):
        with fitz.open(self.pdf) as doc:
            spans = pdf_boxes(doc[0])
        boxes = [{"text": "Hello", "rect": [500, 300, 100, 45]},
                 {"text": "Hello", "rect": spans[0]["rect"]},
                 {"text": "Hello", "rect": spans[0]["rect"], "text_color_manual": True}]
        match_pdf_styles(boxes, spans)
        self.assertNotIn("font_family", boxes[0])
        self.assertAlmostEqual(boxes[1]["font_size"], 27.75)
        self.assertNotIn("font_family", boxes[2])

    def test_pdf_text_opacity_survives_editing_and_export(self):
        path = self.root / "transparent.pdf"
        with fitz.open() as doc:
            page = doc.new_page(width=400, height=250)
            page.insert_text((30, 70), "Blue", fontsize=42, color=(0, 0, 1), fill_opacity=.4)
            page.insert_text((30, 155), "Other", fontsize=30)
            doc.save(path)
        w = self.window()
        w._import_pdf_paths([str(path)])
        w.btn_native.click()
        w.list_thumb.setCurrentRow(2)
        left, right = sorted((i for i in w.scene.items() if isinstance(i, main.CanvasTextBox)),
                             key=lambda i: i.model_index)
        w.on_item_clicked(left)
        self.assertEqual(left.txt.defaultTextColor().alpha(), 102)
        self.assertIn("40%", w.style_source.text())
        w.activate_format_brush()
        w.on_item_clicked(right)
        self.assertEqual(right.txt.defaultTextColor().alpha(), 102)
        with patch.object(main.QColorDialog, "getColor", return_value=QColor(50, 110, 0)):
            w.btn_text_color.click()
        self.assertEqual(right.txt.defaultTextColor().alpha(), 255)
        w.restore_type.click()
        self.assertEqual(right.txt.defaultTextColor().alpha(), 255)
        self.assertTrue(w._export_ppt_to_path(str(self.dst)))
        first, second = list(Presentation(self.dst).slides[2].shapes)[1:]
        self.assertEqual(first._element.xpath(".//a:srgbClr/a:alpha/@val"), ["40000"])
        self.assertFalse(second._element.xpath(".//a:srgbClr/a:alpha"))
        ocr = [{"rect": left.model["rect"], "text": "Blue"}]
        match_pdf_styles(ocr, [left.model])
        self.assertEqual(ocr[0]["text_alpha"], 102)

    def test_restore_style_keeps_text_and_is_undoable(self):
        w = self.window()
        w.btn_native.click()
        title = next(i for i in w.scene.items()
                     if isinstance(i, main.CanvasTextBox) and i.model_index == 0)
        w.on_item_clicked(title)
        self.assertFalse(w.restore_type.isEnabled())
        w.txt_edit.setPlainText("Revised")
        w.size_input.setValue(33.5)
        w.chk_bold.click()
        with patch.object(main.QColorDialog, "getColor", return_value=QColor(20, 60, 180)):
            w.btn_text_color.click()
        self.assertTrue(w.restore_type.isEnabled())
        w.restore_type.click()
        self.assertFalse(w.restore_type.isEnabled())
        self.assertTrue(w._export_ppt_to_path(str(self.dst)))
        shape = Presentation(self.dst).slides[0].shapes[1]
        self.assertEqual(shape.text, "Revised")
        font = shape.text_frame.paragraphs[0].font
        self.assertEqual((font.name, font.size.pt, font.bold), ("Arial", 27.75, True))
        self.assertEqual(tuple(font.color.rgb), (255, 255, 255))
        w.undo()
        box = w.box_data[w.images[0]][0]
        self.assertEqual((box["text"], box["text_color"], box["font_size"]),
                         ("Revised", [20, 60, 180], 33.5))

    def test_preview_centers_large_text_on_first_layout_and_rebuild(self):
        w = self.window()
        w.btn_native.click()
        box = w.box_data[w.images[0]][0]
        # A narrow box forces wrapping until the final NoWrap option is applied.
        rect = [60, 80, 210, 200]
        box.update(text="72%", font_size=111, rect=rect.copy())
        for preview in (False, True):
            with self.subTest(preview=preview):
                w.set_inpaint_preview(preview)
                item = next(i for i in w.scene.items()
                            if isinstance(i, main.CanvasTextBox) and i.model_index == 0)
                self.assertEqual(item.txt.toPlainText(), "72%")
                self.assertAlmostEqual(item.txt.sceneBoundingRect().center().y(), 180)
                self.assertEqual(item.txt.document().firstBlock().layout().lineCount(), 1)
                self.assertEqual(box["rect"], rect)

    def test_preview_preserves_explicit_lines_and_manual_top_alignment(self):
        w = self.window()
        for source in ("estimate", None):
            with self.subTest(source=source):
                model = dict(rect=[40, 60, 90, 260], text="上海 2026\nAnnual sales",
                             font_size=30, style_source=source)
                item = main.CanvasTextBox(model, "", 0, w)
                self.assertEqual(item.txt.document().blockCount(), 2)
                self.assertEqual(item.txt.document().lineCount(), 2)
                if source:
                    self.assertAlmostEqual(item.txt.sceneBoundingRect().center().y(), 190)
                else:
                    self.assertEqual(item.txt.y(), 0)

    def test_preview_status_and_selection_after_deletion(self):
        w = self.window()
        w.btn_native.click()
        self.assertIn("2 个文字框", w.export_status.text())
        first, second = sorted((i for i in w.scene.items() if isinstance(i, main.CanvasTextBox)),
                               key=lambda i: i.model_index)
        w.on_item_clicked(first)
        w.delete_box()
        w.on_item_clicked(second)
        w.set_inpaint_preview(False)
        self.assertEqual(w.selected_box.model["text"], "World")
        self.assertIn("1 个文字框", w.export_status.text())
        self.assertIn("预览 原图", w.export_status.text())
        self.assertIn("导出 去字底图", w.export_status.text())
        w.insert_text_box()
        self.assertFalse(w.restore_type.isEnabled())
        self.assertIn("2 个文字框", w.export_status.text())

    def test_settings_backup_and_manual_color(self):
        target = self.root / "prefs.json"
        atomic_write_json(target, {"ui_lang": "zh"})
        atomic_write_json(target, {"ui_lang": "en"})
        target.write_bytes(b"!")
        self.assertEqual(load_json_with_backup(target), ({"ui_lang": "zh"}, True))
        b = dict(text_color=[0, 0, 0], text_color_raw=[9, 15, 23], text_color_manual=True)
        main.normalize_box_text_color_fields(b)
        self.assertEqual(b["text_color"], [0, 0, 0])

    @unittest.skipUnless(os.name == "nt", "Requires Windows desktop fonts")
    def test_windows_raster_faces(self):
        import cv2
        import numpy as np
        samples = [("times.ttf", 42, "Annual sales", "Times New Roman"),
                   ("arialbd.ttf", 42, "Annual sales", "Arial"),
                   ("simsun.ttc", 40, "明天你好", "SimSun"),
                   ("arial.ttf", 32, "Sample 123", "Arial"),
                   ("msyh.ttc", 46, "彩色文字", "Microsoft YaHei"),
                   ("arial.ttf", 20, "Sales 2026", "Arial"),
                   ("msyh.ttc", 32, "中文标题", "Microsoft YaHei"),
                   ("msyh.ttc", 46, "上海  2026", "Microsoft YaHei")]
        for filename, size, text, family in samples:
            if not (Path(os.environ["WINDIR"]) / "Fonts" / filename).exists():
                continue
            with self.subTest(text=text, font=filename):
                fg, bg = ((255, 255, 255), "#142D50") if size == 20 else ((26, 76, 145), "white")
                img = Image.new("RGB", (500, 120), bg)
                draw = ImageDraw.Draw(img)
                font = ImageFont.truetype(filename, size)
                draw.text((30, 12), text, font=font, fill=fg)
                x, y, r, t = draw.textbbox((30, 12), text, font=font)
                rect = [x-3, y-3, r-x+6, t-y+6]
                bgr = cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)
                box = dict(text=" ".join(text.split()), rect=rect,
                           text_color=main.extract_text_color_from_region(bgr, rect))
                infer_raster_style(bgr, box)
                self.assertEqual(box["text_color"], list(fg))
                self.assertEqual(box["font_family"], family)
                self.assertAlmostEqual(box["font_size"], size * .75, delta=1.0)
