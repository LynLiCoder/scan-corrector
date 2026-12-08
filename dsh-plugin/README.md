# @lynli/dsh-tool-scan-corrector

> DSH (DeepSeek Harness) 工具插件 —— **扫描件智能纠偏**
>
> 6 种检测方法融合决策（Tesseract OSD + 霍夫变换 + 四向试探 + 文字密度 + 区域 OSD + 多区域放大重检），自动检测并修正 PDF 页面方向（0°/90°/180°/270°）。**100% 本地处理，零数据上传**，生成可解释的 JSON 修正报告。

---

## ✨ 功能特性

| 特性 | 说明 |
|------|------|
| 🤖 **智能方向检测** | 6 种方法 + 决策树融合，横竖版混排逐页独立判定 |
| ⚡ **批量处理** | 多线程并行检测，一键修正整个 PDF |
| 🔍 **只读报告** | `dry-run` 模式先看检测结果再决定是否修正 |
| 🎯 **手动兜底** | `manual` 模式强制指定页码旋转角度，解决疑难页 |
| 📊 **可解释报告** | JSON 报告含每页检测方法、置信度、修正角度 |
| 🔒 **纯本地** | 无需联网，文件不离开电脑，适合隐私敏感文件（合同/审计/档案） |

---

## 📦 安装

> ⚠️ **请使用 npm 包名安装，不要用 `github:` 路径。** 本仓库根目录没有 `package.json`（插件清单位于 `dsh-plugin/` 子目录），`dsh plugin add github:LynLiCoder/scan-corrector` 会直接失败；即便装上也需额外授权才能执行构建。

### 第 1 步：安装 DSH 插件（本包）

`dsh plugin add` 会把包装进 profile，并因本包已声明 `dsh.bundle` 自动激活对应配置层——安装即挂载，无需再手改 profile：

```bash
# 方式 A：从 npm 安装（推荐）
dsh plugin --profile web add @lynli/dsh-tool-scan-corrector

# 方式 B：本地开发调试（在 dsh-plugin 目录下先构建，再以 link: 装入 profile）
cd dsh-plugin
npm install
npm run build
dsh plugin --profile web add link:$PWD
```

### 第 2 步：安装 Python 引擎（scan-corrector 本体）

插件是「DSH 胶水层」，实际的 PDF 方向检测由 Python 引擎完成，需要单独安装：

```bash
# 方式 A：从 PyPI 安装（推荐）
pip install scan-corrector

# 方式 B：从本地源码安装（如果在开发）
cd /path/to/scan-corrector   # 即本项目根目录
pip install .
```

> 安装成功后，在终端执行 `scan-corrector --help` 能看到帮助信息即 OK。
>
> 若找不到命令（如 venv 环境），可设置环境变量显式指定：
> ```bash
> export SCAN_CORRECTOR_CLI="/your/venv/bin/scan-corrector"
> ```

---

## 🔌 挂载到 DSH

用上面第 1 步的命令装好后，验证配置层已生效：

```bash
dsh --profile web --dump-config   # 配置树中应出现 tool-scan-corrector
```

> **升级提示**：如果你之前按旧文档手动在 profile 的 `cordis.patch.yml` 里写过 `tool-scan-corrector` 这一行，请删除——它现在由 bundle 自动挂载，重复声明会撞同一个 `id`。

重启 DSH 后，在工具面板里能看到「扫描件智能纠偏 📄🔧」即挂载成功。

---

## 🎯 使用方式（Agent 自然语言调用示例）

挂载后，你只需对 Agent 说人话即可，不需要记命令：

| 你说的话 | Agent 调用模式 |
|---------|---------------|
| 「帮我把这份审计底稿的 PDF 扶正」 | `auto` 自动模式 |
| 「先看看这份合同有多少页方向有问题，别改文件」 | `dry-run` 只读报告 |
| 「第 3 页和第 12 页还是倒的，强制转一下，3 页转 90 度，12 页转 180 度」 | `manual` 手动模式 |
| 「这个发票 PDF 打印出来是歪的」 | `auto` 自动模式 |

---

## ⚙️ 工具参数（高级 / 手动调用）

| 字段 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `input_path` | string | ✅ | - | 要处理的 PDF 文件**绝对路径** |
| `output_dir` | string | ❌ | 输入同级目录 | 输出目录 |
| `mode` | `'auto' \| 'dry-run' \| 'manual'` | ❌ | `'auto'` | 运行模式 |
| `manual_pages` | string[] | manual 模式 ✅ | - | 页码:角度数组，如 `["3:90","5:180"]`，角度仅 0/90/180/270 |
| `confidence_threshold` | number (0~1) | ❌ | `0.5` | 置信度阈值，低于此值不自动旋转 |
| `timeout_ms` | integer | ❌ | `300000` (5 min) | 单次执行超时（毫秒） |

### 返回结构（成功）

```json
{
  "success": true,
  "input_path": "/data/合同.pdf",
  "output_path": "/data/合同_fixed.pdf",
  "total_pages": 30,
  "corrected_pages": 4,
  "mode": "auto",
  "report_path": "/data/processing_report.json",
  "summary": "[自动修正] 合同.pdf | 共 30 页 | 修正 4 页 | 报告: processing_report.json",
  "details": [
    {"page": 3, "detected_angle": 90, "correction_angle": 90, "confidence": 92, "method": "tess_hough_0"},
    {"page": 12, "detected_angle": 180, "correction_angle": 180, "confidence": 88, "method": "probe_rotation"}
  ]
}
```

---

## 🏗️ 开发

```bash
cd dsh-plugin
npm install
npm run build     # 编译 TS → dist/
npm run watch     # 监听模式（开发时）
npm run link:local   # 链接到全局 node_modules；dsh 为全局安装时可被 profile 直接引用，否则改用 dsh plugin add link:<本目录绝对路径>
```

项目结构：

```
dsh-plugin/
├── package.json
├── tsconfig.json
├── cordis.patch.yml           # DSH bundle 挂载层（package.json 的 dsh.bundle 指向此文件）
├── cordis.patch.yml.example   # 挂载配置示例与进阶说明
├── README.md
└── src/
    ├── index.ts       # Cordis 插件入口：向 ToolRegistry 注册工具
    ├── runner.ts      # CLI 调用封装：探测位置 → 组装 argv → 子进程执行 → 解析 stdout
    └── types.ts       # 类型定义
```

---

## ⚠️ 已知限制（与 scan-corrector 本体一致）

1. 只支持 `.pdf` 文件
2. 只支持 90° 整数倍旋转（0/90/180/270），不支持任意小角度
3. 180° 倒置检测策略保守，漏检时请用 `manual` 模式强制旋转
4. 纯图片/无文字页检测置信度极低，建议人工确认

---

## 📄 License

本 DSH 插件层使用 **Apache-2.0** 协议（与 scan-corrector 本体一致）。

依赖说明：PyMuPDF 为 AGPL v3 / 商业双许可证，闭源再分发时请遵守其许可证要求或购买商业许可。
