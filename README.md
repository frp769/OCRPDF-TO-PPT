[中文](README.zh-CN.md) | English

# OCRPDF-TO-PPT · PowerOCR Presentation

Turn PDFs, scans and screenshots into editable PowerPoint slides. Use the Windows editor for visual corrections or the command line for unattended jobs. Each slide contains a background image and movable text boxes. Charts, photos and table lines stay in the background.

**First run**　Extract the project and double-click `安装或修复依赖.bat` to install dependencies. Then open `一键启动 OCRPDF-TO-PPT.bat`. Requires 64-bit Windows 10 version 1809 or later, or Windows 11 x64.

![Windows editor showing a PDF text selection, point size, color and export background](docs/images/main-window.png)

## Choose a conversion path

| Input | Use | What to check |
| --- | --- | --- |
| PDF with selectable text | Drop it into the editor and choose **PDF Text** | Reads horizontal text, font, color and size. Skips edited pages, active selections and existing cleaned backgrounds |
| Image or scan | Run OCR for a page or region, proofread, then clean | Font matching uses installed faces. Review small text, shadows and textured areas |
| PDF with a native heading and a screenshot on the same page | Use `--mode hybrid` in the CLI | Extracts the heading first and runs OCR on the remaining image. Default `auto` only extracts native text here |

Select a box to adjust fractional point size, RGB, bold or italic. Use the format brush to copy a style. Semi-transparent PDF text shows its opacity. Choosing a new color sets it to fully opaque. **Restore style** recovers the extracted typeface, size, color and opacity while keeping text edits and placement. The status bar shows the box count and the backgrounds used for preview and export. Switching the preview back to the original leaves the cleaned export intact.

## A real conversion

| Synthetic source PDF | Exported PPTX rendered by LibreOffice Impress |
| --- | --- |
| ![Original synthetic library report](docs/images/source.png) | ![Rendered editable presentation](docs/images/export.png) |

