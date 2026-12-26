"""Time two separate Agent invocations against a single batch with real CPU models."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import fitz
from pptx import Presentation

import agent


def run(*args):
    result = subprocess.run([sys.executable, agent.__file__, *map(str, args)],
                            stdout=subprocess.PIPE, timeout=600)
    report = json.loads(result.stdout)
    if result.returncode or not report["ok"]:
        raise RuntimeError(report.get("error"))
    return report


def benchmark(folder):
    files = []
    for year in (2026, 2027):
        path = folder / f"Sample {year}.png"
        with fitz.open() as doc:
            page = doc.new_page(width=800, height=450)
            page.insert_text((85, 220), f"HELLO {year}", fontsize=65, fontname="hebo")
            page.get_pixmap(matrix=fitz.Matrix(2, 2)).save(path)
        files.append(path)
    run(files[0])  # Cache models before timing. Each command starts a fresh process.
    start = time.perf_counter()
    for path in files:
        run(path, "-o", path.with_suffix(".pptx"))
    separate = time.perf_counter() - start
    start = time.perf_counter()
    report = run("--batch", *files, "--output-dir", folder / "batch")
    batch = time.perf_counter() - start
    if len(report["files"]) != len(files):
        raise AssertionError("Missing batch result")
    for year, path in zip((2026, 2027), files):
        for directory in (folder, folder / "batch"):
            slide = Presentation(directory / (path.stem + ".pptx")).slides[0]
            recognized = "".join("".join(s.text.split()) for s in slide.shapes if s.has_text_frame)
            if recognized != f"HELLO{year}":
                raise AssertionError(f"Unexpected synthetic text {recognized!r}")
    print(f"Two files, separate CLI {separate:.2f} s, batch CLI {batch:.2f} s, four outputs verified")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        benchmark(Path(tmp))
