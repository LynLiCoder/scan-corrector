# 扫描件智能纠偏工具 - Code Wiki

## 目录

1. [项目概述](#1-项目概述)
2. [架构设计](#2-架构设计)
   2.1 [整体架构](#21-整体架构)
   2.2 [模块职责](#22-模块职责)
   2.3 [依赖关系](#23-依赖关系)
3. [核心模块详解](#3-核心模块详解)
   3.1 [core/__init__.py](#31-coreinitpy)
   3.2 [core/orientation.py](#32-coreorientationpy)
   3.3 [core/pdf_handler.py](#33-corepdf_handlerpy)
   3.4 [core/rotator.py](#34-corerotatorpy)
4. [入口模块](#4-入口模块)
   4.1 [cli.py](#41-clipy)
   4.2 [main.py](#42-mainpy)
5. [GUI模块](#5-gui模块)
   5.1 [gui/main_window.py](#51-guimain_windowpy)
6. [工具模块](#6-工具模块)
   6.1 [utils/__init__.py](#61-utilsinitpy)
7. [运行方式](#7-运行方式)
8. [检测方法说明](#8-检测方法说明)
9. [决策树流程](#9-决策树流程)

---

## 1. 项目概述

**扫描件智能纠偏工具**是一个自动检测PDF中方向错误（颠倒/旋转）页面的工具，支持一键批量旋转修正。

### 核心特性

| 特性 | 说明 |
|------|------|
| **智能方向检测** | 6种检测方法融合决策 |
| **批量处理** | 一键修正整个PDF，多线程并行检测 |
| **横竖版混排** | 智能识别横版、竖版页面 |
| **手动修正** | 自动检测遗漏时可手动指定页面旋转角度 |
| **处理报告** | 生成JSON + Excel双格式详细报告 |
| **100%本地** | 所有处理在本地完成，零数据上传 |

### 版本信息

- 当前版本：`v1.7.8`
- 支持Python：3.10+

---

## 2. 架构设计

### 2.1 整体架构

```
┌─────────────────────────────────────────────────────────────────┐
│                      用户交互层                                │
│  ┌─────────────────────┐  ┌─────────────────────────────────┐ │
│  │      GUI (Tkinter)  │  │        CLI                      │ │
│  │   gui/main_window.py│  │         cli.py                  │ │
│  └─────────┬───────────┘  └──────────────────┬──────────────┘ │
└────────────┼─────────────────────────────────┼─────────────────┘
             │                                 │
             ▼                                 ▼
┌─────────────────────────────────────────────────────────────────┐
│                      业务逻辑层                                │
│                  core/rotator.py                              │
│              (批处理调度器)                                     │
│         ┌───────────┴───────────┐                             │
│         ▼                       ▼                             │
│   ┌─────────────┐       ┌───────────────────┐                 │
│   │pdf_handler  │       │ orientation       │                 │
│   │ (PDF读写)   │       │ (方向检测核心)     │                 │
│   └──────┬──────┘       └─────────┬─────────┘                 │
└──────────┼────────────────────────┼────────────────────────────┘
           │                        │
           ▼                        ▼
┌─────────────────────────────────────────────────────────────────┐
│                      依赖层                                    │
│  PyMuPDF  pytesseract  OpenCV  NumPy  Pillow  openpyxl         │
└─────────────────────────────────────────────────────────────────┘
```

### 2.2 模块职责

| 模块 | 文件路径 | 职责 |
|------|----------|------|
| **core** | `core/__init__.py` | 模块初始化，自动配置Tesseract路径 |
| **OrientationDetector** | `core/orientation.py` | 方向检测核心，6种检测方法融合决策树 |
| **PDFHandler** | `core/pdf_handler.py` | PDF文件读写封装，基于PyMuPDF |
| **PDFRotator** | `core/rotator.py` | 批处理调度器，并行处理、报告生成 |
| **MainWindow** | `gui/main_window.py` | Tkinter图形界面 |
| **CLI** | `cli.py` | 命令行接口，支持自动/手动/只读三种模式 |
| **Utils** | `utils/__init__.py` | 辅助工具函数 |

### 2.3 依赖关系

| 依赖 | 版本要求 | 用途 |
|------|----------|------|
| PyMuPDF | >=1.27.0 | PDF渲染与/Rotate元数据写入 |
| pytesseract | >=0.3.10 | OSD方向检测接口 |
| Tesseract OCR | 5.x | 底层OSD引擎（需osd.traineddata） |
| opencv-python | >=4.12.0 | 图像处理+霍夫变换 |
| numpy | >=1.24.0 | 投影分析+数学计算 |
| Pillow | >=11.3.0 | 图像格式桥接 |
| openpyxl | >=3.1.2 | Excel报告生成 |

---

## 3. 核心模块详解

### 3.1 core/__init__.py

**功能**：模块初始化，自动定位Tesseract可执行文件

**关键逻辑**：

```python
def _setup_tesseract():
    """
    自动定位tesseract可执行文件。
    
    查找顺序：
      1. 便携发布包：exe同级目录下的tesseract/tesseract.exe
      2. 源码运行：系统PATH中的tesseract
    """
```

**导出接口**：

| 导出项 | 类型 | 说明 |
|--------|------|------|
| `__version__` | str | 版本号 "1.7.8" |
| `PDFHandler` | class | PDF处理类 |
| `OrientationDetector` | class | 方向检测类 |
| `PDFRotator` | class | 批处理调度器 |

---

### 3.2 core/orientation.py

**功能**：方向检测核心模块，提供6种检测方法的融合决策树

#### 3.2.1 核心类：OrientationDetector

**主要方法**：

| 方法名 | 功能说明 |
|--------|----------|
| `detect_orientation(image)` | **主入口**：综合多种方法检测页面方向 |
| `detect_orientation_tesseract(image)` | Tesseract OSD多预处理变体尝试 |
| `detect_orientation_probe(image)` | 四向试探法（5预处理×4方向=20次OSD） |
| `detect_orientation_hough(image)` | 霍夫变换检测主线条方向 |
| `_detect_by_text_density(image)` | 文字密度比对法（独立于OCR） |
| `_detect_orientation_regional(image)` | 区域OSD（裁剪正文区） |
| `_multi_region_osd(image)` | 多区域放大重检（5个区域） |

#### 3.2.2 检测方法详解

##### 方法1：Tesseract OSD（多变体）

```python
def detect_orientation_tesseract(self, image):
    """
    8种预处理变体尝试OSD：
    - original: 原图
    - blurred: 轻度高斯模糊(3x3)
    - blurred2: 中度模糊(5x5)
    - sharpened: 锐化
    - binary: 自适应二值化
    - otsu: Otsu二值化
    - scaled_up: 放大1.5x
    - scaled_down: 缩小0.7x
    
    投票机制：>=3变体一致→+15分；>=2变体一致→+5分
    优化：共识提前退出（3+变体一致>20%即确认）
    """
```

##### 方法2：霍夫变换

```python
def detect_orientation_hough(self, image):
    """
    改进点：
    1. 切掉5%边缘，消除扫描件边界假直线干扰
    2. 4个阈值叠加(50/80/110/150)捕获不同强度直线
    3. 角度分区(15°bins)判断主方向
    
    局限性：无法区分0°与180°，90°与270°
    返回：0 / 90 / None
    """
```

##### 方法3：四向试探法

```python
def detect_orientation_probe(self, image):
    """
    主动把图像旋转到4个方向，让Tesseract判断"这是否是正的"
    优化：使用5个预处理变体做探针
    返回：{angle, confidence, method}或None
    """
```

##### 方法4：文字密度比对

```python
def _detect_by_text_density(self, image):
    """
    原理：正确方向下文字行间距明显、投影标准差最大
    局限性：无法区分0°与180°
    置信度上限：50%
    """
```

##### 方法5：区域OSD

```python
def _detect_orientation_regional(self, image):
    """
    裁剪正文区域（去掉上下各12%边距）单独做OSD
    避免页眉横线、页码、表格等干扰
    """
```

##### 方法6：多区域放大重检

```python
def _multi_region_osd(self, image):
    """
    裁剪5个区域（4角+中心），各自放大2倍后跑OSD
    用于180°检测的最后兜底
    """
```

---

### 3.3 core/pdf_handler.py

**功能**：PDF文件读写封装，基于PyMuPDF

#### 核心类：PDFHandler

**方法列表**：

| 方法名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `open_pdf(file_path)` | 打开PDF文件 | `file_path`: str | `doc`对象或None |
| `get_page_count(doc)` | 获取页数 | `doc`: PDF文档对象 | int |
| `get_page_dimensions(doc, page_num)` | 获取页面尺寸 | `page_num`: int(0-based) | (width, height) |
| `page_to_image(doc, page_num, dpi=300)` | 渲染页面为图像 | `dpi`: 渲染分辨率 | PIL Image或None |
| `rotate_page(doc, page_num, angle)` | 旋转页面 | `angle`: 0/90/180/270 | bool |
| `save_pdf(doc, output_path)` | 保存PDF | `output_path`: str | bool |
| `close_pdf(doc)` | 关闭文档 | - | None |

**关键修复**：

1. **DPI提升**：从150提升至300，Tesseract官方推荐OSD至少使用300 DPI
2. **直接设置旋转**：修复`page.set_rotation(angle)`而非叠加，避免出厂旋转标记干扰
3. **元数据完整写入**：使用`garbage=4, deflate=True`确保/Rotate字段被正确写入

---

### 3.4 core/rotator.py

**功能**：PDF批处理调度器，负责并行检测、旋转执行、报告生成

#### 核心类：PDFRotator

**主要方法**：

| 方法名 | 功能 |
|--------|------|
| `process_file()` | 自动检测+修正（主入口） |
| `analyze_file()` | 只读分析（不修改文件） |
| `process_file_manual()` | 手动指定页面旋转 |
| `process_files()` | 批量处理多个文件 |
| `generate_report_json()` | 生成JSON报告 |
| `generate_report_excel()` | 生成Excel报告 |

#### 并行处理流程

```
┌──────────────────────────────────────────────────────────────┐
│                    _process_parallel                         │
├──────────────────────────────────────────────────────────────┤
│  阶段1: 提取所有页面图像（串行，快）                          │
│  └── images = [(page_num, image), ...]                      │
│                                                              │
│  阶段2: 并行方向检测（多线程）                                │
│  ├── ThreadPoolExecutor(max_workers)                        │
│  ├── as_completed + timeout(120s)                          │
│  └── 重排序缓冲 → 确保回调按页码顺序触发                     │
│                                                              │
│  阶段3: 应用旋转（串行，修改PDF元数据）                       │
│  └── page.set_rotation(angle)                               │
│                                                              │
│  阶段4: 保存PDF                                              │
│  └── doc.save(output_path, garbage=4, deflate=True)          │
└──────────────────────────────────────────────────────────────┘
```

#### 报告格式

**JSON报告结构**：

```python
{
    "generated_at": "2024-01-01T12:00:00",
    "total_files": 1,
    "success_count": 1,
    "failed_count": 0,
    "total_pages": 10,
    "total_corrected": 2,
    "results": [{
        "success": true,
        "input_path": "input.pdf",
        "output_path": "input_corrected.pdf",
        "total_pages": 10,
        "corrected_pages": 2,
        "rotated_pages": [3, 7],
        "details": [{
            "page": 3,
            "detected_angle": 90,
            "correction_angle": 90,
            "confidence": 85.5,
            "method": "tesseract_high"
        }, ...]
    }]
}
```

---

## 4. 入口模块

### 4.1 cli.py

**功能**：命令行接口，支持三种调用模式

**使用方式**：

```bash
# 自动模式：检测并修正
python cli.py input.pdf [output_dir]

# 手动模式：指定页面旋转
python cli.py --manual input.pdf 9:90 20:180

# 只读模式：打印报告不修改
python cli.py --dry-run input.pdf
```

**命令参数解析**：

| 参数 | 模式 | 说明 |
|------|------|------|
| `--manual` | 手动模式 | 强制指定页面旋转角度 |
| `--dry-run` | 只读模式 | 仅分析不修改文件 |
| `--help/-h` | 帮助 | 显示用法说明 |

---

### 4.2 main.py

**功能**：GUI入口，启动Tkinter主窗口

```python
def main():
    root = tk.Tk()
    root.title(f"扫描件智能纠偏工具 v{__version__}")
    app = MainWindow(root)
    root.mainloop()
```

---

## 5. GUI模块

### 5.1 gui/main_window.py

**功能**：Tkinter图形界面，提供完整的交互体验

#### 界面布局

```
┌──────────────────────────────────────────────────────────────────┐
│                    标题栏                                        │
│         扫描件智能纠偏工具 v1.7.8                                 │
│         自动检测PDF页面方向并旋转...                              │
├──────────────────────────────────────────────────────────────────┤
│  [选择文件…] [选择文件夹…]            [清空列表]                  │
├──────────────────────────────────────────────────────────────────┤
│  ┌─────────────────────────────────────────────────────────┐    │
│  │ 文件名        │ 状态   │ 页数 │ 已修正                  │    │
│  ├───────────────┼────────┼──────┼────────────────────────┤    │
│  │ 合同.pdf      │ 待处理 │  -   │ 0                      │    │
│  └─────────────────────────────────────────────────────────┘    │
├──────────────────────────────────────────────────────────────────┤
│  [🚀 自动检测并修正] [🔍 仅查看报告]      [✏️ 手动修正]          │
├──────────────────────────────────────────────────────────────────┤
│  进度: 正在处理... (50%)                                         │
│  ████████████████████████████████████████░░░░░░░░░░░░░░░░       │
├──────────────────────────────────────────────────────────────────┤
│  当前文件：合同.pdf (共10页，修正2页)                            │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │ 置信度阈值：0.3% | 旋转规则：detected_angle即为/Rotate值   │    │
│  ├─────────────────────────────────────────────────────────┤    │
│  │ 第  1页 OK 方向正确              置信度 85.50% ...      │    │
│  │ 第  3页 ✅ 已旋转90°             置信度 72.30% ...      │    │
│  │ 第  7页 ⚠ 检测180°已跳过         置信度 0.25% ...       │    │
│  └─────────────────────────────────────────────────────────┘    │
└──────────────────────────────────────────────────────────────────┘
```

#### 核心方法

| 方法名 | 功能 |
|--------|------|
| `select_files()` | 选择PDF文件 |
| `select_folder()` | 选择文件夹批量导入 |
| `start_processing()` | 启动自动检测修正 |
| `start_analysis()` | 启动只读分析 |
| `open_manual_dialog()` | 打开手动修正对话框 |
| `_on_progress()` | 进度回调（线程安全） |
| `_render_details_for_file()` | 渲染页面详情 |

---

## 6. 工具模块

### 6.1 utils/__init__.py

**功能**：辅助工具函数

| 函数名 | 功能 | 参数 | 返回值 |
|--------|------|------|--------|
| `get_output_directory(input_path)` | 获取输出目录 | `input_path`: str | str |
| `ensure_directory_exists(path)` | 确保目录存在 | `path`: str | bool |

---

## 7. 运行方式

### 7.1 安装依赖

```bash
# 从源码安装
pip install .

# 开发模式安装（含测试依赖）
pip install -e ".[dev]"
```

### 7.2 系统依赖

**Tesseract OCR安装**：

| 系统 | 命令 |
|------|------|
| Windows | 下载安装 [UB-Mannheim/tesseract](https://github.com/UB-Mannheim/tesseract/wiki)，勾选OSD数据 |
| macOS | `brew install tesseract` |
| Linux | `sudo apt-get install tesseract-ocr` |

### 7.3 启动方式

**GUI模式**：

```bash
python main.py
```

**CLI模式**：

```bash
# 自动检测修正
python cli.py input.pdf

# 查看报告（不修改）
python cli.py --dry-run input.pdf

# 手动指定旋转
python cli.py --manual input.pdf 9:90 20:180
```

### 7.4 打包为EXE

```bash
# 第1步：获取Tesseract便携文件
setup_tesseract_portable.bat

# 第2步：打包
build_exe.bat
```

---

## 8. 检测方法说明

| 方法标识 | 含义 | 置信度特点 |
|----------|------|------------|
| `tesseract_high` | Tesseract高置信度(>=20%)直接信任 | 高 |
| `tess_hough_0/90` | Tesseract + 霍夫变换一致 | +25分 |
| `tess_verified_probe` | Tesseract + 探针交叉验证通过 | 中-高 |
| `tess_density_90` | Tesseract + 密度法均判断竖版 | 中 |
| `probe_rotation` | 四向试探明确指向非零角度 | 中 |
| `density_hough_regional_0` | 密度+霍夫+区域OSD三重一致横版 | 高 |
| `regional_over_density` | 区域OSD竖版覆盖密度横版 | 中 |
| `hough_90_fallback` | 仅霍夫检测到竖版+页面窄高 | 低 |
| `tess_scaled_180` | 放大2倍后确认180度 | 中 |
| `multi_region_*` | 多区域放大重检确认180度 | 低-中 |

---

## 9. 决策树流程

```
detect_orientation(image)
    │
    ├─ 快速路径：Tesseract高置信度非零(>=20%) → 直接返回
    │
    ├─ 惰性计算Hough变换
    │
    ├─ 情况A: Tesseract置信度>=3%
    │   ├─ A1: Tesseract与Hough一致 → 直接接受(+25分)
    │   ├─ A2: Tesseract非零(5-20%) → 强制探针交叉验证
    │   │   ├─ 90°/270°: 密度法+Hough+区域OSD三重验证
    │   │   ├─ 180°: 极度保守（探针+放大+多区域）
    │   │   └─ 其他: Hough/探针辅助判断
    │   ├─ A3: Tesseract说0°且>=5% → 信任
    │   └─ A4: Tesseract非零(3-5%) → 霍夫/试探验证
    │
    ├─ 情况B: Tesseract低置信度或失败
    │   ├─ B1: 试探法给出非零结论 → 使用探针结果
    │   ├─ B2: Hough明确90°+页面非横版 → hough_90_fallback
    │   ├─ B3: 试探法确认0° → probe_confirmed_0
    │   └─ B4: 微弱Tesseract信号 → tesseract_weak
    │
    └─ 情况C: 所有方法失败 → 返回0°（宁可不转，不错转）
```

### 优化特性

| 版本 | 优化内容 |
|------|----------|
| v1.7.5 | 低置信度时自动放大2倍重检；高置信度提前退出 |
| v1.7.6 | 多区域放大重检（5个区域）兜底180°检测 |
| v1.7.7 | 共识提前退出（3+变体一致>20%即确认）；惰性Hough计算 |

---

## 附录：项目文件结构

```
scan-corrector/
├── main.py                 # GUI入口
├── cli.py                  # CLI入口
├── requirements.txt        # 依赖列表
├── core/
│   ├── __init__.py         # 模块初始化
│   ├── orientation.py      # 方向检测核心
│   ├── pdf_handler.py      # PDF处理封装
│   └── rotator.py          # 批处理调度器
├── gui/
│   ├── __init__.py
│   └── main_window.py      # Tkinter主窗口
├── utils/
│   └── __init__.py         # 辅助函数
├── tests/
│   ├── __init__.py
│   └── test_core.py        # 基础测试套件
└── build_exe.bat           # PyInstaller打包脚本
```