The sample library report produced 17 editable text boxes. The script reads back each string, font, point size and RGB value, then checks all 37 words after rendering. Edit the numbers and headings independently of the bars. [Demo script](tests/make_demo.py) · [Render check](https://github.com/frp769/OCRPDF-TO-PPT/actions/runs/51994217726)

## Agent and CLI

Run in PowerShell from the project directory after setup. The first command inspects a document. The second exports pages 1, 3, 4 and 5. Adjust the range to fit the input. The third shares one OCR engine across independent files.

```powershell
$python = ".\.venv-launcher\Scripts\python.exe"
& $python .\agent.py ".\sample.pdf"
& $python .\agent.py ".\sample.pdf" --mode hybrid --pages 1,3-5 -o ".\result.pptx"
& $python .\agent.py --batch ".\sample.pdf" ".\photo.png" --output-dir ".\slides"
```

Read JSON from stdout. Add `--text` only when the caller needs text and styles. Existing outputs are protected by default. The CLI runs on the CPU with local solid fill. First use may download OCR models. [CLI options, return values and errors](docs/agent.md)

## Current interface

The View tab contains text-background, color-picking, opacity, and PowerPoint preview controls. The Settings tab contains OCR, cleaning, language, and editing controls.

<p>
  <img src="docs/images/view-tab.png" alt="View tab" width="49%">
  <img src="docs/images/settings-tab.png" alt="Settings tab" width="49%">
</p>

### Edit

- Clipboard: paste text boxes or images.
- Slides: new blank slide, duplicate, delete, move up, and move down.

### Home

- Extract PDF text or import images, PDFs, and text boxes.
- OCR: current page or all pages.
- Export: create a PPTX file.
- ROI: select or clear a processing region.
- Cleaning: Smart Clean, Solid Fill, IOPaint, preview, and restore original.

### View

- Enable or disable text-box backgrounds in the exported presentation.
- Set a global background color, pick a color from the image, and adjust background opacity.
- Preview the PowerPoint result.

### Settings

- Open OCR Settings and Clean Settings, or reload the OCR engine.
- Switch between Auto/System, Chinese, and English.
- Access undo, redo, cut, copy, and paste.

## Requirements

- Windows 10 build 17763 or later, or Windows 11 on x64.
- Python 3.13; the bundled Windows setup and launch scripts check this version.
- An internet connection for first-time dependency installation and OCR model downloads.
- Several GB of free disk space is recommended for the Python environment and OCR models.

PaddlePaddle support depends on the Python, CUDA, and driver combination. CPU mode works by default. For GPU acceleration, install the PaddlePaddle build that matches the local CUDA environment.

## Quick start (recommended)

### 1. Get the project

```powershell
git clone https://github.com/frp769/OCRPDF-TO-PPT.git
cd OCRPDF-TO-PPT
```

You can also download and extract the repository ZIP.

### 2. Install or repair dependencies

For the first run, double-click `安装或修复依赖.bat`. It uses an existing Python 3.13 x64 installation or downloads the official installer and verifies its signature. It prepares `.runtime` and `.venv-launcher`, installs the dependencies, and validates the key imports.

### 3. Start the application

Double-click `一键启动 OCRPDF-TO-PPT.bat`.

The launcher runs a dependency preflight and opens the GUI through `pythonw.exe`. You therefore **do not need to run `python main.py` in a console**. If startup fails, inspect `logs/launcher.log` or run the dependency repair script again.

PaddleOCR/PaddleX may download models the first time OCR is used. Models remain in the local cache and are not uploaded to GitHub.

## Workflow

### 1. Import images or a PDF

- Click Import Image or press `Ctrl+O`. Photos follow their EXIF orientation. Transparent pixels are composited over white. WebP images use a temporary PNG for export. The source file stays unchanged.
- Click Import PDF or press `Ctrl+Shift+O`.
- PDF pages are rendered as images and added to the thumbnail list on the left.
- You can also create blank slides, duplicate the current slide, delete slides, and change their order.

### 2. Extract PDF text or run OCR

For text PDFs, start with PDF Text. The resulting slides are ready for editing and export. Run OCR separately on scanned pages.

- OCR Current recognizes only the active page (`Ctrl+Enter`).
- OCR All processes every page (`Ctrl+R`).
- To process only part of a page, draw an ROI first; clear it when you want to return to the full-page range.

### 3. Edit recognized content

- Click a text box to select it, drag it to move it, or drag its handles to resize it.
- Double-click a text box to edit its text.
- Use the right properties panel to change text, size, color, bold, alignment, background, and opacity.
- Each box can opt in or out of cleaning and can use its own cleaning mode.
- Apply Style to All Boxes on Slide quickly makes the current page consistent.
- `Ctrl+C / Ctrl+X / Ctrl+V` copy, cut, and paste text boxes.
- With no box selected, `Ctrl+V` can paste a clipboard image; `Ctrl+Shift+V` pastes an image directly.

#### Multi-select and batch delete

1. Hold `Ctrl` and click each box you want to add to or remove from the selection.
2. All selected boxes stay selected.
3. Press `Delete`, or use Delete Selected Boxes in the right panel, to remove the entire selection at once.
4. Press `Ctrl+Z` if you need to undo the deletion.

### 4. Remove source text from the background

Cleaning reduces the double-text effect caused by original text remaining in the image underneath the new OCR boxes.

- **Smart Clean:** prefers solid fill for simple backgrounds and automatically uses IOPaint for complex textures or explicitly configured boxes.
- **Solid Fill:** fills text regions with a sampled background color; it works best on white or uniform backgrounds.
- **IOPaint:** always calls the optional local IOPaint API and is useful for photos or textured backgrounds.

Each mode can process the current page or every page. Clean Preview toggles between the source and cleaned background, while Restore Original clears the current page's cleaned result.

To use IOPaint, start a local service such as:

```powershell
iopaint start --host 127.0.0.1 --port 8080
```

Then enable it under Settings → Clean Settings. The safe example endpoint is `http://127.0.0.1:8080/api/v1/inpaint`.

### 5. Preview and export

- Press `F5` or click Preview PPT.
- Press `Ctrl+S` or click Export PPT to save a `.pptx` file.
- A cleaned page background is preferred when one is available.
- OCR text is exported as independent PowerPoint text boxes and remains editable.

## Keyboard shortcuts

Press `F1` in the application to open the complete shortcut reference.

| Action | Shortcut |
| --- | --- |
| Import image / PDF | `Ctrl+O` / `Ctrl+Shift+O` |
| OCR current / all | `Ctrl+Enter` / `Ctrl+R` |
| Smart Clean current / all | `Ctrl+I` / `Ctrl+Shift+I` |
| Export / preview PPT | `Ctrl+S` / `F5` |
| New / duplicate slide | `Ctrl+N` / `Ctrl+D` |
| Move slide up / down | `Alt+Up` / `Alt+Down` |
| Previous / next slide | `PageUp` / `PageDown` |
| Add or remove a box from selection | `Ctrl+Click` |
| Delete all selected boxes | `Delete` |
| Undo / redo | `Ctrl+Z` / `Ctrl+Y` |
| Paste image | `Ctrl+Shift+V` |
| Fit to window | `Ctrl+0` |
| Zoom in / out | `Ctrl++` / `Ctrl+-` |
| Toggle thumbnails | `Ctrl+Alt+L` |
| Toggle properties panel | `Ctrl+Alt+R` |
| Shortcut help | `F1` |

The canvas also supports `Ctrl+Wheel` for zoom and middle-button dragging for panning.

## Advanced: manual console launch

The one-click launcher covers normal use. For development or troubleshooting only, you can create a separate environment and launch manually:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -U pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

This manual `.venv` is separate from the launcher's `.venv-launcher` environment.

## Configuration and privacy

- Runtime configuration is stored locally in `settings.json`. The previous valid version is kept in `settings.json.bak` for recovery.
- Because it may contain local paths or private service endpoints, `settings.json` is excluded by `.gitignore`.
- Copy `settings.example.json` when you need a safe template; it contains localhost endpoints only.
- Virtual environments, logs, model caches, AI/cleaning caches, generated PDF/PPT files, and archives are excluded from Git.
- Review your own screenshots, sample documents, and new configuration before publishing changes.

## Troubleshooting

### Double-clicking the launcher does not open a window

1. Inspect `logs/launcher.log`.
2. Run `安装或修复依赖.bat` again.
3. Check available disk space and write access to `.runtime` and `.venv-launcher`.
4. If security software blocked the scripts, allow the project's BAT, PowerShell, and `pythonw.exe` processes.

### The first OCR run is slow

The first run may download and initialize OCR models. Keep the network available and make sure the model cache directory is writable.

### PDF import fails

Run the dependency repair script and confirm that PyMuPDF was installed successfully.

### GPU mode is unavailable

The application attempts to fall back to CPU. If GPU mode is required, verify that the PaddlePaddle GPU wheel, CUDA, and graphics driver versions match.

### IOPaint cleaning fails

Make sure the local IOPaint service is running and check the endpoint under Settings → Clean Settings. Smart Clean and Solid Fill do not require IOPaint for simple solid-color regions.

## Project structure

```text
OCRPDF-TO-PPT/
├─ 一键启动 OCRPDF-TO-PPT.bat   # Daily launch entry point
├─ 安装或修复依赖.bat           # First-time setup and repair
├─ scripts/
│  ├─ start.ps1                 # Preflight and console-free launch
│  ├─ setup.ps1                 # Python 3.13 environment setup
│  └─ preflight.py              # Dependency validation
├─ launcher.pyw                 # Windows GUI launcher
├─ main.py                      # Ribbon UI and main workflow
├─ agent.py                     # Headless JSON interface
├─ style_match.py               # Native extraction and raster font matching
├─ ocr_engine.py                # PaddleOCR 2.x/3.x compatibility
├─ ppt_export.py                # Editable PPTX export
├─ settings.example.json        # Safe local configuration example
├─ docs/images/                 # Current interface screenshots
└─ tests/                       # Core automated tests
```

## Development validation

After installing dependencies:

```powershell
.\.venv-launcher\Scripts\python.exe scripts\preflight.py
.\.venv-launcher\Scripts\python.exe -m unittest discover -s tests -v
```

The [Windows regression workflow](.github/workflows/regression.yml) runs the editor, Agent and synthetic tests without model downloads. To repeat the installation, one-click startup, real OCR, batch timing and independent rendering checks, run **PowerOCR regression tests** manually in GitHub Actions. The additional jobs use temporary runners and download dependencies, model weights and LibreOffice.

## Measurements and limits

The test uses one synthetic 960 × 540 pt PDF with 300 horizontal text boxes. Each operation ran once to warm up and five times for the median. Both input and output were in memory on Linux x64, Python 3.12, PyMuPDF 1.26.6 and python-pptx 1.0.2. After timing, the test reopened the presentation and checked the background and the order of all 300 boxes.

| Operation | Before `3f2d3d3` | After `465e261` |
| --- | ---: | ---: |
| Remove native text and produce the background PNG | 500.8 ms | 41.1 ms |
| Native Agent conversion including PPTX serialization | 605.3 ms | 244.9 ms |

These medians apply to this dense page only. They exclude OCR inference, downloads and disk I/O. The fast path requires complete matching text and no links, annotations or form fields. Partial selections still use individual regions. Hardware and document structure affect timing.

[Windows installation and real OCR test](https://github.com/frp769/OCRPDF-TO-PPT/actions/runs/51994439258) built a clean environment from an available Python 3.13 x64 and passed the startup preflight. On a page with one native heading and a picture reading HELLO 2026, auto returned one box. Hybrid returned two using PP-OCRv6 medium on the CPU, preserving the blue bold heading. One sample cannot predict recognition accuracy on other scans.

- Long font names are checked against the PDF resources and common PostScript names are mapped to Office font families. Ambiguous prefixes are left unchanged. Fonts are not embedded. Missing fonts can change glyphs and line spacing. Review rotated or vertical writing, low contrast and complex backgrounds.
- Very large PDF pages are scaled proportionally before rendering, with a longest edge of about 8192 pixels or less. OCR working images also have a width limit. Crop first when fine detail matters.
- Original lettering can show through editable text if the background has not been cleaned. Solid fill can obscure texture. Review the preview before exporting.
- This independent render used LibreOffice Impress. Check final typography in Microsoft PowerPoint on the presentation device.

```powershell
$python = ".\.venv-launcher\Scripts\python.exe"
& $python -m tests.benchmark_native --memory
& $python -m tests.make_demo .\demo-output --editor
& $python -m tests.smoke_hybrid
```

Omit `--memory` to read a temporary PDF instead. Use the same script and environment on both revisions when comparing timings. The demo requires a new output directory. Add `--impress` with LibreOffice on PATH to render the PPTX. The last command runs real inference and may download models.

## Source and license status

This project is based on [Tansuo2021/OCRPDF-TO-PPT](https://github.com/Tansuo2021/OCRPDF-TO-PPT). See [NOTICE.md](NOTICE.md) for attribution and license status.

The upstream repository did not include an explicit license when this repository was prepared. Visibility does not grant a license. Keep this repository private, and do not redistribute the code until permission or license terms are confirmed.

## Acknowledgements

- PaddleOCR / PaddlePaddle
- PySide6 (Qt)
- python-pptx
- PyMuPDF
- IOPaint (optional cleaning backend)
- QtAwesome
