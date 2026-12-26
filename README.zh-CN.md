[English](README.md) | 中文

# OCRPDF-TO-PPT · PowerOCR Presentation

把 PDF、照片和截图转换为可编辑的 PowerPoint。Windows 编辑器适合逐页校对，命令行适合交给 Agent 批量处理。每页保留一张背景图，文字是可以单独移动、改字和调色的 PPT 文本框。图表、照片和表格线留在背景中。

**首次安装**　解压后双击 `安装或修复依赖.bat`。安装完成后双击 `一键启动 OCRPDF-TO-PPT.bat`。支持 Windows 10 1809 及以上版本和 Windows 11 x64。

![Windows 编辑器提取 PDF 原文，显示字体、字号、颜色和实际导出底图](docs/images/main-window.png)

## 选择转换方式

| 文件 | 推荐操作 | 校对要点 |
| --- | --- | --- |
| 能选中文字的 PDF | 拖入窗口，点「提取原文」后导出 | 直接读取横排原文的字体、颜色和字号。已编辑、有选区或已有去字结果的页面会跳过 |
| 图片或扫描件 | OCR 本页或框选区域，校对后去字 | 字体来自本机字库匹配，字号和颜色来自估算。检查小字、阴影和复杂底色 |
| 同一页既有原文又有截图 | Agent 选择 `--mode hybrid` | 先分离原文，再识别剩余底图。默认 `auto` 在这类页只提取原文 |

选中文字框后可以输入小数字号、修改 RGB、调整粗体和斜体，或使用格式刷。半透明 PDF 文字会标明不透明度，手动换色后使用不透明的新颜色。**还原样式**会恢复刚提取的字体、字号、颜色和不透明度，保留校对过的文字与位置。状态栏显示当前页文字框数量、预览底图和实际导出底图。切换到原图预览不会清除已有去字结果。

## 看一次实际转换

| 合成 PDF 原稿 | 导出的 PPTX，经 LibreOffice Impress 渲染 |
| --- | --- |
| ![合成图书馆回访数据原稿](docs/images/source.png) | ![可编辑幻灯片的实际渲染](docs/images/export.png) |

