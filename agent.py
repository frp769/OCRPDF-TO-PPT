"""Headless local conversion. stdout is reserved for the JSON result."""
import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile

import fitz
from PIL import Image

from image_utils import ocr_image_size, slide_rgb
from ppt_export import PPTExporter
from style_match import pdf_boxes, pdf_zoom, match_pdf_styles, fit_points, infer_raster_style, native_background


class _OCRSession:
    """Keep one lazy CPU model and Qt application per invocation."""

    def __init__(self):
        self.engine = None
        self.app = None

    def get_engine(self):
        if self.engine is None:
            if sys.platform != "win32":
                os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
            root = Path(__file__).resolve().parent
            cache = "model" if (root / "model").is_dir() else ".paddlex"
            os.environ.setdefault("PADDLE_PDX_CACHE_HOME", str(root / cache))
            os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
            from PySide6.QtWidgets import QApplication
            self.app = QApplication.instance() or QApplication([])
            from ocr_engine import OCREngine
            self.engine = OCREngine(use_gpu=False)
        return self.engine


def _ocr(path, spans, engine):
    import main

    image = main._imread_any(str(path))
    if image is None:
        raise ValueError("Unreadable image")
    height, width = image.shape[:2]
    scaled_width, target = ocr_image_size(width, height)
    resize = (scaled_width, target) != (width, height)
    source = path
    if resize:
        scaled = main.cv2.resize(image, (scaled_width, target), interpolation=(
            main.cv2.INTER_AREA if target < height or scaled_width < width else main.cv2.INTER_CUBIC))
        source = path.with_name("scaled.png")
        if not main._imwrite_any(str(source), scaled):
            raise OSError("Unable to prepare OCR image")
    boxes = engine.recognize(str(source))
    if resize:
        main._map_ocr_boxes(boxes, sx=width / scaled_width, sy=height / target)
    match_pdf_styles(boxes, spans)
    for box in boxes:
        if box.get("style_source") == "pdf":
            continue
        box["text_color"] = main.extract_text_color_from_region(image, box["rect"]) or [0, 0, 0]
        box["font_family"] = "Microsoft YaHei"
        box["font_size"] = fit_points(box["text"], *box["rect"][2:], box["font_family"])
        box["style_source"] = "estimate"
        infer_raster_style(image, box)
    return boxes


def _fill(path, boxes):
    from main import InpaintThread
    name = str(path)
    worker = InpaintThread(images=[name], box_data={name: boxes}, out_dir=str(path.parent),
                           api_url=[], run_mode=InpaintThread.RUN_FILL)
    errors = []
    worker.error.connect(errors.append)
    worker.run()
    if errors or not worker.results:
        raise RuntimeError(errors[0] if errors else "Solid fill failed")
    return Path(worker.results[0][1]).read_bytes()


def _page_indices(spec, count):
    """One-based inclusive ranges. Validate bounds before expanding a range."""
    if spec is None:
        return range(count)
    indices = []
    previous = 0
    for part in spec.split(","):
        match = re.fullmatch(r"([0-9]+)(?:-([0-9]+))?", part.strip())
        if not match:
            raise ValueError("Expected page numbers or ranges, e.g. --pages 1,3-5")
        first = int(match[1])
        last = int(match[2] or match[1])
        if not previous < first <= last <= count:
            raise ValueError(f"Select increasing, non-overlapping pages within 1-{count}")
        indices.extend(range(first - 1, last))
        previous = last
    return indices


def _render_size(page):
    # Use the same outward rounding as get_pixmap, including fractional PDF sizes.
    zoom = pdf_zoom(page)
    bounds = (page.rect * fitz.Matrix(zoom, zoom)).irect
    return bounds.width, bounds.height


