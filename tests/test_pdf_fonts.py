"""Exercise PDF resource names without external fonts or installed Office."""
import io
import unittest
from unittest.mock import patch

import fitz
from pptx import Presentation

from ppt_export import PPTExporter
from style_match import _family, _resolve_family, native_background, pdf_boxes


class FontTests(unittest.TestCase):
    def test_long_subset_name_survives_pptx_serialization(self):
        for face, family in (("CourierNewPS-BoldItalicMT", "Courier New"),
                             ("MicrosoftJhengHei-Regular", "Microsoft JhengHei"),
                             ("NotoSansCJKsc-Regular", "Noto Sans CJK SC"),
                             ("SourceHanSansCN-Regular", "Source Han Sans CN"),
                             ("ArialNarrow-Bold", "Arial Narrow")):
            with self.subTest(face=face), fitz.open() as doc:
                page = doc.new_page(width=340, height=150)
                xref = page.insert_font(fontname="helv")
                page.insert_text((30, 50), "Example", fontname="helv", fontsize=22)
                # Synthetic font resource names only, no embedded font files.
                doc.xref_set_key(xref, "BaseFont", "/ABCDEF+" + face)
                page = doc.reload_page(page)
                boxes = pdf_boxes(page)
                self.assertEqual(boxes[0]["font_family"], family)
                output = io.BytesIO()
                deck = PPTExporter()
                deck.add_image_with_text_boxes(io.BytesIO(native_background(page, boxes)), boxes)
                self.assertTrue(deck.save(output))
                shape = Presentation(output).slides[0].shapes[1]
                self.assertEqual(shape.text_frame.paragraphs[0].font.name, family)
                self.assertEqual(shape._element.xpath(".//a:ea/@typeface"), [family])

    def test_ambiguous_names_are_not_guessed(self):
        truncated = "ExampleFontWithLongNames"
        other = {truncated + "-One", truncated + "-Two"}
        self.assertEqual(_resolve_family(truncated, other), truncated)
        self.assertEqual(_resolve_family(truncated, other | {truncated}), truncated)
        self.assertEqual(_resolve_family(truncated, set()), truncated)
        self.assertEqual(_resolve_family("CourierNewPS-BoldItalicM", {"CourierNewPS-BoldItalicMT"}),
                         "Courier New")
        self.assertEqual(_family("ABCDEF+Calibri-LightItalic"), "Calibri Light")
        self.assertEqual(_family("ABCDEF+MicrosoftYaHeiUI-Bold"), "Microsoft YaHei UI")

    def test_short_names_skip_resource_lookup(self):
        with fitz.open() as doc:
            page = doc.new_page()
            for i in range(10):
                page.insert_text((40, 40 + i * 25), "Short", fontname="hebo")
            with patch.object(fitz.Page, "get_fonts", side_effect=AssertionError("extra lookup")):
                boxes = pdf_boxes(page)
            self.assertEqual(len(boxes), 10)
            self.assertTrue(all(b["font_family"] == "Arial" and b["bold"] for b in boxes))
