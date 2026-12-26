"""Synthetic tests for selective text removal, with no OCR model or display."""
import io
import unittest
from unittest.mock import patch

import fitz
from PIL import Image, ImageChops

from style_match import _all_text_selected, native_background, pdf_boxes


class NativeBackgroundTests(unittest.TestCase):
    def setUp(self):
        self.doc = self.enterContext(fitz.open())
        self.page = self.doc.new_page(width=320, height=240)
        self.page.draw_rect(self.page.rect, color=None, fill=(.12, .25, .34))
        self.page.draw_circle((260, 100), 45, color=(1, .5, .2), fill=(.9, .8, .6))
        img = io.BytesIO()
        Image.new("RGB", (8, 8), "lime").save(img, format="PNG")
        self.page.insert_image(fitz.Rect(190, 160, 230, 200), stream=img.getvalue())
        self.clean = self.render()
        for i in range(10):
            self.page.insert_text((12, 20 + 20 * i), f"Price {i}", fontsize=12, color=(1, 1, 1))
        self.boxes = pdf_boxes(self.page)

    def render(self):
        return self.page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False).samples

    def test_dense_page_preserves_vector_and_raster_artwork(self):
        before = self.render()
        self.assertTrue(_all_text_selected(self.page, self.boxes, 2))
        data = native_background(self.page, self.boxes)
        self.assertEqual(Image.open(io.BytesIO(data)).tobytes(), self.clean)
        with patch("style_match._all_text_selected", return_value=False):
            self.assertEqual(native_background(self.page, self.boxes), data)
        self.assertEqual(self.render(), before)

    def test_subset_leaves_unselected_line_intact(self):
        subset = self.boxes[:-1]
        self.assertFalse(_all_text_selected(self.page, subset, 2))
        data = native_background(self.page, subset)
        bg = Image.open(io.BytesIO(data))
        clean = Image.frombytes("RGB", bg.size, self.clean)
        changed = ImageChops.difference(bg, clean).getbbox()
        self.assertIsNotNone(changed)
        self.assertGreater(changed[1], 370)

    def test_unsupported_vertical_text_survives(self):
        self.page.insert_text((300, 215), "Side", rotate=90, fontsize=12, color=(1, 1, 1))
        self.assertFalse(_all_text_selected(self.page, self.boxes, 2))
        img = Image.open(io.BytesIO(native_background(self.page, self.boxes)))
        original = Image.frombytes("RGB", img.size, self.render())
        self.assertEqual(img.crop((540, 0, 640, 480)).tobytes(),
                         original.crop((540, 0, 640, 480)).tobytes())

    def test_existing_redaction_never_applied_to_original(self):
        self.page.add_redact_annot(fitz.Rect(180, 150, 240, 210))
        before = self.render()
        self.assertFalse(_all_text_selected(self.page, self.boxes, 2))
        bg = Image.open(io.BytesIO(native_background(self.page, self.boxes)))
        self.assertEqual(bg.getpixel((400, 360)), (0, 255, 0))
        self.assertEqual(self.render(), before)
