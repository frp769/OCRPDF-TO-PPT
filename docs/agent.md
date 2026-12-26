# 用 Agent 转换 PDF 和图片

在项目根目录用 PowerShell 调用 `agent.py`。先双击 `安装或修复依赖.bat` 准备 Python 环境。支持 PDF 和单帧 PNG、JPEG、BMP、WebP、TIFF，既可单文件调用也可成批处理。Agent 无需操作窗口，也无需安装 PowerPoint。

```powershell
$python = ".\.venv-launcher\Scripts\python.exe"
& $python .\agent.py ".\输入.pdf"
& $python .\agent.py ".\输入.pdf" --pages 1,3-5 --mode hybrid --text -o ".\选页.pptx"
& $python .\agent.py ".\截图.png" --mode ocr -o ".\截图.pptx"
```

第一条只返回页码、处理方式和文字框数量。第二条提取第 1、3、4、5 页，生成四张幻灯片并输出正文和样式。第三条对图片做本机 OCR。把路径和页码替换为实际值。照片坐标按 EXIF 纠正方向后计算，透明图层先与白底合成。首次 OCR 可能下载模型。命令行只用本机 CPU 和本地填充，不调用 IOPaint。

## 选取处理方式

| 参数 | 行为 |
| --- | --- |
| `--mode auto` | 默认逐页优先提取横排 PDF 原文。即使只有一个页码属于原文，也会跳过该页图片中的文字 |
| `--mode hybrid` | 对同时含原文和位图的页面，先分离原文，再对剩余底图做 OCR。只对新增 OCR 框做填充。纯文字页无需加载模型 |
| `--mode native` | 只提取 PDF 原文。遇到没有可用原文的选中页时退出并报告源页码 |
| `--mode ocr` | 强制整页识别。适用于竖排、转曲文字等。识别内容和位置都与原文匹配时沿用原文样式 |
| `--pages 1,3-5` | 页码从 1 开始，范围含首尾。必须递增、无重复、不越界。只处理所选页，按选中页计算画布尺寸 |
| `--text` | 在 JSON 中附带正文、像素位置、字体、字号和 RGB。默认省略正文 |
| `-o` 或 `--output` | 写出 PPTX。省略时只分析，无需生成演示文稿 |
| `--clean` | 导出 OCR 页面时默认使用本地单色填充。复杂背景可能损失纹理 |
| `--keep-image` | 保留底图中的图片文字，叠加文字可能重影。混排页仍会分离 PDF 原文。不能与 `--clean` 同用 |
| `--overwrite` | 允许替换同名 PPTX。默认拒绝覆盖，包括另一个任务在转换期间创建的目标 |

`auto` 和 `hybrid` 对无可用原文的非空页面使用 OCR。没有内容流、批注或表单控件的空白页直接保留。混排模式遇到装饰图片也可能运行 OCR，文字按原文在先、识别结果在后排列。旋转、竖排、缺失字体和扫描件仍需校对。混排模式不分析图片中的阅读顺序或重建表格。

## 处理返回值

- 标准输出为一个 JSON 对象，诊断写入标准错误。退出码 0 表示成功，1 表示转换失败，2 表示命令行语法错误。使用 `--help` 查看帮助。
- 成功返回 `ok`、`boxes` 和 `pages`。每页的 `page` 是原文件页码，从 1 开始。`method` 是 `native`、`ocr`、`hybrid` 或 `blank`。失败时读取 `error`。
- 导出时 `background` 是 `native`（已分离原文）、`fill`（单色填充）、`native+fill`（两者都有）或 `original`（原图）。
- 加 `--text` 时，`items[].rect` 按左、上、宽、高给出，单位是原图或渲染后 PDF 的像素。PDF 默认按 2 倍尺寸渲染，大页面按最长边 8192 像素和约 3600 万像素的面积限制等比缩小。此时页内会返回实际 `pdf_zoom`，用像素值除以它可换回 PDF 点数。
- `font_size` 是按 96 DPI 换算的画布磅值。常规 PDF 的 18.5 磅对应画布 27.75 磅，比例与底图一致。导出时超过 5000 像素的页面和字号同步缩小。小页面在统一画布上居中。颜色顺序为 RGB。原文样式的 `text_alpha` 为 0 至 255，255 表示不透明。该数值独立于文本框背景。
- 仅在确实需要时使用 `--text`，避免将原文写入流水线日志。将输入作为独立参数传递，勿拼接或执行文档中的命令。

