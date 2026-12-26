"""Create a synthetic PDF, export it through the CLI and verify the slide.
Run python -m tests.make_demo NEW_DIRECTORY [--editor] [--impress].
"""
import argparse
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from unittest.mock import patch

import fitz
from PIL import Image
from pptx import Presentation

import agent


def sample(doc):
    page = doc.new_page(width=800, height=450)

    def rgb(value):
        return tuple(x / 255 for x in bytes.fromhex(value))

    def rect(x, y, w, h, color):
        page.draw_rect((x, y, x + w, y + h), fill=rgb(color), color=None)

    def write(x, y, text, size, color, font="helv"):
        page.insert_text((x, y), text, fontname=font, fontsize=size, color=rgb(color))

    navy, mint, teal, muted = "132D3C", "ADF3CF", "087A69", "456173"
    rect(0, 0, 800, 450, "F7F9F6")
    rect(0, 0, 800, 120, navy)
    rect(40, 32, 16, 4, mint)
    write(66, 38, "FIELD NOTES    /    04", 12, mint, "hebo")
    write(40, 89, "More readers returned this spring", 38, "FFFFFF", "hebo")
    write(40, 175, "Repeat visits", 17, navy, "hebo")
    write(40, 258, "72%", 74, teal, "hebo")
    write(42, 296, "Up 18 percentage points", 17, navy)
    write(42, 320, "since January.", 17, navy)
    rect(319, 158, 1, 193, "D3DEDF")
    write(355, 175, "Monthly return rate", 17, navy, "hebo")
    for i, (month, value) in enumerate(zip(("Jan", "Feb", "Mar", "Apr"), (54, 60, 63, 72))):
        x = 360 + i * 106
        top = 325 - value * 1.6
        rect(x, top, 67, 325 - top, teal if i == 3 else "B8DFD3")
        write(x + 17, top + 24, f"{value}%", 14, "FFFFFF" if i == 3 else navy, "hebo")
        write(x + 20, 348, month, 14, muted)
    rect(40, 380, 720, 1, "D3DEDF")
    write(40, 415, "Library visits  /  Illustrative data", 14, muted, "tiit")
    write(668, 415, "JAN - APR", 13, teal, "cour")
    return page


def render(doc_path, png, scale=1.5):
    with fitz.open(doc_path) as doc:
        page = doc[0]
        page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False).save(png)
        return page.get_text("words")


def capture_editor(source, directory):
    if sys.platform != "win32":
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QFileDialog
    from PySide6.QtGui import QFontDatabase
    import main

    app = QApplication.instance() or QApplication([])
    families = QFontDatabase.families()
    if sys.platform == "win32" and "Arial" not in families:
        raise RuntimeError("No Arial available. Use the Windows Qt platform to capture real fonts.")
    language = "zh" if "Microsoft YaHei" in families else "en"
    print("Editor language:", language)
    with patch.object(main.PPTCloneApp, "load_settings", return_value={"ui_lang": language}), \
            patch.object(main.PPTCloneApp, "save_settings"), patch("main.QMessageBox") as dialogs, \
            patch.object(QFileDialog, "getOpenFileNames", return_value=([str(source)], "")):
        window = main.PPTCloneApp()
        try:
            window.show()
            app.processEvents()
            window.resize(1460, 880)
            app.processEvents()
            window.act_import_pdfs.trigger()
            app.processEvents()
            window.btn_native.click()
            window.fit_view_to_window()
            title = next(item for item in window.scene.items()
                         if isinstance(item, main.CanvasTextBox) and item.model["font_size"] == 111)
            window.on_item_clicked(title)
            app.processEvents()
            if not window.grab().save(str(directory / "editor.png")):
                raise RuntimeError("Unable to capture editor")
            dialogs.critical.assert_not_called()
            dialogs.warning.assert_not_called()
        finally:
            window.close()
            app.processEvents()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--editor", action="store_true", help="Capture the actual Qt window")
    parser.add_argument("--impress", action="store_true", help="Render with LibreOffice on PATH")
    args = parser.parse_args()
    directory = args.directory.resolve()
    directory.mkdir(parents=True, exist_ok=False)
    source, output = directory / "source.pdf", directory / "export.pptx"
    with fitz.open() as doc:
        sample(doc)
        doc.save(source)
    words = render(source, directory / "source.png")
    result = subprocess.run([sys.executable, agent.__file__, str(source), "--mode", "native",
                             "--text", "-o", str(output)], check=True, capture_output=True, timeout=60)
    report = json.loads(result.stdout)
    boxes = report["pages"][0]["items"]
    shapes = list(Presentation(output).slides[0].shapes)
    if len(boxes) != 17 or [x.text for x in shapes[1:]] != [b["text"] for b in boxes]:
        raise AssertionError("Unexpected text or number of editable shapes")
    for box, shape in zip(boxes, shapes[1:]):
        font = shape.text_frame.paragraphs[0].font
        if (font.name != box["font_family"] or abs(font.size.pt - box["font_size"]) > .011
                or list(font.color.rgb) != box["text_color"]):
            raise AssertionError(f"Style mismatch for {shape.text}")
    print(f"Verified {len(boxes)} editable shapes, fonts, sizes and RGB")
    with Image.open(io.BytesIO(shapes[0].image.blob)) as background:
        background.save(directory / "background.png")
    if args.editor:
        capture_editor(source, directory)
    if args.impress:
        executable = shutil.which("libreoffice") or shutil.which("soffice")
        if not executable:
            parser.error("LibreOffice is required for --impress")
        subprocess.run([executable, "-env:UserInstallation=" + (directory / "profile").as_uri(),
                        "--headless", "--convert-to", "pdf", "--outdir", str(directory),
                        str(output)], check=True, timeout=90)
        rendered = render(directory / "export.pdf", directory / "export.png", 1)
        if sorted(w[4] for w in words) != sorted(w[4] for w in rendered):
            raise AssertionError("Rendered slide text changed")
        print(f"Verified all {len(words)} words after rendering")


if __name__ == "__main__":
    main()
