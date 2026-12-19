"""Fast dependency presence check used by the Windows launcher."""

from __future__ import annotations

import importlib.util
import platform
import sys


REQUIRED_MODULES = {
    "PySide6": "PySide6",
    "QtAwesome": "qtawesome",
    "PaddleOCR": "paddleocr",
    "PaddlePaddle": "paddle",
    "OpenCV": "cv2",
    "python-pptx": "pptx",
    "Pillow": "PIL",
    "PyMuPDF": "fitz",
    "requests": "requests",
}


def main() -> None:
    if sys.version_info[:2] != (3, 13) or platform.architecture()[0] != "64bit":
        raise SystemExit(
            f"Wrong bundled Python: expected 3.13 x64, got {sys.version.split()[0]} {platform.architecture()[0]}"
        )
    missing = [
        package
        for package, module in REQUIRED_MODULES.items()
        if importlib.util.find_spec(module) is None
    ]
    if missing:
        raise SystemExit("Missing dependencies: " + ", ".join(missing))


if __name__ == "__main__":
    main()
