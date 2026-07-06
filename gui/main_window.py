"""
扫描件智能纠偏工具 v1.7.8 — 现代化 UI

设计参考：Adobe Acrobat Pro / ABBYY FineReader / ScanTailor Advanced
主题引擎：sv_ttk (Sun Valley — Windows 11 原生风格)

改进要点：
  - sv_ttk Windows 11 主题
  - 双栏布局：文件管理 + 处理进度
  - Treeview 状态颜色编码
  - 移除 Emoji，使用 CSS-like SVG 图标
  - 紧凑布局间距
  - 阶段式进度指示
  - 可视化手动修正对话框（从 manual_dialogs 导入）
"""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
import os
import threading
import logging
from core.rotator import PDFRotator
from core import __version__
from gui.manual_dialogs import VisualManualCorrectionDialog

logger = logging.getLogger(__name__)

# ─── 主题配置 ────────────────────────────────────────────
class ThemeConfig:
    """集中管理所有颜色，方便未来切换深色模式。"""
    # 主色
    PRIMARY = "#0078D4"
    PRIMARY_LIGHT = "#DEECF9"
    PRIMARY_DARK = "#005A9E"
    # 背景与面板
    BG = "#F3F3F3"
    SURFACE = "#FFFFFF"
    SURFACE_ELEVATED = "#FAFAFA"
    # 文字
    TEXT_PRIMARY = "#1B1B1F"
    TEXT_SECONDARY = "#605E5C"
    TEXT_MUTED = "#A19F9D"
    # 边框
    BORDER = "#EDEBE9"
    BORDER_STRONG = "#D2D2D2"
    # 状态色
    SUCCESS = "#107C10"
    SUCCESS_LIGHT = "#DFF6DD"
    WARNING = "#FFB900"
    WARNING_LIGHT = "#FFF4CE"
    ERROR = "#E81123"
    ERROR_LIGHT = "#FDE7E9"
    # 字体
    FONT_FAMILY = "Segoe UI"
    FONT_MONO = "Cascadia Code"

THEME = ThemeConfig()


def apply_theme(root):
    """应用 sv_ttk 主题。如果 sv_ttk 不可用则回退到系统默认。"""
    try:
        import sv_ttk
        sv_ttk.set_theme("light")
        return True
    except ImportError:
        logger.info("sv_ttk 未安装，使用系统默认主题。运行 pip install sv-ttk 获取最佳效果。")
        return False


