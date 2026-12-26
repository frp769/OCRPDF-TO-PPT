"""Opt-in PaddleOCR CPU thread comparison with generated, non-private input.

Run python -m tests.benchmark_cpu with the full Windows environment. Each
configuration runs in a fresh process. The first inference is a warmup.
"""
import argparse
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

import fitz


def worker(directory, threads):
    # Only override the constructor argument under test. Keep the project's
    # language, models, hardware flags and pipeline settings.
    import ocr_engine

    constructor = ocr_engine.PaddleOCR

    def create(**options):
        if threads:
            options["cpu_threads"] = threads
        return constructor(**options)

    with patch.object(ocr_engine, "PaddleOCR", create):
        engine = ocr_engine.OCREngine(use_gpu=False)
    filename = str(directory / "sample.png")
    timings = []
    for run in range(3):
        start = time.perf_counter()
        boxes = engine.recognize(filename)
        elapsed = time.perf_counter() - start
        content = "".join("".join(box["text"].split()) for box in boxes)
        if content != "HELLO2026":
            raise AssertionError(f"Unexpected synthetic text: {content!r}")
        geometry = [list(box["rect"]) for box in boxes]
        print(f"CPU threads {threads or 'default'}, pass {run}, {elapsed:.3f} s, boxes {geometry}",
              flush=True)
        if run:
            timings.append(elapsed)
    summary = {"median": statistics.median(timings), "rects": geometry}
    (directory / f"{threads}.json").write_text(json.dumps(summary), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--threads", type=int, default=0, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        worker(args.worker, args.threads)
        return

    with tempfile.TemporaryDirectory() as tmp, fitz.open() as pdf:
        directory = Path(tmp)
        page = pdf.new_page(width=800, height=450)
        page.insert_text((85, 220), "HELLO 2026", fontsize=65, fontname="hebo")
        page.get_pixmap(matrix=fitz.Matrix(3.55, 3.55)).save(directory / "sample.png")
        print(f"Logical CPUs {os.cpu_count()}", flush=True)
        for threads in (0, 1, 4):
            subprocess.run([sys.executable, "-m", "tests.benchmark_cpu", "--worker", tmp,
                            "--threads", str(threads)], check=True, timeout=720)
            summary = json.loads((directory / f"{threads}.json").read_text(encoding="utf-8"))
            print(f"Measured threads={threads or 'default'} {summary}", flush=True)


if __name__ == "__main__":
    main()