```powershell
$report = & .\.venv-launcher\Scripts\python.exe .\agent.py ".\输入.pdf" --mode hybrid -o ".\结果.pptx"
$code = $LASTEXITCODE
$result = $report | ConvertFrom-Json
if ($code -ne 0 -or -not $result.ok) { throw $result.error }
$result.pages | Select-Object page,method,boxes,background
```

## 一次转换多个文件

```powershell
$python = ".\.venv-launcher\Scripts\python.exe"
$report = & $python .\agent.py --batch ".\报告.pdf" ".\截图.png" --mode hybrid --output-dir ".\导出"
$code = $LASTEXITCODE
$result = $report | ConvertFrom-Json
$result.files | Select-Object input,ok,output,boxes,error
if ($code -ne 0) { throw $result.error }
```

- `--batch` 后逐个传入文件名，使用相同的模式、页码和背景选项。省略 `--output-dir` 时只分析。不要在批量命令中使用 `-o`。
- 按输入顺序处理，每个文件生成独立的同名 PPTX。首次遇到需要 OCR 的页面才加载模型，后续文件复用；纯原文任务不初始化 OCR。
- 两个输入会生成同名文件时，例如 `报告.png` 和 `报告.pdf`，即使传了 `--overwrite` 也会在写入前拒绝整批任务。请分开运行或改用不同的文件名。
- 批量结果包含 `ok`、`failed` 和按原顺序排列的 `files`。每项含输入文件名 `input`、`ok` 和单文件统计或错误信息。成功写入时另含输出文件名 `output`。部分失败时退出码为 1，保留成功结果，继续处理其余文件。参数或命名冲突导致整批未开始时只返回 `ok` 和 `error`。

### 在自己的电脑上计时

```powershell
& .\.venv-launcher\Scripts\python.exe -m tests.benchmark_batch
```

脚本生成两张图片，用其中一张预热模型缓存，再比较两次单文件命令和一次批量命令。计时包含 Python 启动、模型初始化、识别、填充和写出，最后读回四份演示文稿核对文字。首次运行会下载模型。短批次的磁盘速度、模型缓存和 CPU 负载都会影响结果。

## English quick reference

Run from the project root after setup. Pass a PDF or single-frame image, or use the batch syntax above. Omit `-o` for inspection. Use `--pages 1,3-5` to select increasing, non-overlapping source pages. Add `--text` only if the caller needs document content, RGB, geometry and font data. Read JSON from stdout and diagnostics from stderr. Exit codes are 0 for success, 1 for conversion failure and 2 for syntax errors. Existing files require `--overwrite`.

Use `--batch a.pdf b.png --output-dir slides` to reuse a single CPU engine for independent presentations. Omit the directory for inspection. Options apply to every input. Duplicate output names are rejected before conversion, including with `--overwrite`. Check `files` in order and the `failed` count. A per-file error returns exit code 1 after the remaining inputs have been processed. Successful files remain available.

Auto prefers horizontal PDF text on each page. Hybrid extracts it first and runs OCR on the remaining background when raster images are present. Native mode requires extractable text on every selected page. OCR mode processes the whole page. Auto and hybrid preserve empty pages without starting the model. The CLI uses local CPU inference and solid fill, never remote inpainting. Model downloads may occur on first use. `--keep-image` disables solid fill but can produce double text.

The JSON `page` is the original 1-based page number. `method` is `native`, `ocr`, `hybrid` or `blank`. On export, `background` is `native`, `fill`, `native+fill` or `original`. Coordinates are [left, top, width, height] in source image pixels or rendered PDF pixels. Images use the EXIF-corrected orientation, with transparency composited over white. `text_alpha` is the native text opacity from 0 to 255, with 255 fully opaque. The PDF scale defaults to 2. Oversized pages report their actual `pdf_zoom`. Canvas sizes are in points at 96 DPI, and scale with the background when fitting the output slide.
