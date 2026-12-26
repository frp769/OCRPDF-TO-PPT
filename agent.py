"""Headless local conversion. stdout is reserved for the JSON result."""
import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile

import fitz
from PIL import Image

from ppt_export import PPTExporter
from style_match import pdf_boxes, match_pdf_styles, fit_points, infer_raster_style, native_background


def _ocr(path, spans, engine):
    import main

    image = main._imread_any(str(path))
    if image is None:
        raise ValueError("Unreadable image")
    height, width = image.shape[:2]
    target = max(main.OCR_MIN_IMAGE_HEIGHT, min(height, main.OCR_MAX_IMAGE_HEIGHT))
    # Do not blow up very wide, low text strips to a multi-gigabyte raster.
    target = min(target, max(1, int(8192 * height / max(1, width))))
    source = path
    if target != height:
        scaled_width = max(1, int(width * target / height))
        scaled = main.cv2.resize(image, (scaled_width, target), interpolation=(
            main.cv2.INTER_AREA if target < height else main.cv2.INTER_CUBIC))
        source = path.with_name("scaled.png")
        if not main._imwrite_any(str(source), scaled):
            raise OSError("Unable to prepare OCR image")
    boxes = engine.recognize(str(source))
    if target != height:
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


def convert(source, mode="auto", *, output=None, clean=True, include_text=False):
    """Accept a PDF or a single image. No graphical dialogs or remote cleaner."""
    source = Path(source)
    if source.suffix.casefold() not in {".pdf", ".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}:
        raise ValueError("Expected PDF or a supported image")
    if mode not in {"auto", "ocr", "native"}:
        raise ValueError("Unknown conversion mode")
    if output is not None and not hasattr(output, "write"):
        output = Path(output)
        if output.resolve() == source.resolve() or output.suffix.lower() != ".pptx":
            raise ValueError("Choose a different .pptx destination")
    is_pdf = source.suffix.lower() == ".pdf"
    if not is_pdf and mode == "native":
        raise ValueError("Native mode requires a PDF")
    report = {"pages": [], "boxes": 0}
    engine = app = None
    with contextlib.ExitStack() as stack:
        if is_pdf:
            doc = stack.enter_context(fitz.open(str(source)))
            if doc.needs_pass:
                raise ValueError("Password-protected PDF")
            sizes = [(round(p.rect.width * 2), round(p.rect.height * 2)) for p in doc]
        else:
            with Image.open(source) as image:
                if getattr(image, "n_frames", 1) != 1:
                    raise ValueError("Multi-frame images are not supported. Convert to PDF or split first.")
                sizes = [image.size]
        if not sizes:
            raise ValueError("No pages")
        if output is not None:
            scaled = [PPTExporter._scale_to_ppt_limit(*size) for size in sizes]
            exporter = PPTExporter(slide_size_px=(max(s[0] for s in scaled), max(s[1] for s in scaled)))

        for index, size in enumerate(sizes):
            page = doc[index] if is_pdf else None
            spans = pdf_boxes(page) if is_pdf else []
            use_ocr = mode == "ocr" or (mode == "auto" and not spans)
            if mode == "native" and not spans:
                raise ValueError(f"Page {index + 1} has no supported text. Use auto or ocr.")
            if output is not None or use_ocr:
                if is_pdf:
                    if not use_ocr:
                        data = native_background(page, spans)
                    else:
                        pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
                        data = pix.tobytes("png")
                        size = (pix.width, pix.height)
                else:
                    with Image.open(source) as image:
                        buffer = io.BytesIO()
                        image.convert("RGB").save(buffer, format="PNG")
                        data = buffer.getvalue()
            boxes = spans
            if use_ocr:
                with tempfile.TemporaryDirectory(prefix="powerocr-") as folder:
                    path = Path(folder) / "page.png"
                    path.write_bytes(data)
                    if engine is None:
                        if sys.platform != "win32":
                            os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
                        root = Path(__file__).resolve().parent
                        cache = "model" if (root / "model").is_dir() else ".paddlex"
                        os.environ.setdefault("PADDLE_PDX_CACHE_HOME", str(root / cache))
                        os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
                        from PySide6.QtWidgets import QApplication
                        app = QApplication.instance() or QApplication([])
                        from ocr_engine import OCREngine
                        engine = OCREngine(use_gpu=False)
                    boxes = _ocr(path, spans, engine)
                    if clean and boxes and output is not None:
                        data = _fill(path, boxes)

            entry = {"page": index + 1, "method": "ocr" if use_ocr else "native",
                     "boxes": len(boxes)}
            if output is not None:
                entry["background"] = ("native" if not use_ocr else
                                       "fill" if clean and boxes else "original")
            if include_text:
                entry["items"] = [{k: v for k, v in b.items() if k != "bbox"} for b in boxes]
            report["pages"].append(entry)
            report["boxes"] += len(boxes)
            if output is not None:
                scale = PPTExporter._scale_to_ppt_limit(*size)[2]
                slide_boxes = [dict(b, font_size=max(1, round(b["font_size"] * scale, 2))) for b in boxes]
                exporter.add_image_with_text_boxes(io.BytesIO(data), slide_boxes)
        if output is not None and not exporter.save(output):
            raise exporter.save_error
    return report


class JsonParser(argparse.ArgumentParser):
    def error(self, message):
        print(json.dumps({"ok": False, "error": message}))
        self.exit(2)


def main(argv=None):
    parser = JsonParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("-o", "--output", type=Path, help="PPTX destination. Omit for inspection.")
    parser.add_argument("--mode", choices=("auto", "native", "ocr"), default="auto")
    parser.add_argument("--text", action="store_true", help="Include editable text and style in JSON")
    background = parser.add_mutually_exclusive_group()
    background.add_argument("--clean", action="store_true", help="Local solid fill for OCR pages (default)")
    background.add_argument("--keep-image", action="store_true", help="Keep the uncleaned OCR background")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args(argv)
    try:
        if (args.clean or args.keep_image) and not args.output:
            raise ValueError("Background options require --output")
        if args.output:
            if args.output.suffix.lower() != ".pptx" or args.output.resolve() == args.input.resolve():
                raise ValueError("Choose a different .pptx destination")
            if args.output.exists() and not args.overwrite:
                raise FileExistsError("Output exists. Use --overwrite to replace it.")
        with contextlib.redirect_stdout(sys.stderr):
            result = convert(args.input, args.mode, output=args.output,
                             clean=not args.keep_image, include_text=args.text)
        print(json.dumps({"ok": True, **result}, ensure_ascii=True))
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
