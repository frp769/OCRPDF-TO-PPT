"""Source styles for the editor and unattended conversions, in rendered pixels."""
from functools import lru_cache
import re
import unicodedata


def _without_subset(name):
    return re.sub(r"^[A-Z]{6}\+", "", name).strip()


@lru_cache(maxsize=512)
def _family(name):
    name = _without_subset(name)
    name = re.sub(r"(?i)[,-]?(?:bolditalic|boldoblique|bold|regular|italic|oblique)(?:mt)?$", "", name)
    # Office expects the display family, not a PDF PostScript face name.
    cjk = re.fullmatch(r"Noto(Sans|Serif)CJK(sc|tc|jp|kr|hk)", name, re.I)
    if cjk:
        return f"Noto {cjk[1].title()} CJK {cjk[2].upper()}"
    han = re.fullmatch(r"SourceHan(Sans|Serif)(CN|SC|TC|TW|JP|KR|HK)", name, re.I)
    if han:
        return f"Source Han {han[1].title()} {han[2].upper()}"
    return {
        "arialnarrow": "Arial Narrow", "arialblack": "Arial Black",
        "couriernewpsmt": "Courier New", "couriernewps": "Courier New",
        "calibri-light": "Calibri Light", "calibrilight": "Calibri Light",
        "cambriamath": "Cambria Math", "segoeui": "Segoe UI",
        "microsoftyaheilight": "Microsoft YaHei Light", "microsoftyahei-light": "Microsoft YaHei Light",
        "microsoftjhenghei": "Microsoft JhengHei", "microsoftjhengheiui": "Microsoft JhengHei UI",
        "arialmt": "Arial", "timesnewromanpsmt": "Times New Roman",
        "timesnewromanps": "Times New Roman", "times": "Times New Roman",
        "times-roman": "Times New Roman", "helvetica": "Arial", "courier": "Courier New",
        "microsoftyahei": "Microsoft YaHei", "microsoftyaheiui": "Microsoft YaHei UI",
        "heiti": "SimHei", "simsun": "SimSun", "simhei": "SimHei", "stsong-light": "SimSun",
    }.get(name.casefold(), name or "Microsoft YaHei")


def _resolve_family(name, resources):
    # Some MuPDF versions truncate long names in text spans. Only recover
    # a missing suffix when the page identifies one unambiguous resource.
    name = _without_subset(name)
    if name and resources:
        candidates = {full for full in resources if full.startswith(name)}
        if len(candidates) == 1:
            name = candidates.pop()
    return _family(name)


def pdf_zoom(page):
    """Use 144 DPI by default. Limit unusually large plans before rasterization."""
    width, height = page.rect.width, page.rect.height
    if width <= 0 or height <= 0:
        raise ValueError("Invalid PDF dimensions")
    return min(2.0, 8192 / max(width, height), (36_000_000 / (width * height)) ** .5)


def pdf_boxes(page, zoom=2.0):
    """Extract visible horizontal spans only. Leave unsupported lines to OCR."""
    import fitz
    result = []
    if page.rotation:
        return result
    families = {}
    resources = None
    flags = fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES
    for block in page.get_text("dict", flags=flags)["blocks"]:
        for line in block.get("lines", []):
            if line.get("wmode") or line["dir"][0] < .999:
                continue
            for span in line["spans"]:
                text = span["text"]
                if not text.strip() or "\ufffd" in text or span.get("alpha", 255) == 0:
                    continue
                if "char_flags" in span and not span["char_flags"] & 24:
                    continue
                left, top, right, bottom = (round(c * zoom) for c in span["bbox"])
                if right <= left or bottom <= top:
                    continue
                color = span["color"]
                face = span["font"]
                if face not in families:
                    if len(face) >= 24 and resources is None:
                        try:
                            resources = {_without_subset(row[3]) for row in page.get_fonts() if row[3]}
                        except (RuntimeError, ValueError):
                            resources = set()
                    families[face] = _resolve_family(face, resources if len(face) >= 24 else None)
                result.append({
                    "text": text, "rect": [left, top, right - left, bottom - top],
                    "font_family": families[face],
                    "font_size": max(1, round(span["size"] * zoom * 72 / 96, 2)),
                    "bold": bool(span["flags"] & 16), "italic": bool(span["flags"] & 2),
                    "text_color": [(color >> shift) & 255 for shift in (16, 8, 0)],
                    "text_color_auto": False, "style_source": "pdf",
                    "text_alpha": span.get("alpha", 255),
                })
    return result


def _key(text):
    return "".join(unicodedata.normalize("NFKC", text).casefold().split())


