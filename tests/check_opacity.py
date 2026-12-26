"""Optional CPU check for rendered PDF text opacity. Requires LibreOffice on PATH."""
import io
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import fitz
from PIL import Image

import agent


def ink(page, zoom):
    png = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom)).tobytes("png")
    with Image.open(io.BytesIO(png)) as image:
        return tuple(lo for lo, _ in image.getextrema())


def main():
    office = shutil.which("libreoffice") or shutil.which("soffice")
    if not office:
        raise RuntimeError("Install LibreOffice Impress to run this optional check")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        source, output = folder / "blue.pdf", folder / "result.pptx"
        with fitz.open() as doc:
            page = doc.new_page(width=300, height=140)
            page.insert_text((20, 85), "TEST", fontname="hebo", fontsize=60,
                             color=(0, 0, 1), fill_opacity=.4)
            expected = ink(page, 1.5)
            doc.save(source)
        subprocess.run([sys.executable, agent.__file__, str(source), "--mode", "native",
                        "-o", str(output)], check=True, timeout=60)
        subprocess.run([office, "-env:UserInstallation=" + (folder / "profile").as_uri(),
                        "--headless", "--convert-to", "pdf", "--outdir", tmp, str(output)],
                       check=True, timeout=90)
        with fitz.open(folder / "result.pdf") as doc:
            actual = ink(doc[0], 1)
            if doc[0].get_text().strip() != "TEST":
                raise AssertionError("Missing or incorrect text")
        print(f"Original ink RGB {expected}, rendered PPTX ink RGB {actual}")
        if max(abs(a - b) for a, b in zip(actual, expected)) > 3:
            raise AssertionError("Opacity changed during conversion")


if __name__ == "__main__":
    main()
