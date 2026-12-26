"""Reconcile document orientation, opacity and slide identity at import time."""
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PIL import Image, ImageDraw
from pptx import Presentation
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

import agent
from image_utils import slide_rgb
import main


class ImageImportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.out = self.folder / "out.pptx"
        self.dialogs = self.enterContext(patch("main.QMessageBox"))
        with patch.object(main.PPTCloneApp, "load_settings", return_value={"ui_lang": "en"}):
            self.window = main.PPTCloneApp()
        self.addCleanup(self.app.processEvents)
        self.addCleanup(self.window.close)

    def agent_export(self, path, check):
        def recognize(name):
            with Image.open(name) as prepared:
                check(prepared)
            return []
        factory = Mock()
        factory.return_value.recognize.side_effect = recognize
        with patch.dict(sys.modules, {"ocr_engine": Mock(OCREngine=factory)}):
            agent.convert(path, output=self.out)
        factory.return_value.recognize.assert_called_once()
        return Presentation(self.out)

    def test_transparent_black_on_black_becomes_readable(self):
        path = self.folder / "透明.png"
        image = Image.new("RGBA", (800, 400), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        draw.text((20, 20), "OCR TEST", fill=(0, 0, 0, 255), font_size=48)
        draw.rectangle((30, 200, 100, 270), fill=(0, 0, 0, 128))
        image.save(path)
        original = path.read_bytes()
        w = self.window
        self.assertEqual(w._import_image_paths([str(path)]), 1)
        with Image.open(w.images[0]) as slide:
            self.assertEqual(slide.getpixel((0, 0)), (255, 255, 255))
            self.assertEqual(slide.getpixel((40, 240)), (127, 127, 127))
            self.assertEqual(slide.convert("L").getextrema(), (0, 255))
        deck = self.agent_export(path, lambda img: self.assertEqual(img.convert("L").getextrema(), (0, 255)))
        with Image.open(io.BytesIO(deck.slides[0].shapes[0].image.blob)) as background:
            self.assertEqual(background.getpixel((40, 240)), (127, 127, 127))
        self.assertEqual(path.read_bytes(), original)

    def test_palette_transparency(self):
        indexed = Image.new("P", (2, 1))
        indexed.putpalette([0, 0, 0, 5, 25, 140])
        indexed.info["transparency"] = 0
        indexed.putpixel((1, 0), 1)
        result = slide_rgb(indexed)
        self.assertEqual(result.getpixel((0, 0)), (255, 255, 255))
        self.assertEqual(result.getpixel((1, 0)), (5, 25, 140))

    def test_oriented_photo_matches_ocr_and_both_exports(self):
        path = self.folder / "camera.jpg"
        photo = Image.new("RGB", (400, 200), "white")
        ImageDraw.Draw(photo).rectangle((0, 0, 100, 70), fill="black")
        metadata = Image.Exif()
        metadata[274] = 6
        photo.save(path, exif=metadata)
        original = path.read_bytes()
        w = self.window
        w._import_image_paths([str(path)])
        self.assertTrue(w._export_ppt_to_path(str(self.out)))
        gui = Presentation(self.out)
        cli = self.agent_export(path, lambda img: self.assertEqual(img.size, (800, 1600)))
        for deck in (gui, cli):
            self.assertEqual((deck.slide_width, deck.slide_height), (200 * 9525, 400 * 9525))
            with Image.open(io.BytesIO(deck.slides[0].shapes[0].image.blob)) as bg:
                self.assertEqual(bg.size, (200, 400))
                self.assertLess(bg.getpixel((180, 20))[0], 10)
                self.assertNotIn(274, bg.getexif())
        self.assertEqual(path.read_bytes(), original)

    def test_webp_drops_as_exportable_png(self):
        path = self.folder / "图.webp"
        Image.new("RGB", (400, 300), "blue").save(path, lossless=True)
        w = self.window
        images, _, skipped = main.classify_import_paths([path])
        self.assertEqual(skipped, [])
        self.assertEqual(w._import_image_paths(images), 1)
        self.assertTrue(w._export_ppt_to_path(str(self.out)))
        self.assertEqual(Presentation(self.out).slides[0].shapes[0].image.ext, "png")

    def test_repeated_import_is_independent(self):
        path = self.folder / "again.png"
        Image.new("RGB", (400, 300), "blue").save(path)
        w = self.window
        w._import_image_paths([str(path)])
        w.insert_text_box()
        w._import_image_paths([str(path)])
        first, second = w.images
        self.assertEqual(first, str(path))
        self.assertNotEqual(first, second)
        self.assertEqual(w.box_data[second], [])
        self.assertEqual(len(w.box_data[first]), 1)

    def test_two_pastes_during_same_second_retain_both_slides(self):
        clipboard = Mock()
        clipboard.mimeData.return_value.hasUrls.return_value = False
        clipboard.mimeData.return_value.hasImage.return_value = True
        w = self.window
        with patch.object(QApplication, "clipboard", return_value=clipboard), patch("time.time", return_value=1234):
            for color in ("red", "blue"):
                image = QImage(400, 300, QImage.Format_RGB32)
                image.fill(QColor(color))
                clipboard.image.return_value = image
                w.paste_clipboard_image()
        first, second = w.images
        self.assertNotEqual(first, second)
        for path, color in zip(w.images, [(255, 0, 0), (0, 0, 255)]):
            with Image.open(path) as img:
                self.assertEqual(img.convert("RGB").getpixel((0, 0)), color)