class MainWindow:
    def __init__(self, root):
        self.root = root
        self.root.title(f"扫描件智能纠偏工具 v{__version__}")
        self.root.geometry("1100x780")
        self.root.minsize(960, 720)
        self.root.resizable(True, True)
        self.root.configure(bg=THEME.BG)

        self._theme_applied = apply_theme(root)

        self.rotator = PDFRotator()
        self.file_list = []
        self.processing = False
        self.worker_thread = None
        self.results_by_file = {}
        self._active_files_tracked = {}

        self._setup_styles()
        self._setup_ui()

    # ══════════════════════════════════════════════════════
    #  样式系统
    # ══════════════════════════════════════════════════════
    def _setup_styles(self):
        self.style = ttk.Style()
        self.style.theme_use("clam")  # sv_ttk 在 clam 之上工作

        font_normal = (THEME.FONT_FAMILY, 10)
        font_bold = (THEME.FONT_FAMILY, 10, "bold")
        font_small = (THEME.FONT_FAMILY, 9)
        font_mono = (THEME.FONT_MONO, 9)
        font_title = (THEME.FONT_FAMILY, 18, "bold")
        font_subtitle = (THEME.FONT_FAMILY, 11)
        font_section = (THEME.FONT_FAMILY, 11, "bold")
        font_btn = (THEME.FONT_FAMILY, 10)
        font_btn_primary = (THEME.FONT_FAMILY, 11, "bold")
        font_status = (THEME.FONT_FAMILY, 9)

        # ─── Treeview 样式 ───
        self.style.configure("Custom.Treeview",
                             background=THEME.SURFACE,
                             foreground=THEME.TEXT_PRIMARY,
                             fieldbackground=THEME.SURFACE,
                             rowheight=36,
                             font=font_normal,
                             borderwidth=0)
        self.style.configure("Custom.Treeview.Heading",
                             background=THEME.SURFACE_ELEVATED,
                             foreground=THEME.TEXT_SECONDARY,
                             font=font_bold,
                             borderwidth=0,
                             relief="flat",
                             padding=(8, 6))
        self.style.map("Custom.Treeview",
                       background=[("selected", THEME.PRIMARY_LIGHT)],
                       foreground=[("selected", THEME.PRIMARY_DARK)])

        # Treeview 行标签：状态颜色
        self.style.configure("Treeview.Status.OK", background=THEME.SUCCESS_LIGHT)
        self.style.configure("Treeview.Status.Done", background=THEME.SUCCESS_LIGHT)
        self.style.configure("Treeview.Status.Pending", background=THEME.SURFACE_ELEVATED)
        self.style.configure("Treeview.Status.Fail", background=THEME.ERROR_LIGHT)

        # ─── Card Frame 样式 ───
        self.style.configure("Card.TFrame", background=THEME.SURFACE)
        self.style.configure("Card.TLabelframe",
                             background=THEME.SURFACE,
                             bordercolor=THEME.BORDER,
                             relief="flat",
                             padding=(16, 12))
        self.style.configure("Card.TLabelframe.Label",
                             background=THEME.SURFACE,
                             foreground=THEME.TEXT_PRIMARY,
                             font=font_section,
                             padding=(0, 4))

        # ─── 按钮样式 ───
        self.style.configure("Primary.TButton",
                             background=THEME.PRIMARY,
                             foreground="#FFFFFF",
                             font=font_btn,
                             borderwidth=0,
                             padding=(14, 8),
                             focuscolor=THEME.PRIMARY_DARK)
        self.style.map("Primary.TButton",
                       background=[("active", THEME.PRIMARY_DARK), ("disabled", THEME.BORDER)])

        self.style.configure("Secondary.TButton",
                             background=THEME.SURFACE_ELEVATED,
                             foreground=THEME.TEXT_SECONDARY,
                             font=font_btn,
                             borderwidth=1,
                             relief="solid",
                             bordercolor=THEME.BORDER_STRONG,
                             padding=(12, 8))
        self.style.map("Secondary.TButton",
                       background=[("active", THEME.BORDER), ("disabled", THEME.SURFACE)])

        self.style.configure("Accent.TButton",
                             background=THEME.PRIMARY,
                             foreground="#FFFFFF",
                             font=font_btn_primary,
                             borderwidth=0,
                             padding=(20, 10),
                             focuscolor=THEME.PRIMARY_DARK)
        self.style.map("Accent.TButton",
                       background=[("active", THEME.PRIMARY_DARK), ("disabled", THEME.BORDER)])

        self.style.configure("Ghost.TButton",
                             background=THEME.SURFACE,
                             foreground=THEME.TEXT_SECONDARY,
                             font=font_small,
                             borderwidth=0,
                             padding=(8, 4))
        self.style.map("Ghost.TButton",
                       background=[("active", THEME.SURFACE_ELEVATED)])

        # ─── 标签样式 ───
        self.style.configure("Title.TLabel",
                             background=THEME.SURFACE,
                             foreground=THEME.TEXT_PRIMARY,
                             font=font_title)
        self.style.configure("Subtitle.TLabel",
                             background=THEME.SURFACE,
                             foreground=THEME.TEXT_MUTED,
                             font=font_subtitle)
        self.style.configure("Status.TLabel",
                             background=THEME.BG,
                             foreground=THEME.TEXT_SECONDARY,
                             font=font_status)
        self.style.configure("Progress.TLabel",
                             background=THEME.SURFACE,
                             foreground=THEME.TEXT_SECONDARY,
                             font=font_normal)
        self.style.configure("Phase.TLabel",
                             background=THEME.SURFACE,
                             font=font_small)

        # ─── 进度条 ───
        self.style.configure("Custom.Horizontal.TProgressbar",
                             troughcolor=THEME.BORDER,
                             background=THEME.PRIMARY,
                             borderwidth=0,
                             thickness=8)

        # ─── 状态栏 ───
        self.style.configure("Statusbar.TLabel",
                             background=THEME.SURFACE,
                             foreground=THEME.TEXT_SECONDARY,
                             font=font_status,
                             padding=(12, 4))

    # ══════════════════════════════════════════════════════
    #  UI 构建
    # ══════════════════════════════════════════════════════
    def _setup_ui(self):
        # ─── 主容器 ───
        self.main_frame = ttk.Frame(self.root, padding=0, style="Card.TFrame")
        self.main_frame.pack(fill=tk.BOTH, expand=True)

        # ─── 头部区域 ───
        self.header = ttk.Frame(self.main_frame, style="Card.TFrame")
        self.header.pack(fill=tk.X, padx=24, pady=(16, 8))

        # 应用图标 + 标题（水平排列）
        icon_frame = ttk.Frame(self.header, style="Card.TFrame")
        icon_frame.pack(fill=tk.X)

        self.icon_canvas = tk.Canvas(icon_frame, width=36, height=36,
                                     highlightthickness=0,
                                     background=THEME.PRIMARY)
        self.icon_canvas.pack(side=tk.LEFT, padx=(0, 12))
        self._draw_app_icon()

        title_col = ttk.Frame(icon_frame, style="Card.TFrame")
        title_col.pack(side=tk.LEFT)

        title_label = ttk.Label(title_col,
                                text="扫描件智能纠偏工具",
                                style="Title.TLabel")
        title_label.pack(anchor="w")

        subtitle = ttk.Label(title_col,
                             text="自动检测并修正 PDF 扫描件方向  |  完全本地处理，文件不离开你的电脑",
                             style="Subtitle.TLabel")
        subtitle.pack(anchor="w", pady=(2, 0))

        # ─── 双栏主体 ───
        body = ttk.Frame(self.main_frame, style="Card.TFrame")
        body.pack(fill=tk.BOTH, expand=True, padx=24, pady=(0, 8))

        # 左栏（60%）— 文件管理
        self.col_left = ttk.Frame(body, style="Card.TFrame")
        self.col_left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 8))

        # 右栏（40%）— 处理进度
        self.col_right = ttk.Frame(body, style="Card.TFrame")
        self.col_right.pack(side=tk.RIGHT, fill=tk.Y, padx=(8, 0))

        self._setup_file_panel()
        self._setup_progress_panel()

        # ─── 底部：页面详情区 ───
        self._setup_detail_panel()

        # ─── 状态栏 ───
        self.status_bar = ttk.Label(self.main_frame, text="就绪 — 请添加 PDF 文件开始",
                                     style="Statusbar.TLabel",
                                     relief="flat", anchor="w")
        self.status_bar.pack(fill=tk.X, side=tk.BOTTOM, ipady=4)

    def _draw_app_icon(self):
        """在 Canvas 上绘制应用图标（PDF + 旋转箭头）。"""
        c = self.icon_canvas
        # 白色文档
        c.create_rectangle(8, 6, 28, 30, fill="#FFFFFF", outline="")
        # 折角
        c.create_polygon(20, 6, 28, 6, 28, 14, fill="#FFFFFF", outline="#DEECF9")
        c.create_line(20, 6, 20, 14, 28, 14, fill="#DEECF9", width=1)
        # 文字行
        c.create_line(12, 17, 24, 17, fill=THEME.PRIMARY_DARK, width=2)
        c.create_line(12, 21, 20, 21, fill=THEME.PRIMARY_DARK, width=1.5)
        c.create_line(12, 25, 22, 25, fill="#B0B0B0", width=1)
        # 旋转箭头
        c.create_arc(22, 20, 34, 32, start=30, extent=300,
                     style="arc", outline="#FFFFFF", width=2)
        c.create_polygon(29, 19, 33, 22, 28, 24, fill="#FFFFFF")

    # ─── 左栏：文件管理面板 ───
    def _setup_file_panel(self):
        # 卡片容器
        self.file_card = tk.Frame(self.col_left,
                                  bg=THEME.SURFACE,
                                  highlightbackground=THEME.BORDER,
                                  highlightthickness=1)
        self.file_card.pack(fill=tk.BOTH, expand=True)

        inner = tk.Frame(self.file_card, bg=THEME.SURFACE)
        inner.pack(fill=tk.BOTH, expand=True, padx=16, pady=(14, 8))

        # 区块头
        header_row = tk.Frame(inner, bg=THEME.SURFACE)
        header_row.pack(fill=tk.X, pady=(0, 12))

        tk.Label(header_row, text="文件管理",
                 font=(THEME.FONT_FAMILY, 12, "bold"),
                 bg=THEME.SURFACE, fg=THEME.TEXT_PRIMARY).pack(side=tk.LEFT)

        # 文件计数 badge
        self.file_count_var = tk.StringVar(value="0")
        self.file_count_badge = tk.Label(
            header_row, textvariable=self.file_count_var,
            font=(THEME.FONT_FAMILY, 10, "bold"),
            bg=THEME.PRIMARY_LIGHT, fg=THEME.PRIMARY,
            padx=8, pady=1)
        self.file_count_badge.pack(side=tk.RIGHT)

        # 操作按钮行
        btn_row = tk.Frame(inner, bg=THEME.SURFACE)
        btn_row.pack(fill=tk.X, pady=(0, 10))

        self.select_btn = ttk.Button(btn_row, text="  选择文件",
                                     style="Primary.TButton",
                                     command=self.select_files)
        self.select_btn.pack(side=tk.LEFT, padx=(0, 6))

        self.select_folder_btn = ttk.Button(btn_row, text="  选择文件夹",
                                            style="Primary.TButton",
                                            command=self.select_folder)
        self.select_folder_btn.pack(side=tk.LEFT, padx=(0, 6))

        self.clear_btn = ttk.Button(btn_row, text="清空列表",
                                    style="Secondary.TButton",
                                    command=self.clear_list)
        self.clear_btn.pack(side=tk.RIGHT)

        # Treeview 文件列表
        tree_frame = tk.Frame(inner, bg=THEME.SURFACE)
        tree_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 10))

        self.file_tree = ttk.Treeview(
            tree_frame,
            columns=("filename", "status", "pages", "corrected"),
            show="headings",
            height=6,
            style="Custom.Treeview",
        )
        self.file_tree.heading("filename", text="文件名")
        self.file_tree.heading("status", text="状态")
        self.file_tree.heading("pages", text="页数")
        self.file_tree.heading("corrected", text="已修正")
        self.file_tree.column("filename", width=340, anchor="w")
        self.file_tree.column("status", width=90, anchor="center")
        self.file_tree.column("pages", width=60, anchor="center")
        self.file_tree.column("corrected", width=70, anchor="center")
        self.file_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        tree_sb = ttk.Scrollbar(tree_frame, orient="vertical",
                                command=self.file_tree.yview)
        self.file_tree.configure(yscrollcommand=tree_sb.set)
        tree_sb.pack(side=tk.RIGHT, fill=tk.Y)

        self.file_tree.bind("<<TreeviewSelect>>", self._on_tree_select)

        # 主要操作按钮
        action_row = tk.Frame(inner, bg=THEME.SURFACE)
        action_row.pack(fill=tk.X, pady=(4, 0))

        self.process_btn = ttk.Button(action_row, text="  开始检测并修正",
                                       style="Accent.TButton",
                                       command=self.start_processing,
                                       state=tk.DISABLED)
        self.process_btn.pack(fill=tk.X, pady=(0, 6))

        sub_btn_row = tk.Frame(inner, bg=THEME.SURFACE)
        sub_btn_row.pack(fill=tk.X, pady=(0, 0))

        self.analyze_btn = ttk.Button(sub_btn_row, text="查看检测报告",
                                      style="Ghost.TButton",
                                      command=self.start_analysis,
                                      state=tk.DISABLED)
        self.analyze_btn.pack(side=tk.LEFT, padx=(0, 8))

        self.manual_btn = ttk.Button(sub_btn_row, text="手动修正",
                                      style="Ghost.TButton",
                                      command=self.open_manual_dialog,
                                      state=tk.DISABLED)
        self.manual_btn.pack(side=tk.LEFT)

    # ─── 右栏：处理进度面板 ───
    def _setup_progress_panel(self):
        self.progress_card = tk.Frame(self.col_right,
                                      bg=THEME.SURFACE,
                                      highlightbackground=THEME.BORDER,
                                      highlightthickness=1)
        self.progress_card.pack(fill=tk.BOTH, expand=True)

        inner = tk.Frame(self.progress_card, bg=THEME.SURFACE)
        inner.pack(fill=tk.BOTH, expand=True, padx=16, pady=(14, 12))

        # 区块头
        tk.Label(inner, text="处理进度",
                 font=(THEME.FONT_FAMILY, 12, "bold"),
                 bg=THEME.SURFACE, fg=THEME.TEXT_PRIMARY).pack(anchor="w")

        # 圆形进度指示器（2x 尺寸提升抗锯齿效果）
        self._progress_canvas_size = 200
        self.progress_canvas = tk.Canvas(inner,
                                         width=self._progress_canvas_size,
                                         height=self._progress_canvas_size,
                                         highlightthickness=0,
                                         bg=THEME.SURFACE)
        self.progress_canvas.pack(pady=(16, 8))
        self._draw_circular_progress(0)

        # 当前文件
        self.current_file_label = tk.Label(inner, text="等待开始…",
                                            font=(THEME.FONT_FAMILY, 11, "bold"),
                                            bg=THEME.SURFACE,
                                            fg=THEME.TEXT_PRIMARY)
        self.current_file_label.pack(anchor="w")

        self.current_status_label = tk.Label(inner, text="添加文件后点击「开始检测并修正」",
                                              font=(THEME.FONT_FAMILY, 10),
                                              bg=THEME.SURFACE,
                                              fg=THEME.TEXT_MUTED)
        self.current_status_label.pack(anchor="w", pady=(2, 0))

        # 阶段步骤
        phase_frame = tk.Frame(inner, bg=THEME.SURFACE)
        phase_frame.pack(fill=tk.X, pady=(16, 8))

        self.phase_labels = []
        self.phase_indicators = []
        phases = ["文件分析", "方向检测", "旋转修正", "生成报告"]
        for i, phase_name in enumerate(phases):
            row = tk.Frame(phase_frame, bg=THEME.SURFACE)
            row.pack(fill=tk.X, pady=2)

            # 步骤圆点
            indicator = tk.Canvas(row, width=22, height=22,
                                  highlightthickness=0, bg=THEME.SURFACE)
            indicator.pack(side=tk.LEFT, padx=(0, 8))
            indicator.create_oval(2, 2, 20, 20,
                                   fill=THEME.BORDER_STRONG,
                                   outline=THEME.BORDER_STRONG, width=1)
            indicator.create_text(11, 11, text=str(i + 1),
                                  font=(THEME.FONT_FAMILY, 9, "bold"),
                                  fill=THEME.TEXT_MUTED)

            label = tk.Label(row, text=phase_name,
                             font=(THEME.FONT_FAMILY, 10),
                             bg=THEME.SURFACE, fg=THEME.TEXT_MUTED)
            label.pack(side=tk.LEFT)

            self.phase_labels.append(label)
            self.phase_indicators.append(indicator)

        # 统计摘要
        sep = tk.Frame(inner, bg=THEME.BORDER, height=1)
        sep.pack(fill=tk.X, pady=(12, 8))

        stats_frame = tk.Frame(inner, bg=THEME.BG, padx=12, pady=10)
        stats_frame.pack(fill=tk.X)

        self.stats_var = tk.StringVar(value="暂无处理数据")
        tk.Label(stats_frame, textvariable=self.stats_var,
                 font=(THEME.FONT_FAMILY, 10),
                 bg=THEME.BG, fg=THEME.TEXT_SECONDARY).pack(anchor="center")

    def _draw_circular_progress(self, percent):
        """绘制圆形进度指示器（200×200 画布，抗锯齿效果更佳）。"""
        c = self.progress_canvas
        c.delete("all")
        sz = self._progress_canvas_size
        cx = cy = sz // 2
        r = int(sz * 0.43)  # 半径约为画布 43%，留出边距

        # 背景圆环（细线更平滑）
        c.create_oval(cx - r, cy - r, cx + r, cy + r,
                      outline=THEME.BORDER, width=10)

        # 进度弧
        if percent > 0:
            extent = -percent / 100.0 * 360
            c.create_arc(cx - r, cy - r, cx + r, cy + r,
                         start=90, extent=extent,
                         style="arc", outline=THEME.PRIMARY, width=10)

        # 百分比文字（大字号 + 居中）
        color = THEME.PRIMARY if percent < 100 else THEME.SUCCESS
        c.create_text(cx, cy - 6, text=f"{percent}%",
                      font=(THEME.FONT_FAMILY, 32, "bold"),
                      fill=color)
        c.create_text(cx, cy + 24, text="进度",
                      font=(THEME.FONT_FAMILY, 11),
                      fill=THEME.TEXT_MUTED)

    def _set_phase(self, phase_index, status="pending"):
        """更新阶段步骤指示器。phase_index: 0-3, status: pending/done/active"""
        if phase_index >= len(self.phase_indicators):
            return
        indicator = self.phase_indicators[phase_index]
        label = self.phase_labels[phase_index]

        indicator.delete("all")
        if status == "done":
            indicator.create_oval(2, 2, 20, 20,
                                 fill=THEME.SUCCESS,
                                 outline=THEME.SUCCESS, width=1)
            indicator.create_text(11, 11, text="\u2713",
                                  font=(THEME.FONT_FAMILY, 11, "bold"),
                                  fill="#FFFFFF")
            label.configure(fg=THEME.SUCCESS)
        elif status == "active":
            indicator.create_oval(2, 2, 20, 20,
                                 fill=THEME.PRIMARY,
                                 outline=THEME.PRIMARY, width=1)
            indicator.create_text(11, 11, text=str(phase_index + 1),
                                  font=(THEME.FONT_FAMILY, 9, "bold"),
                                  fill="#FFFFFF")
            label.configure(fg=THEME.PRIMARY,
                            font=(THEME.FONT_FAMILY, 10, "bold"))
        else:
            indicator.create_oval(2, 2, 20, 20,
                                 fill=THEME.BORDER_STRONG,
                                 outline=THEME.BORDER_STRONG, width=1)
            indicator.create_text(11, 11, text=str(phase_index + 1),
                                  font=(THEME.FONT_FAMILY, 9, "bold"),
                                  fill=THEME.TEXT_MUTED)
            label.configure(fg=THEME.TEXT_MUTED,
                            font=(THEME.FONT_FAMILY, 10))

    # ─── 底部：页面详情区 ───
    def _setup_detail_panel(self):
        # LabelFrame 风格的详情卡片
        self.detail_card = tk.Frame(self.main_frame,
                                     bg=THEME.SURFACE,
                                     highlightbackground=THEME.BORDER,
                                     highlightthickness=1)
        self.detail_card.pack(fill=tk.BOTH, expand=True, padx=24, pady=(0, 8))

        inner = tk.Frame(self.detail_card, bg=THEME.SURFACE)
        inner.pack(fill=tk.BOTH, expand=True, padx=16, pady=(10, 8))

        # 标签行：标题 + 统计 badges
        header_row = tk.Frame(inner, bg=THEME.SURFACE)
        header_row.pack(fill=tk.X, pady=(0, 6))

        tk.Label(header_row, text="逐页检测结果",
                 font=(THEME.FONT_FAMILY, 11, "bold"),
                 bg=THEME.SURFACE, fg=THEME.TEXT_PRIMARY).pack(side=tk.LEFT)

        # 筛选 badges
        self.filter_frame = tk.Frame(header_row, bg=THEME.SURFACE)
        self.filter_frame.pack(side=tk.RIGHT)

        self.details_header = ttk.Label(inner, text="请选择文件或开始处理后查看。",
                                        font=(THEME.FONT_FAMILY, 9),
                                        foreground=THEME.TEXT_MUTED)
        self.details_header.pack(anchor="w", padx=2, pady=(0, 4))

        # 可滚动文本区
        text_frame = tk.Frame(inner, bg=THEME.SURFACE)
        text_frame.pack(fill=tk.BOTH, expand=True)

        self.details_text = scrolledtext.ScrolledText(
            text_frame, height=10, width=120, wrap="word",
            font=(THEME.FONT_MONO, 9),
            bg=THEME.SURFACE,
            fg=THEME.TEXT_PRIMARY,
            insertbackground=THEME.TEXT_PRIMARY,
            selectbackground=THEME.PRIMARY_LIGHT,
            borderwidth=0,
            highlightthickness=1,
            highlightbackground=THEME.BORDER,
            padx=8, pady=6,
        )
        self.details_text.pack(fill=tk.BOTH, expand=True)

        # 文本标签配色
        self.details_text.tag_configure("rotate",
                                        foreground=THEME.ERROR,
                                        background=THEME.ERROR_LIGHT)
        self.details_text.tag_configure("skip",
                                        foreground=THEME.WARNING,
                                        background=THEME.WARNING_LIGHT)
        self.details_text.tag_configure("ok",
                                        foreground=THEME.SUCCESS)
        self.details_text.tag_configure("default",
                                        foreground=THEME.TEXT_MUTED)
        self.details_text.tag_configure("header",
                                        foreground=THEME.PRIMARY_DARK,
                                        font=(THEME.FONT_MONO, 9, "bold"))

    # ══════════════════════════════════════════════════════
    #  文件列表管理
    # ══════════════════════════════════════════════════════
    def select_files(self):
        files = filedialog.askopenfilenames(filetypes=[("PDF文件", "*.pdf")])
        if files:
            self.add_files(files)

    def select_folder(self):
        folder = filedialog.askdirectory()
        if folder:
            pdf_files = [
                os.path.join(folder, f)
                for f in os.listdir(folder)
                if f.lower().endswith(".pdf")
            ]
            if pdf_files:
                self.add_files(pdf_files)
            else:
                messagebox.showinfo("提示", "所选文件夹中没有 PDF 文件。")

    def add_files(self, files):
        added = 0
        for file in files:
            if file.lower().endswith(".pdf") and file not in self.file_list:
                self.file_list.append(file)
                self.file_tree.insert(
                    "", tk.END,
                    values=(os.path.basename(file), "待处理", "-", 0),
                    tags=("pending",)
                )
                added += 1
        if self.file_list:
            self.process_btn.config(state=tk.NORMAL)
            self.manual_btn.config(state=tk.NORMAL)
            self.analyze_btn.config(state=tk.NORMAL)
        self.file_count_var.set(str(len(self.file_list)))
        if added:
            self.update_status(f"已添加 {added} 个文件。共 {len(self.file_list)} 个。")

    def clear_list(self):
        self.file_list.clear()
        for item in self.file_tree.get_children():
            self.file_tree.delete(item)
        self.process_btn.config(state=tk.DISABLED)
        self.manual_btn.config(state=tk.DISABLED)
        self.analyze_btn.config(state=tk.DISABLED)
        self.results_by_file.clear()
        self.details_text.configure(state="normal")
        self.details_text.delete("1.0", tk.END)
        self.details_text.configure(state="disabled")
        self.details_header.config(text="列表已清空。")
        self.file_count_var.set("0")
        self._draw_circular_progress(0)
        self.current_file_label.config(text="等待开始…")
        self.current_status_label.config(text="添加文件后点击「开始检测并修正」")
        self.stats_var.set("暂无处理数据")
        for i in range(4):
            self._set_phase(i, "pending")
        self.update_status("列表已清空。")

    def _on_tree_select(self, event=None):
        sel = self.file_tree.selection()
        if not sel:
            return
        idx = self.file_tree.index(sel[0])
        if 0 <= idx < len(self.file_list):
            fp = self.file_list[idx]
            self._render_details_for_file(fp)

    # ══════════════════════════════════════════════════════
    #  开始处理 / 分析
    # ══════════════════════════════════════════════════════
    def start_processing(self):
        if not self.file_list or self.processing:
            return
        self._begin_processing()

        def worker():
            results = self.rotator.process_files(
                self.file_list, progress_cb=self._on_progress
            )
            self._post_process(results, is_analysis=False)

        self.worker_thread = threading.Thread(target=worker, daemon=True)
        self.worker_thread.start()

    def start_analysis(self):
        if not self.file_list or self.processing:
            return
        self._begin_processing()

        def worker():
            results = []
            for fp in self.file_list:
                results.append(self.rotator.analyze_file(
                    fp, confidence_threshold=0.3,
                    progress_cb=self._on_progress
                ))
            self._post_process(results, is_analysis=True)

        self.worker_thread = threading.Thread(target=worker, daemon=True)
        self.worker_thread.start()

    # ══════════════════════════════════════════════════════
    #  进度回调（在工作线程中）
    # ══════════════════════════════════════════════════════
    def _on_progress(self, file_path, page_index, total_pages, detail):
        try:
            file_idx = self.file_list.index(file_path)
        except ValueError:
            file_idx = 0
        total_files = len(self.file_list) if self.file_list else 1
        page_frac = (page_index + 1) / total_pages if total_pages > 0 else 0
        overall = (file_idx + page_frac) / total_files * 100.0
        overall = min(100.0, overall)

        # 阶段判定
        if overall < 15:
            phase = 0  # 文件分析
        elif overall < 75:
            phase = 1  # 方向检测
        elif overall < 90:
            phase = 2  # 旋转修正
        else:
            phase = 3  # 生成报告

        def update_gui():
            if not self.processing:
                return
            # 更新圆形进度
            self._draw_circular_progress(int(overall))

            # 更新阶段
            for i in range(4):
                if i < phase:
                    self._set_phase(i, "done")
                elif i == phase:
                    self._set_phase(i, "active")
                else:
                    self._set_phase(i, "pending")

            # 更新当前文件信息
            short = os.path.basename(file_path)
            self.current_file_label.config(text=short)
            self.current_status_label.config(
                text=f"正在处理：第 {page_index + 1}/{total_pages} 页"
            )

            # 追加详情行
            self._append_detail_line(file_path, detail, total_pages)

        self.root.after(0, update_gui)

    def _append_detail_line(self, file_path, detail, total_pages):
        if detail is None:
            return
        try:
            self.details_text.configure(state="normal")
            if file_path not in self._active_files_tracked:
                self._active_files_tracked[file_path] = True
                self.details_text.insert(tk.END,
                   f"\n=== {os.path.basename(file_path)} （共 {total_pages} 页）=== \n",
                   "header")
            page = detail.get("page", "?")
            angle = detail.get("detected_angle", 0)
            conf = detail.get("confidence", 0)
            method = detail.get("method", "-")
            rotated = detail.get("rotated", False)
            skipped = detail.get("skipped", False)
            if rotated:
                self.details_text.insert(
                    tk.END,
                    f"  第{page:>3}页   [已修正] 旋转{angle:>3}°    "
                    f"置信度 {conf:>5.2f}%    方法: {method}\n",
                    "rotate")
            elif skipped:
                self.details_text.insert(
                    tk.END,
                    f"  第{page:>3}页   [跳过]   检测{angle:>3}° 已跳过 "
                    f"(置信度 {conf:>5.2f}%)  方法: {method}\n",
                    "skip")
            else:
                self.details_text.insert(
                    tk.END,
                    f"  第{page:>3}页   [正常]   方向正确               "
                    f"置信度 {conf:>5.2f}%    方法: {method}\n",
                    "ok")
            self.details_text.see(tk.END)
            self.details_text.configure(state="disabled")
        except Exception as e:
            logger.debug("详情区写入异常: %s", e)

    # ══════════════════════════════════════════════════════
    #  处理状态管理
    # ══════════════════════════════════════════════════════
    def _begin_processing(self):
        self.processing = True
        self.process_btn.config(state=tk.DISABLED)
        self.manual_btn.config(state=tk.DISABLED)
        self.analyze_btn.config(state=tk.DISABLED)
        self._draw_circular_progress(0)
        self.current_file_label.config(text="准备中…")
        self.current_status_label.config(text="正在初始化处理引擎")
        self._active_files_tracked = {}
        self.details_text.configure(state="normal")
        self.details_text.delete("1.0", tk.END)
        self.details_text.insert(tk.END,
            "正在处理中，本区域实时显示逐页检测结果。\n", "header")
        self.details_text.configure(state="disabled")
        # 重置阶段
        for i in range(4):
            self._set_phase(i, "pending")

    def _end_processing(self, final_message="处理完成！"):
        self.processing = False
        self.process_btn.config(state=tk.NORMAL)
        self.manual_btn.config(state=tk.NORMAL)
        self.analyze_btn.config(state=tk.NORMAL)
        self._draw_circular_progress(100)
        self.current_file_label.config(text="处理完成")
        self.current_status_label.config(text=final_message)
        # 完成所有阶段
        for i in range(4):
            self._set_phase(i, "done")
        self.update_status(final_message)

    # ══════════════════════════════════════════════════════
    #  处理完成，更新 UI
    # ══════════════════════════════════════════════════════
    def _post_process(self, results, is_analysis=False):
        for i, result in enumerate(results):
            if i >= len(self.file_tree.get_children()):
                break
            item_id = self.file_tree.get_children()[i]
            fname = os.path.basename(result["input_path"])
            if result.get("success"):
                status = "完成" if not is_analysis else "分析完毕"
                pages = result.get("total_pages", 0)
                corrected = result.get("corrected_pages", 0)
                self.file_tree.item(item_id,
                                    values=(fname, status, pages, corrected),
                                    tags=("done",))
            else:
                self.file_tree.item(item_id,
                                    values=(fname, "失败", "-", 0),
                                    tags=("fail",))

        for result in results:
            self.results_by_file[result["input_path"]] = result

        if results:
            self._render_details_for_file(results[0]["input_path"])

        try:
            self._save_reports(results,
                               "analysis_report" if is_analysis else "processing_report")
        except Exception as e:
            logger.warning("报告生成失败: %s", e)

        success_count = sum(1 for r in results if r.get("success"))
        total_corrected = sum(r.get("corrected_pages", 0) for r in results)
        total_skipped = sum(
            sum(1 for d in r.get("details", []) if d.get("skipped"))
            for r in results if r.get("success")
        )

        self.stats_var.set(
            f"已完成 {success_count}/{len(results)} 文件  |  "
            f"修正 {total_corrected} 页  |  跳过 {total_skipped} 页"
        )

        msg = (f"处理 {len(results)} 个文件，成功 {success_count} 个。\n"
               f"共自动修正 {total_corrected} 页。\n\n"
               "如有页面仍方向不正，可点击「手动修正」。")
        self.root.after(0, lambda: self._show_completion(msg))

    def _show_completion(self, msg):
        self._end_processing(msg)
        messagebox.showinfo("完成", msg)

    # ══════════════════════════════════════════════════════
    #  详情区渲染
    # ══════════════════════════════════════════════════════
    def _render_details_for_file(self, file_path):
        result = self.results_by_file.get(file_path)
        self.details_header.config(
            text=f"当前文件：{os.path.basename(file_path)}"
                 + (f"   （共 {result['total_pages']} 页，自动修正 {result['corrected_pages']} 页）"
                    if result else ""))
        self.details_text.configure(state="normal")
        self.details_text.delete("1.0", tk.END)

        if result is None:
            self.details_text.insert(
                tk.END,
                "尚未处理该文件。请点击「开始检测并修正」后查看。\n",
                "default")
            self.details_text.configure(state="disabled")
            return

        details = result.get("details", [])
        threshold = result.get("confidence_threshold", 0.3)
        self.details_text.insert(
            tk.END,
            f"置信度阈值：{threshold}%   |   旋转角度规则："
            f"detected_angle 即为 PDF /Rotate 字段值\n"
            f"方法说明：quick_* = 快速路径（1 次 OSD 命中）；deep_* = 深度路径（多变体 + 试探）\n",
            "header")
        self.details_text.insert(tk.END, "-" * 90 + "\n")

        for d in details:
            page = d.get("page", "?")
            angle = d.get("detected_angle", 0)
            corr = d.get("correction_angle", 0)
            conf = d.get("confidence", 0)
            method = d.get("method", "-")
            rotated = d.get("rotated", False)
            skipped = d.get("skipped", False)
            if rotated:
                self.details_text.insert(
                    tk.END,
                    f"  第{page:>3}页   [已修正] 旋转 {corr}°     "
                    f"置信度 {conf:>5.2f}%    方法: {method}\n",
                    "rotate")
            elif skipped:
                self.details_text.insert(
                    tk.END,
                    f"  第{page:>3}页   [跳过]   检测{angle}°  已跳过（置信度 {conf:>5.2f}% < 阈值） "
                    f"方法: {method}\n",
                    "skip")
            else:
                self.details_text.insert(
                    tk.END,
                    f"  第{page:>3}页   [正常]   方向正确               "
                    f"置信度 {conf:>5.2f}%    方法: {method}\n",
                    "ok")

        self.details_text.insert(tk.END, "\n" + "-" * 90 + "\n")
        skipped_pages = [d for d in details if d.get("skipped")]
        rotated_pages = [d for d in details if d.get("rotated")]
        if skipped_pages:
            hint = (f"提示：有 {len(skipped_pages)} 页被标记「跳过」"
                    f"（页号: {', '.join(str(p['page']) for p in skipped_pages)}）。\n"
                    f"如果它们确实方向不正，可点「手动修正」。")
            self.details_text.insert(tk.END, hint + "\n", "skip")
        if not rotated_pages and not skipped_pages:
            self.details_text.insert(
                tk.END,
                "本文件所有页检测为正向，无需修改。\n", "ok")

        self.details_text.configure(state="disabled")

    # ══════════════════════════════════════════════════════
    #  手动修正（使用可视化对话框）
    # ══════════════════════════════════════════════════════
    def open_manual_dialog(self):
        if not self.file_list:
            return

        if len(self.file_list) == 1:
            target_file = self.file_list[0]
        else:
            # 文件选择对话框
            top = tk.Toplevel(self.root)
            top.title("选择 PDF")
            top.geometry("480x360")
            top.configure(bg=THEME.SURFACE)
            top.transient(self.root)
            top.grab_set()

            tk.Label(top, text="请选择要手动修正的 PDF：",
                     font=(THEME.FONT_FAMILY, 12, "bold"),
                     bg=THEME.SURFACE, fg=THEME.TEXT_PRIMARY).pack(
                         padx=16, pady=(16, 8))

            lb = tk.Listbox(top, height=10,
                            font=(THEME.FONT_FAMILY, 10),
                            bg=THEME.SURFACE,
                            selectbackground=THEME.PRIMARY_LIGHT,
                            selectforeground=THEME.PRIMARY_DARK,
                            borderwidth=1, highlightthickness=1,
                            highlightbackground=THEME.BORDER)
            for fp in self.file_list:
                lb.insert(tk.END, os.path.basename(fp))
            lb.pack(fill=tk.BOTH, expand=True, padx=16, pady=4)
            lb.select_set(0)

            chosen = {}

            def on_ok():
                sel = lb.curselection()
                if sel:
                    chosen["file"] = self.file_list[sel[0]]
                top.destroy()

            ttk.Button(top, text="确定", style="Primary.TButton",
                       command=on_ok).pack(pady=12)
            self.root.wait_window(top)
            target_file = chosen.get("file")

        if not target_file:
            return

        # 使用可视化对话框替代 simpledialog
        dialog = VisualManualCorrectionDialog(
            self.root, target_file, THEME, self._apply_manual_correction
        )

    def _apply_manual_correction(self, target_file, page_rotations):
        """应用手动修正。"""
        confirm = messagebox.askyesno(
            "确认修正",
            f"将对 {os.path.basename(target_file)}\n"
            f"应用以下手动修正：\n"
            + "\n".join(f"  第 {p} 页 -> {a}°" for p, a in sorted(page_rotations.items()))
            + "\n\n继续？"
        )
        if not confirm:
            return False

        self._begin_processing()

        def worker():
            result = self.rotator.process_file_manual(target_file, page_rotations)
            for idx, fp in enumerate(self.file_list):
                if fp == target_file and idx < len(self.file_tree.get_children()):
                    item_id = self.file_tree.get_children()[idx]
                    if result.get("success"):
                        self.file_tree.item(item_id, values=(
                            os.path.basename(target_file),
                            "已手动修正",
                            result.get("total_pages", "-"),
                            result.get("corrected_pages", 0),
                        ), tags=("done",))
                    else:
                        self.file_tree.item(item_id, values=(
                            os.path.basename(target_file), "失败", "-", 0),
                            tags=("fail",))

            self.results_by_file[target_file] = result
            try:
                self._save_reports([result], "manual_report")
            except Exception as e:
                logger.warning("手动修正报告生成失败: %s", e)

            self.root.after(0,
                lambda: self._render_details_for_file(target_file))

            msg = (f"手动修正完成。\n输出文件：{result.get('output_path','')}\n"
                   f"共修改 {result.get('corrected_pages',0)} 页。"
                   if result.get("success")
                   else f"修正失败：{result.get('message','未知错误')}")
            self.root.after(0, lambda: self._show_completion(msg))

        self.worker_thread = threading.Thread(target=worker, daemon=True)
        self.worker_thread.start()
        return True

    # ══════════════════════════════════════════════════════
    #  报告保存
    # ══════════════════════════════════════════════════════
    def _save_reports(self, results, base_name):
        report_path = os.path.join(os.getcwd(), f"{base_name}.json")
        self.rotator.generate_report_json(results, report_path)
        excel_path = os.path.join(os.getcwd(), f"{base_name}.xlsx")
        try:
            self.rotator.generate_report_excel(results, excel_path)
        except Exception as e:
            logger.warning("Excel报告生成失败: %s", e)
        self.update_status(f"处理完成！报告：{report_path}")

    def update_status(self, message):
        self.status_bar.config(text=message)
        self.root.update_idletasks()
