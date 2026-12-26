# 用 Agent 转换 PDF 和图片

在项目根目录用 PowerShell 运行。先用原来的启动器确认依赖已安装。Agent 无需操作窗口，原文件保留在原处。

```powershell
$python = ".\.venv-launcher\Scripts\python.exe"
& $python .\agent.py ".\输入.pdf"
& $python .\agent.py ".\输入.pdf" --text -o ".\结果.pptx"
& $python .\agent.py ".\截图.png" --mode ocr -o ".\截图.pptx"
```

第一条只分析页数、处理方式和文字框数量。第二条还会输出每个文字框的正文、位置和样式。第三条在本机执行图片 OCR。把路径替换为实际文件。首次执行 OCR 可能需要下载模型，命令行不调用远程去字服务。

| 参数 | 用途 |
| --- | --- |
| `--mode auto` | 默认逐页选取处理方式。能提取横排 PDF 文字时用原文，其余页面使用 OCR |
| `--mode native` | 只提取原文。遇到扫描页、空白页或不支持的版式时退出并报告页码 |
| `--mode ocr` | 强制识别整页，适合图文混排且需要识别图片中文字的页面 |
| `--text` | 在 JSON 中附带正文和样式。默认省略正文 |
| `-o` 或 `--output` | 写出 PPTX。省略此项时只分析 |
| `--clean` | 导出 OCR 页面时默认使用本地单色填充。复杂图片可能损失局部纹理 |
| `--keep-image` | 保留 OCR 页面原图，叠加文字可能出现重影。不能与 `--clean` 同用 |
| `--overwrite` | 允许替换目标 PPTX。默认遇到同名文件会退出 |

## 处理返回值

- 标准输出为一个 JSON 对象，诊断信息写入标准错误。退出码 0 表示成功，1 表示处理失败，2 表示参数错误。帮助信息使用 `--help`。
- 成功返回 `ok`、`boxes` 和 `pages`。每页的 `page` 从 1 开始，`method` 是 `native` 或 `ocr`。输出时 `background` 表示使用原文分离、单色填充或原图。失败时读取 `error`。
- `rect` 按左、上、宽、高给出，单位是原图像素。PDF 按两倍尺寸渲染。画布按 96 DPI 换算磅值，PDF 中的 18.5 磅在这一比例下为 27.75 磅。超出 PPT 的页面尺寸限制时，实际导出字号随页面等比缩放。颜色为 RGB。
- PDF 原文模式只分离可识别的横排文字，保留图形背景。扫描件的字体和字号来自估算，缺失字体可能被系统替换。自动模式遇到同一页的原文和图片混排时只提取原文。需要识别图片内文字时用 `--mode ocr`。
- 支持 PDF 及单帧 PNG、JPEG、BMP、WebP、TIFF。每次处理一个输入文件。批量任务请逐文件调用，为每个结果指定唯一文件名，并检查退出码。

## PowerShell 示例

```powershell
$report = & .\.venv-launcher\Scripts\python.exe .\agent.py ".\输入.pdf" --text
$code = $LASTEXITCODE
$result = $report | ConvertFrom-Json
if ($code -ne 0 -or -not $result.ok) { throw $result.error }
$result.pages | Select-Object page,method,boxes
```

## English quick reference

Run the examples from the project root using the bundled interpreter. Use one PDF or single-frame image per call. Omit `-o` for inspection. Add `--text` to include text, RGB, geometry and font data. Read JSON from stdout and diagnostics from stderr. Exit codes are 0 for success, 1 for conversion failure and 2 for invalid arguments. Existing files require `--overwrite`.

Auto mode prefers horizontal PDF text on each page. Use `--mode ocr` to include raster text on mixed pages. Native extraction removes source lettering from a temporary page copy. OCR exports use local solid fill by default. Use `--keep-image` to retain the source background. The CLI never requests remote inpainting. The first OCR run may download models.