def match_pdf_styles(boxes, spans):
    """Only transfer style when both content and overlapping location agree."""
    if not spans:
        return
    by_text = {}
    for span in spans:
        by_text.setdefault(_key(span["text"]), []).append(span)
    for box in boxes:
        if (not isinstance(box, dict) or box.get("rect") is None
                or box.get("text_color_manual") or box.get("text_color_auto") is False):
            continue
        if len(box["rect"]) != 4:
            continue
        x, y, w, h = box["rect"]
        best, score = None, .35
        for candidate in by_text.get(_key(box.get("text") or ""), ()):
            a, b, c, d = candidate["rect"]
            iw = max(0, min(x + w, a + c) - max(x, a))
            ih = max(0, min(y + h, b + d) - max(y, b))
            overlap = iw * ih / max(1, w * h + c * d - iw * ih)
            if overlap > score:
                best, score = candidate, overlap
        if best:
            for key in ("font_family", "font_size", "bold", "italic", "text_color",
                        "text_color_auto", "style_source"):
                box[key] = best[key]
            box["text_alpha"] = best.get("text_alpha", 255)


def fit_points(text, width, height, family, bold=False, italic=False):
    """Use installed font metrics at a fixed pixel size, independent of screen DPI."""
    from PySide6.QtGui import QFont, QFontMetricsF
    if not text.strip():
        return 12
    font = QFont(family or "Microsoft YaHei")
    font.setBold(bold)
    font.setItalic(italic)
    font.setPixelSize(128)
    metrics = QFontMetricsF(font)
    lines = text.split("\n")
    width_px = max(metrics.horizontalAdvance(line) for line in lines)
    height_px = metrics.tightBoundingRect(text).height() if len(lines) == 1 else (
        metrics.height() + (len(lines) - 1) * metrics.lineSpacing())
    # Allow a small safety margin for differences in Office glyph metrics.
    scale = min((width - 8 / 3) / max(1, width_px), (height - 8 / 3) / max(1, height_px))
    return max(6, min(600, int(128 * scale * 72 / 96)))


def infer_raster_style(image, box):
    """Try a small set of installed Windows faces against the visible ink mask."""
    try:
        _compare_faces(image, box)
    except (ValueError, OSError, TypeError, OverflowError):
        # Invalid or unrenderable OCR input should keep its measured fallback.
        return


def _compare_faces(image, box):
    import os
    if os.name != "nt" or image is None or box.get("text_color_manual") or box.get("style_source") == "pdf":
        return
    text = str(box.get("text", "")).strip()
    if not 2 <= len(text) <= 48 or "\n" in text or box.get("rect") is None:
        return
    import cv2
    import numpy as np

    x, y, w, h = map(int, box["rect"])
    if not (12 <= h <= 800 and 10 <= w <= 4000):
        return
    crop = image[max(0, y):max(0, y + h), max(0, x):max(0, x + w)]
    if not crop.size:
        return
    edges = np.vstack((crop[0], crop[-1], crop[:, 0], crop[:, -1]))
    bg = np.median(edges, axis=0)
    color = np.array(box.get("text_color", [0, 0, 0])[::-1], dtype=float)
    contrast = np.linalg.norm(color - bg)
    if contrast < 35:
        return
    # Keep solid strokes and antialiased edges closer to ink than background.
    mask = np.uint8(np.linalg.norm(crop.astype(np.float32) - color, axis=2) < contrast * .55)
    u, v, iw, ih = cv2.boundingRect(mask)
    if ih < 9 or iw < w * .5 or ih < h * .4:
        return
    target = cv2.resize(mask[v:v+ih, u:u+iw].astype(np.float32), (144, 32), interpolation=cv2.INTER_AREA)
    if not .06 < target.mean() < .8:
        return
    if any("\u3400" <= c <= "\u9fff" for c in text):
        faces = [("Microsoft YaHei", "msyh.ttc", False), ("Microsoft YaHei", "msyhbd.ttc", True),
                 ("SimSun", "simsun.ttc", False), ("SimHei", "simhei.ttf", False),
                 ("KaiTi", "simkai.ttf", False)]
    elif text.isascii():
        faces = [("Arial", "arial.ttf", False), ("Arial", "arialbd.ttf", True),
                 ("Times New Roman", "times.ttf", False), ("Times New Roman", "timesbd.ttf", True),
                 ("Calibri", "calibri.ttf", False), ("Calibri", "calibrib.ttf", True)]
    else:
        return
    # Recognition often collapses a run of spaces. Compare the ink itself so
    # that a wider word gap cannot turn a sans serif into a different face.
    def align_words(bitmap):
        columns = np.flatnonzero(bitmap.max(axis=0) > .25)
        if not len(columns):
            return bitmap
        cuts = np.flatnonzero(np.diff(columns) > max(3, bitmap.shape[0] * .24))
        if len(cuts) != len(text.split()) - 1:
            return bitmap
        segments = np.split(columns, cuts + 1)
        return np.hstack([bitmap[:, c[0]:c[-1]+1] for c in segments])

    spaced = len(text.split()) > 1
    if spaced:
        target = cv2.resize(align_words(mask[v:v+ih, u:u+iw].astype(np.float32)),
                            (144, 32), interpolation=cv2.INTER_AREA)
    best = .22
    candidates = []
    for family, name, bold in faces:
        font = _reference_font(name)
        if font is None:
            continue
        glyphs = font.getmask(text, mode="L")
        bounds = glyphs.getbbox()
        if not bounds:
            continue
        left, top, right, bottom = bounds
        sx, sy = iw / (right - left), ih / (bottom - top)
        if not .78 < sx / sy < 1.28:
            continue
        ink = np.frombuffer(bytes(glyphs), dtype=np.uint8).reshape(glyphs.size[::-1])[top:bottom, left:right]
        ink = ink.astype(np.float32) / 255
        if spaced:
            ink = align_words(ink)
        sample = cv2.resize(ink, (144, 32), interpolation=cv2.INTER_AREA)
        error = float(np.mean(np.abs(sample - target))) + .25 * abs(sx / sy - 1)
        candidates.append((error, family, name, bold, sx, sy))

    # Pixel hinting changes small glyphs substantially. Recheck the two closest
    # faces at their estimated display size; keep the fallback on weak matches.
    for error, family, name, bold, sx, sy in sorted(candidates)[:2]:
        pixels = 48 * (sx * .75 + sy * .25 if not spaced else min(sx, sy))
        if 10 <= pixels <= 120:
            for px in range(round(pixels) - 1, round(pixels) + 3):
                trial = _reference_font(name, px)
                if trial is None:
                    continue
                glyph = trial.getmask(text, mode="L")
                bounds = glyph.getbbox()
                if not bounds:
                    continue
                a, b, c, d = bounds
                ink = np.frombuffer(bytes(glyph), dtype=np.uint8).reshape(glyph.size[::-1])[b:d, a:c]
                ink = ink.astype(np.float32) / 255
                if spaced:
                    ink = align_words(ink)
                sample = cv2.resize(ink, (144, 32), interpolation=cv2.INTER_AREA)
                distance = (float(np.mean(np.abs(sample - target))) +
                            .45 * abs((c - a) / iw - 1) + .2 * abs((d - b) / ih - 1))
                if distance < error:
                    error, pixels = distance, px
        if error < best:
            best = error
            size = min(600, max(1, round(pixels * .75, 2)))
            box.update(font_family=family, font_size=size, bold=bold, style_source="estimate")
            box["ink_inset"] = round(max(0, u - .025 * pixels), 2)


