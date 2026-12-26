"""Run python -m tests.benchmark_native in the checkout under test."""
import argparse
import contextlib
import io
from pathlib import Path
import statistics
import tempfile
import time
from unittest.mock import patch

import fitz
from pptx import Presentation

import agent
from style_match import native_background, pdf_boxes


def dense_page(doc):
    page = doc.new_page(width=960, height=540)
    page.draw_rect(page.rect, color=None, fill=(.1, .2, .6))
    shape = page.new_shape()
    for i in range(300):
        shape.insert_text((20 + 90 * (i % 10), 20 + 17 * (i // 10)),
                          f"Metric {i}", color=(1, 1, 1), fontsize=11)
    shape.commit()
    return page


def measure(operation):
    operation()
    samples = []
    for _ in range(5):
        start = time.perf_counter()
        result = operation()
        samples.append((time.perf_counter() - start) * 1000)
    print(f"median {statistics.median(samples):.1f} ms", [round(t, 1) for t in samples])
    return result


def benchmark(doc, source):
    page = doc[0]
    boxes = pdf_boxes(page)
    print(f"Native background, {len(boxes)} spans")
    background = measure(lambda: native_background(page, boxes))

    def export():
        out = io.BytesIO()
        with contextlib.redirect_stdout(io.StringIO()):
            agent.convert(source, mode="native", output=out)
        return out

    print("Native conversion including PPTX serialization")
    slide = Presentation(measure(export)).slides[0]
    if (slide.shapes[0].image.blob != background or
            [s.text for s in slide.shapes if s.has_text_frame] != [f"Metric {i}" for i in range(300)]):
        raise AssertionError("Unexpected slide content")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--memory", action="store_true", help="Exclude input filesystem access")
    args = parser.parse_args()
    with fitz.open() as doc:
        dense_page(doc)
        if args.memory:
            # Keep the normal converter and only substitute the source file open.
            real_open, data = fitz.open, doc.tobytes()

            def open_sample(*args, **kwargs):
                if args == ("sample.pdf",):
                    return real_open(stream=data, filetype="pdf")
                return real_open(*args, **kwargs)

            with patch.object(fitz, "open", open_sample):
                benchmark(doc, Path("sample.pdf"))
        else:
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "sample.pdf"
                doc.save(path)
                benchmark(doc, path)
