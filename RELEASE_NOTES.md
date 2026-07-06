# 扫描件智能纠偏工具 — 使用说明

解压后直接运行，无需安装 Python 或 Tesseract。

---

## 快速开始

### GUI 模式（推荐）

双击 `扫描件智能纠偏工具.exe`。

界面说明：

| 按钮 | 作用 |
|------|------|
| 选择 PDF | 打开要处理的 PDF 文件 |
| 开始处理 | 自动检测方向错误并旋转修正 |
| 只看报告 | 只生成检测报告，不修改原文件 |
| 手动修正 | 对自动检测结果不满意的页面，手动指定旋转角度 |

### CLI 模式

```bat
:: 自动检测并修正
扫描件智能纠偏工具-cli.exe input.pdf

:: 只生成报告，不修改文件
扫描件智能纠偏工具-cli.exe --dry-run input.pdf

:: 手动指定某些页面的旋转角度
扫描件智能纠偏工具-cli.exe --manual input.pdf 3:90 5:180 9:270

:: 指定输出目录
扫描件智能纠偏工具-cli.exe input.pdf D:\输出目录
```

---

## 输出文件

处理完成后会在原 PDF 旁边生成：

| 文件 | 说明 |
|------|------|
| `原文件名_corrected.pdf` | 修正后的 PDF |
| `原文件名_processing_report.json` | 逐页检测报告（JSON）|
| `原文件名_processing_report.xlsx` | 逐页检测报告（Excel）|

如果同名文件已存在，会自动追加 `_2`、`_3` 等后缀，不会覆盖。

---

## Tesseract 便携版

发布包内的 `tesseract\` 目录已包含完整的 OCR 方向检测引擎，无需安装。

如果运行时提示找不到 Tesseract，请检查 `tesseract\tesseract.exe` 是否存在。

---

## 常见问题

**Q：处理速度慢？**
A：首次运行需要加载 Tesseract 模型，之后会快很多。页面越多耗时越长，属于正常情况。

**Q：某些页面方向检测错误？**
A：点击「手动修正」按钮，在弹出的对话框中指定该页的正确角度（90 / 180 / 270），再重新处理。

**Q：提示"无法打开 PDF 文件"？**
A：确认 PDF 没有损坏，且未被其他程序（如 WPS、浏览器）占用。

**Q：360/Windows Defender 报毒？**
A：PyInstaller 打包的 EXE 偶尔会被误报。可将发布包目录加入杀毒软件白名单，或从源码重新构建。

---

## 许可证

本工具源码基于 Apache License 2.0 开源。

本工具包含 PyMuPDF 组件（AGPL v3）。如果你是商业分发，请参考 PyMuPDF 官方商业许可证。

项目主页：https://github.com/你的用户名/scan-corrector