def convert(source, mode="auto", *, output=None, clean=True, include_text=False,
            pages=None, overwrite=True, session=None):
    """Accept a PDF or a single image. No graphical dialogs or remote cleaner."""
    source = Path(source)
    if source.suffix.casefold() not in {".pdf", ".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}:
        raise ValueError("Expected PDF or a supported image")
    if mode not in {"auto", "ocr", "native", "hybrid"}:
        raise ValueError("Unknown conversion mode")
    if output is not None and not hasattr(output, "write"):
        output = Path(output)
        if output.resolve() == source.resolve() or output.suffix.lower() != ".pptx":
            raise ValueError("Choose a different .pptx destination")
    is_pdf = source.suffix.lower() == ".pdf"
    if not is_pdf and mode == "native":
        raise ValueError("Native mode requires a PDF")
    report = {"pages": [], "boxes": 0}
    if session is None:
        session = _OCRSession()
    with contextlib.ExitStack() as stack:
        if is_pdf:
            doc = stack.enter_context(fitz.open(str(source)))
            if doc.needs_pass:
                raise ValueError("Password-protected PDF")
            indices = _page_indices(pages, doc.page_count)
            sizes = [_render_size(doc[index]) for index in indices]
        else:
            with Image.open(source) as image:
                if getattr(image, "n_frames", 1) != 1:
                    raise ValueError("Multi-frame images are not supported. Convert to PDF or split first.")
                indices = _page_indices(pages, 1)
                with slide_rgb(image) as raster:
                    sizes = [raster.size]
                    buffer = io.BytesIO()
                    raster.save(buffer, format="PNG")
                    data = buffer.getvalue()
        if not sizes:
            raise ValueError("No pages")
        if output is not None:
            scaled = [PPTExporter._scale_to_ppt_limit(*size) for size in sizes]
            exporter = PPTExporter(slide_size_px=(max(s[0] for s in scaled), max(s[1] for s in scaled)))

        for index, size in zip(indices, sizes):
            page = doc[index] if is_pdf else None
            zoom = pdf_zoom(page) if is_pdf else 1
            spans = pdf_boxes(page, zoom) if is_pdf else []
            # A genuinely empty page needs neither a model nor a temporary image.
            blank = (is_pdf and not spans and mode in {"auto", "hybrid"}
                     and not page.get_contents() and not page.first_annot and not page.first_widget)
            mixed = (mode == "hybrid" and bool(spans) and any(
                page.rect.intersects(info["bbox"]) for info in page.get_image_info()))
            use_ocr = mode == "ocr" or mixed or (not spans and not blank and mode != "native")
            if mode == "native" and not spans:
                raise ValueError(f"Page {index + 1} has no supported text. Use auto or ocr.")
            if is_pdf and (output is not None or use_ocr):
                if spans and (not use_ocr or mixed):
                    data = native_background(page, spans, zoom)
                else:
                    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
                    data = pix.tobytes("png")
                    size = (pix.width, pix.height)
                    del pix
            boxes = spans
            if use_ocr:
                with tempfile.TemporaryDirectory(prefix="powerocr-") as folder:
                    path = Path(folder) / "page.png"
                    path.write_bytes(data)
                    # On mixed pages the PDF lettering has already been removed.
                    # Never re-estimate its styles or apply solid fill to those areas.
                    recognized = _ocr(path, [] if mixed else spans, session.get_engine())
                    boxes = spans + recognized if mixed else recognized
                    if clean and recognized and output is not None:
                        data = _fill(path, recognized)

            method = "blank" if blank else "hybrid" if mixed else "ocr" if use_ocr else "native"
            entry = {"page": index + 1, "method": method, "boxes": len(boxes)}
            if output is not None:
                background = "original" if blank or method == "ocr" else "native"
                if use_ocr and clean and recognized:
                    background = "native+fill" if mixed else "fill"
                entry["background"] = background
            if is_pdf and zoom != 2.0:
                entry["pdf_zoom"] = zoom
            if include_text:
                entry["items"] = [{k: v for k, v in b.items() if k != "bbox"} for b in boxes]
            report["pages"].append(entry)
            report["boxes"] += len(boxes)
            if output is not None:
                scale = PPTExporter._scale_to_ppt_limit(*size)[2]
                slide_boxes = [dict(b, font_size=max(1, round(b["font_size"] * scale, 2))) for b in boxes]
                exporter.add_image_with_text_boxes(io.BytesIO(data), slide_boxes)
        if output is not None and not exporter.save(output, overwrite=overwrite):
            raise exporter.save_error
    return report


class JsonParser(argparse.ArgumentParser):
    def error(self, message):
        print(json.dumps({"ok": False, "error": message}))
        self.exit(2)


def _convert_one(source, output, args, session):
    if output is not None:
        if output.suffix.lower() != ".pptx" or output.resolve() == source.resolve():
            raise ValueError("Choose a different .pptx destination")
        if output.exists() and not args.overwrite:
            raise FileExistsError("Output exists. Use --overwrite to replace it.")
    return convert(source, args.mode, output=output, session=session,
                   clean=not args.keep_image, include_text=args.text,
                   pages=args.pages, overwrite=args.overwrite)


def _batch(args, session):
    """Process in input order. Never let a later job replace an earlier one."""
    outputs = [args.output_dir / (p.stem + ".pptx") if args.output_dir else None
               for p in args.batch]
    if args.output_dir:
        names = {str(p.resolve()).casefold() for p in outputs}
        if len(names) != len(outputs):
            raise ValueError("Duplicate output names. Use distinct input stems or separate batches.")
        if names.intersection(str(p.resolve()).casefold() for p in args.batch):
            raise ValueError("A batch output would overwrite an input")
    files = []
    for source, output in zip(args.batch, outputs):
        entry = {"input": source.name}
        try:
            entry.update(_convert_one(source, output, args, session), ok=True)
            if output:
                entry["output"] = output.name
        except Exception as exc:
            entry.update(ok=False, error=str(exc))
        files.append(entry)
    failed = sum(not entry["ok"] for entry in files)
    report = {"ok": failed == 0, "files": files, "failed": failed}
    if failed:
        report["error"] = f"{failed} of {len(files)} files failed"
    return report


def main(argv=None):
    parser = JsonParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("input", nargs="?", type=Path)
    inputs.add_argument("--batch", nargs="+", type=Path, metavar="FILE",
                        help="Process several files in order using the same OCR model")
    outputs = parser.add_mutually_exclusive_group()
    outputs.add_argument("-o", "--output", type=Path, help="PPTX destination. Omit for inspection.")
    outputs.add_argument("--output-dir", type=Path, help="Batch destination, one PPTX per input")
    parser.add_argument("--mode", choices=("auto", "native", "ocr", "hybrid"), default="auto")
    parser.add_argument("--pages", help="Increasing source page numbers and ranges, e.g. 1,3-5")
    parser.add_argument("--text", action="store_true", help="Include editable text and style in JSON")
    background = parser.add_mutually_exclusive_group()
    background.add_argument("--clean", action="store_true", help="Local solid fill for OCR pages (default)")
    background.add_argument("--keep-image", action="store_true", help="Keep the uncleaned OCR background")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.batch and args.output:
            raise ValueError("Use --output-dir with --batch")
        if args.input and args.output_dir:
            raise ValueError("Use --output-dir only with --batch")
        if (args.clean or args.keep_image) and not (args.output or args.output_dir):
            raise ValueError("Background options require --output or --output-dir")
        with contextlib.redirect_stdout(sys.stderr):
            session = _OCRSession()
            if args.batch:
                report = _batch(args, session)
            else:
                report = {"ok": True, **_convert_one(args.input, args.output, args, session)}
        print(json.dumps(report, ensure_ascii=True))
        return 0 if report["ok"] else 1
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