@lru_cache(maxsize=96)
def _reference_font(name, pixels=48):
    import os
    from PIL import ImageFont
    try:
        return ImageFont.truetype(os.path.join(os.environ["WINDIR"], "Fonts", name), pixels)
    except (KeyError, OSError):
        return None


def _all_text_selected(page, boxes, zoom):
    """Allow one redaction only for complete pages with no interactive content."""
    import fitz
    if len(boxes) < 8 or page.first_annot or page.first_widget or page.get_links():
        return False
    # A subset, rotated line or unrecognized glyph must remain in the image.
    flags = fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES
    expected = []
    for block in page.get_text("dict", flags=flags)["blocks"]:
        for line in block.get("lines", ()):
            for span in line["spans"]:
                if not span["text"].strip():
                    continue
                x, y, r, b = (round(value * zoom) for value in span["bbox"])
                expected.append((span["text"], [x, y, r - x, b - y]))
    if expected != [(box.get("text"), box["rect"]) for box in boxes]:
        return False
    # The dictionary extractor can omit clipped glyphs or synthesize spaces.
    # Check actual drawing commands too, ignoring whitespace only.
    drawn = [char[0] for span in page.get_texttrace() for char in span["chars"]]
    if any(not 0 <= value <= 0x10FFFF for value in drawn):
        return False
    selected = "".join(text for text, _ in expected)
    return [n for n in drawn if not chr(n).isspace()] == [ord(c) for c in selected if not c.isspace()]


def native_background(page, boxes, zoom=2.0):
    """Render a temporary copy without the selected text. Never edit the user's PDF."""
    import fitz
    if not boxes or page.rotation:
        raise ValueError("No horizontal PDF text")
    with fitz.open() as temp:
        temp.insert_pdf(page.parent, from_page=page.number, to_page=page.number,
                        links=False, annots=True, widgets=True)
        copy = temp[0]
        # Never apply pre-existing redaction annotations in the source document.
        for annot in list(copy.annots(types=[fitz.PDF_ANNOT_REDACT])):
            copy.delete_annot(annot)
        # MuPDF checks all marked regions per glyph. Hundreds of individual
        # annotations also make adding the next one increasingly expensive.
        if _all_text_selected(page, boxes, zoom):
            copy.add_redact_annot(copy.rect, fill=False, cross_out=False)
        else:
            for box in boxes:
                x, y, w, h = box["rect"]
                # A narrow strip through the glyphs avoids touching neighboring lines.
                strip = fitz.Rect((x + .1) / zoom, (y + h * .42) / zoom,
                                  (x + w - .1) / zoom, (y + h * .58) / zoom)
                copy.add_redact_annot(strip, fill=False, cross_out=False)
        copy.apply_redactions(images=0, graphics=0, text=0)
        return copy.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False).tobytes("png")
