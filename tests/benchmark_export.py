"""Run from the project root with python -m tests.benchmark_export."""

import os
import tempfile
from contextlib import redirect_stdout
from statistics import median
from time import perf_counter

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from PySide6.QtWidgets import QApplication
from pptx import Presentation

from main import PPTCloneApp


def measure(operation):
    samples = []
    with open(os.devnull, "w") as sink, redirect_stdout(sink):
        operation()  # warm up
        for _ in range(5):
            start = perf_counter()
            operation()
            samples.append((perf_counter() - start) * 1000)
    print(f"median {median(samples):.1f} ms", [round(t, 1) for t in samples])


def benchmark(window, directory):
    image = os.path.join(directory, "测试 01.png")
    output = os.path.join(directory, "测试 01.pptx")
    Image.new("RGB", (1920, 1080), "white").save(image)
    window._add_image_item(image)
    window.scale_images_to_1080p()

    def apply_result():
        window.on_ocr_result(image, [{"rect": [20, 30, 300, 60], "text": "Sample"}])

    print("Apply one scaled OCR result (no inference)")
    measure(apply_result)

    def export():
        if not window._export_ppt_to_path(output):
            raise RuntimeError("Export failed")

    for count in (50, 500):
        print(f"Export one slide with {count} editable boxes (fixed size)")
        window.box_data[image] = [
            {"text": f"第 {i} 行", "font_size": 12,
             "rect": [i % 20 * 96, i // 20 * 42, 92, 40]}
            for i in range(count)
        ]
        measure(export)
        shapes = Presentation(output).slides[0].shapes
        if len(shapes) != count + 1 or len({s.shape_id for s in shapes}) != len(shapes):
            raise AssertionError("Missing or duplicate shapes")


if __name__ == "__main__":
    app = QApplication.instance() or QApplication([])
    window = PPTCloneApp()
    try:
        with tempfile.TemporaryDirectory() as directory:
            benchmark(window, directory)
    finally:
        window.close()
        app.processEvents()