这份虚构的图书馆月报生成了 17 个独立文本框。脚本逐框读回正文、字体、字号和 RGB，再检查渲染后的 37 个词是否完整。数字和标题都可修改，柱形图属于底图。[查看演示脚本](tests/make_demo.py) · [查看渲染测试](https://github.com/frp769/OCRPDF-TO-PPT/actions/runs/51994217726)

## 让 Agent 使用

安装完成后，在项目目录用 PowerShell 执行。第一条只检查文件，第二条只导出第 1、3、4、5 页。请按实际页数调整。第三条在同一进程内复用 OCR 模型，分别生成两份 PPTX。

```powershell
$python = ".\.venv-launcher\Scripts\python.exe"
& $python .\agent.py ".\样本.pdf"
& $python .\agent.py ".\样本.pdf" --mode hybrid --pages 1,3-5 -o ".\结果.pptx"
& $python .\agent.py --batch ".\样本.pdf" ".\照片.png" --output-dir ".\导出"
```

标准输出是 JSON，默认省略正文，添加 `--text` 可获取文字和样式。已有文件默认不会被覆盖。首次 OCR 可能下载模型，Agent 使用本地 CPU 与单色填充。[命令、返回值和错误处理](docs/agent.md)

## 当前界面

“视图”选项卡集中管理文本框背景、取色、透明度与 PPT 预览；“设置”选项卡提供 OCR、去字、语言和编辑操作。

<p>
  <img src="docs/images/view-tab.png" alt="视图选项卡" width="49%">
  <img src="docs/images/settings-tab.png" alt="设置选项卡" width="49%">
</p>

### 编辑

- 剪贴板：粘贴文本框或图片。
- 页面：新建空白页、复制页、删除页、上移和下移。

### 开始

- 提取原文可直接转换带文字层的 PDF。
- 导入：图片、PDF、文本框。
- OCR：当前页、全部页面。
- 导出：生成 PPTX。
- 选区：框选 ROI、清除 ROI。
- 去字：智能去字、纯色填充、IOPaint，以及预览和恢复原图。

### 视图

- 控制导出时是否显示文本框背景。
- 设置全局背景色、从图片吸取颜色并调整背景透明度。
- 一键预览当前 PPT 导出效果。

### 设置

- 打开 OCR 设置、重新加载 OCR 引擎和去字设置。
- 切换自动/跟随系统、中文或英文界面。
- 提供撤销、重做、剪切、复制和粘贴操作。

## 系统要求

- Windows 10 1809（内部版本 17763）及以上或 Windows 11，x64。
- Python 3.13，项目自带的安装与启动脚本会检查此版本。
- 首次安装依赖和首次下载 OCR 模型时需要网络连接。
- 建议预留数 GB 磁盘空间供 Python 环境和 OCR 模型使用。

PaddlePaddle 对 Python、CUDA 和显卡驱动的组合有版本要求。默认使用 CPU 即可；如需 GPU，请按照 PaddlePaddle 官方文档安装与本机 CUDA 匹配的版本。

## 快速开始（推荐）

### 1. 获取项目

```powershell
git clone https://github.com/frp769/OCRPDF-TO-PPT.git
cd OCRPDF-TO-PPT
```

也可以从 GitHub 下载 ZIP 后解压。

### 2. 首次安装或修复依赖

双击 `安装或修复依赖.bat`。脚本会自动检查 Python 3.13 x64，优先复制已有的 Python，找不到时下载并验证官方安装程序的签名。它会准备 `.runtime` 和 `.venv-launcher`，安装依赖并验证关键模块。

### 3. 日常一键启动

双击 `一键启动 OCRPDF-TO-PPT.bat`。

启动器会先做依赖预检，再通过 `pythonw.exe` 打开图形界面，因此**不需要在控制台中运行 `python main.py`**。若启动失败，可查看 `logs/launcher.log`，或重新运行“安装或修复依赖”。

首次执行 OCR 时，PaddleOCR/PaddleX 可能下载模型。模型保存在本地缓存目录，不会上传到 GitHub。

## 使用流程

### 1. 导入图片或 PDF

- 点击“导入图片”，或按 `Ctrl+O`。照片按 EXIF 方向显示，透明部分以白底合成，WebP 使用临时 PNG 副本导出。原文件保持不变。
- 点击“导入 PDF”，或按 `Ctrl+Shift+O`。
- PDF 会按页渲染为图片，并显示在左侧缩略图列表中。
- 也可以新建空白页、复制当前页、删除页面或调整页面顺序。

### 2. 提取原文或执行 OCR

文字版 PDF 优先使用“提取原文”。原文页已分离文字和背景，可直接校对或导出。若所有页面都已提取，跳过去字步骤。

- “OCR 本页”：只识别当前页面，快捷键 `Ctrl+Enter`。
- “OCR 全部”：依次识别所有页面，快捷键 `Ctrl+R`。
- 如只需处理局部内容，可先使用“框选选区”拖出 ROI；完成后可“清除选区”恢复整页范围。

### 3. 编辑识别结果

- 单击文本框进行选择；拖动文本框可移动，拖动控制点可缩放。
- 双击文本框可直接修改文字。
- 右侧属性面板可调整文字、字号、颜色、粗体、对齐、背景色和透明度。
- 可为单个文本框设置是否参与去字以及使用哪种去字模式。
- “将样式应用到本页所有文本框”可快速统一当前页格式。
- 支持 `Ctrl+C / Ctrl+X / Ctrl+V` 复制、剪切和粘贴文本框。
- 未选择文本框时，`Ctrl+V` 可粘贴剪贴板图片；`Ctrl+Shift+V` 可直接粘贴图片。

#### 多选与批量删除

1. 按住 `Ctrl`，依次点击需要选择或取消选择的文本框；
2. 所有已选文本框会保持选中状态；
3. 按 `Delete`，或点击右侧面板的“删除选中文本框”，即可一次删除全部已选项；
4. 如有误操作，可按 `Ctrl+Z` 撤销。

### 4. 去除底图文字

去字可以减少“底图原文字 + OCR 文本框”叠加造成的重影。当前版本提供：

- **智能去字**：自动决定优先使用 IOPaint 或纯色填充，适合多数页面。
- **纯色填充**：使用背景色填充文字区域，适合背景颜色较均匀的页面。
- **IOPaint**：调用本机 IOPaint API 进行修复，适合纹理或复杂背景；此功能可选。

每种模式均可处理当前页或全部页面。可通过“去字预览”切换原图与处理后背景，也可以使用“恢复原图”清除当前页的去字结果。

如需 IOPaint，可在本机启动服务，例如：

```powershell
iopaint start --host 127.0.0.1 --port 8080
```

然后在“设置 → 去字设置”中启用并确认 API 地址。默认示例地址为 `http://127.0.0.1:8080/api/v1/inpaint`。

### 5. 预览并导出 PPT

- 按 `F5` 或点击“预览 PPT”查看效果。
- 按 `Ctrl+S` 或点击“导出 PPT”保存 `.pptx`。
- 若页面已有去字背景，导出会优先使用该背景。
- OCR 文本会作为独立文本框导出，仍可在 PowerPoint 中继续修改。

## 快捷键

在程序中按 `F1` 可打开快捷键速查。

| 操作 | 快捷键 |
| --- | --- |
| 导入图片 / 导入 PDF | `Ctrl+O` / `Ctrl+Shift+O` |
| OCR 当前页 / 全部页面 | `Ctrl+Enter` / `Ctrl+R` |
| 智能去字当前页 / 全部页面 | `Ctrl+I` / `Ctrl+Shift+I` |
| 导出 / 预览 PPT | `Ctrl+S` / `F5` |
| 新建 / 复制当前页 | `Ctrl+N` / `Ctrl+D` |
| 页面上移 / 下移 | `Alt+Up` / `Alt+Down` |
| 上一页 / 下一页 | `PageUp` / `PageDown` |
| 多选或取消选择文本框 | `Ctrl+单击` |
| 删除全部已选文本框 | `Delete` |
| 撤销 / 重做 | `Ctrl+Z` / `Ctrl+Y` |
| 粘贴图片 | `Ctrl+Shift+V` |
| 适合窗口 | `Ctrl+0` |
| 放大 / 缩小 | `Ctrl++` / `Ctrl+-` |
| 切换缩略图栏 | `Ctrl+Alt+L` |
| 切换右侧属性栏 | `Ctrl+Alt+R` |
| 快捷键帮助 | `F1` |

画布还支持 `Ctrl+滚轮` 缩放，以及按住滚轮拖动画布。

## 高级：从控制台手动运行

一键启动已经覆盖日常使用。只有在开发或排查问题时，才需要手动运行：

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -U pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

手动环境与一键启动使用的 `.venv-launcher` 相互独立。

## 配置与隐私

- 程序运行配置保存在本地 `settings.json`，上一次有效版本保存在 `settings.json.bak`，主文件损坏时可回读备份。
- `settings.json` 可能包含本机路径或私有服务地址，因此已被 `.gitignore` 排除。
- 可复制 `settings.example.json` 作为安全配置模板；示例只使用 localhost。
- 虚拟环境、日志、模型缓存、AI/去字缓存、生成的 PDF/PPT 和压缩包均不会提交到 Git。
- 发布前仍应检查自己的截图、示例文件和新增配置，避免意外包含个人信息。

## 常见问题

### 双击一键启动后没有出现窗口

1. 查看 `logs/launcher.log`；
2. 双击 `安装或修复依赖.bat`；
3. 确认 `.runtime` 和 `.venv-launcher` 所在目录可以写入，并检查磁盘空间。
4. 若安全软件拦截脚本，请允许项目目录中的 BAT、PowerShell 和 `pythonw.exe`。

### OCR 首次启动较慢

首次 OCR 可能需要下载并初始化模型。请保持网络畅通，并确认模型缓存目录可写。

### PDF 无法导入

重新运行依赖安装脚本，并确认 PyMuPDF 已成功安装。

### GPU 不可用

程序会尝试回退到 CPU。若必须使用 GPU，请检查 PaddlePaddle GPU wheel、CUDA 和显卡驱动是否匹配。

### IOPaint 去字失败

确认 IOPaint 服务已在本机启动，并在“设置 → 去字设置”中检查 API 地址。智能去字与纯色填充不要求启动 IOPaint。

## 项目结构

```text
OCRPDF-TO-PPT/
├─ 一键启动 OCRPDF-TO-PPT.bat   # 日常启动入口
├─ 安装或修复依赖.bat           # 首次安装与环境修复
├─ scripts/
│  ├─ start.ps1                 # 依赖预检与无控制台启动
│  ├─ setup.ps1                 # Python 3.13 环境安装/修复
│  └─ preflight.py              # 启动前依赖检查
├─ launcher.pyw                 # Windows 图形启动器
├─ main.py                      # Ribbon 界面与主工作流
├─ agent.py                     # Agent 命令行入口
├─ style_match.py               # 原文分离与字形匹配
├─ ocr_engine.py                # PaddleOCR 2.x/3.x 兼容封装
├─ ppt_export.py                # 可编辑 PPTX 导出
├─ settings.example.json        # 安全的本地配置示例
├─ docs/images/                 # 当前界面截图
└─ tests/                       # 核心自动化测试
```

## 开发验证

安装依赖后可运行：

```powershell
.\.venv-launcher\Scripts\python.exe scripts\preflight.py
.\.venv-launcher\Scripts\python.exe -m unittest discover -s tests -v
```

[Windows 回归工作流](.github/workflows/regression.yml) 默认测试编辑器、Agent 和合成样本，不下载模型。若要复测安装、BAT 启动、真实 OCR、批处理耗时和独立渲染，可以在 GitHub Actions 手动运行 **PowerOCR regression tests**。额外任务会在临时运行环境下载依赖、模型和 LibreOffice。

## 实测与限制

在 Linux x64、Python 3.12、PyMuPDF 1.26.6 和 python-pptx 1.0.2 上，合成一页 960 × 540 点的 PDF，排入 300 个横排文字框。每项先预热一次，再测五次取中位数。输入、输出均在内存中，计时后重新打开 PPTX 校验背景和 300 个文字框的顺序。

| 操作 | 修改前 `3f2d3d3` | 修改后 `465e261` |
| --- | ---: | ---: |
| 分离原文并生成背景 PNG | 500.8 ms | 41.1 ms |
| Agent 原文转换，含 PPTX 序列化 | 605.3 ms | 244.9 ms |

这组数据只适用于所测的密集文字页，不包含 OCR 推理、模型下载或磁盘 I/O。优化只在完整提取并核对全部字符、没有链接、批注或表单的页面启用。部分提取仍按区域去字。不同设备、文档和渲染器会有差异。

[Windows 安装和真实 OCR 测试](https://github.com/frp769/OCRPDF-TO-PPT/actions/runs/51994439258) 在干净工作区用现有的 Python 3.13 x64 建立环境，通过启动预检。合成页有一个可选标题和一张含有 HELLO 2026 的图片。默认模式返回 1 个框，混排模式通过 PP-OCRv6 medium CPU 返回 2 个框，并保留蓝色粗体标题。这一页不能代表任意扫描件的识别准确率。

- 提取时会核对长字体名和 PDF 字体资源，把常见 PostScript 名称映射为 Office 字体族。存在多个匹配项时保留提取结果。字体没有嵌入演示文稿。缺字库时 PowerPoint 会替代字体，字形和行距可能变化。旋转、竖排、低对比度和复杂底色需要复核。
- 超大 PDF 页面会等比降低渲染分辨率，最长边不超过约 8192 像素。超宽截图也会限制 OCR 工作图尺寸。细节不足时建议先裁切再识别。
- 仅有原图而没有去字底图时，原字与新文字框可能重叠。单色填充可能遮盖背景细节，建议先检查预览。
- 这轮独立渲染使用 LibreOffice Impress。Windows 上的 Microsoft PowerPoint 排版仍建议使用实际演示设备复核。

```powershell
$python = ".\.venv-launcher\Scripts\python.exe"
& $python -m tests.benchmark_native --memory
& $python -m tests.make_demo .\demo-output --editor
& $python -m tests.smoke_hybrid
```

省略 `--memory` 时基准脚本会改从临时文件读取 PDF。比较历史版本时请在两边使用相同脚本和运行环境。演示输出目录必须尚不存在。若 PATH 中已有 LibreOffice，可加 `--impress` 渲染 PPTX。最后一条会使用真实模型，首次运行可能下载模型。

## 来源与许可状态

本项目基于 [Tansuo2021/OCRPDF-TO-PPT](https://github.com/Tansuo2021/OCRPDF-TO-PPT)。来源说明和许可状态见 [NOTICE.md](NOTICE.md)。

最初准备本仓库时，上游没有提供明确的许可证。仓库的可见性不代表授予开源许可。在获得许可或确认许可证条款前，请勿公开仓库或重新分发代码。

## 致谢

- PaddleOCR / PaddlePaddle
- PySide6（Qt）
- python-pptx
- PyMuPDF
- IOPaint（可选去字后端）
- QtAwesome
