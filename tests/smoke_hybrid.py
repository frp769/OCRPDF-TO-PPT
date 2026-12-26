"""Opt-in CPU smoke test. Uses real PaddleOCR and may download models."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import fitz
from pptx import Presentation

import agent


def main():
    with tempfile.TemporaryDirectory() as tmp:
        source, output = Path(tmp) / "混排 01.pdf", Path(tmp) / "editable.pptx"
        with fitz.open() as doc, fitz.open() as raster:
            page = doc.new_page(width=800, height=450)
            page.insert_text((65, 100), "Native heading", fontname="hebo", fontsize=32,
                             color=(0, 0, 1))
            picture = raster.new_page(width=650, height=180)
            picture.insert_text((30, 110), "HELLO 2026", fontsize=65, fontname="hebo",
                                color=(.1, .3, .6))
            png = picture.get_pixmap(matrix=fitz.Matrix(2, 2)).tobytes("png")
            page.insert_image((65, 150, 715, 330), stream=png)
            doc.save(source)
        original = source.read_bytes()
        for mode in ("auto", "hybrid"):
            args = [sys.executable, agent.__file__, str(source), "--mode", mode, "--text"]
            if mode == "hybrid":
                args.extend(["-o", str(output)])
            run = subprocess.run(args, stdout=subprocess.PIPE, timeout=600)
            report = json.loads(run.stdout)
            if run.returncode or not report["ok"]:
                raise RuntimeError(report.get("error"))
            info = report["pages"][0]
            print(f"{mode} -> {info['method']}, {info['boxes']} editable text boxes")
            if mode == "auto" and info["boxes"] != 1:
                raise AssertionError("Expected native text only")
        shapes = list(Presentation(output).slides[0].shapes)[1:]
        font = shapes[0].text_frame.paragraphs[0].font
        if (shapes[0].text != "Native heading" or font.name != "Arial" or not font.bold
                or font.size.pt != 48 or list(font.color.rgb) != [0, 0, 255]):
            raise AssertionError("Native heading style was lost")
        recognized = "".join("".join(s.text.split()) for s in shapes[1:])
        if recognized != "HELLO2026" or info["background"] != "native+fill":
            raise AssertionError(f"Unexpected result for the synthetic image: {recognized!r}")
        if source.read_bytes() != original:
            raise AssertionError("Source changed")
        print("Verified the heading, OCR result, fill method and original PDF")
        print("Estimated raster RGB:", info["items"][1]["text_color"])


if __name__ == "__main__":
    main()
