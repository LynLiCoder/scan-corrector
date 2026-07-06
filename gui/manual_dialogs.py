"""
可视化手动修正对话框

替代原来的 simpledialog.askstring，提供现代化的页面选择和旋转操作界面。
设计参考：PDF Arranger 的拖拽交互 + ABBYY FineReader 的逐页校对流程。

功能：
  - 页面缩略图列表（点击选择，Ctrl+点击多选）
  - 旋转操作按钮组（逆时针90 / 顺时针90 / 180 / 逆时针270）
  - 修正预览区域
  - 快速输入框（兼容旧方式）
"""
import tkinter as tk
from tkinter import ttk
import os
import logging

logger = logging.getLogger(__name__)


class VisualManualCorrectionDialog:
    """可视化手动修正对话框。"""

    def __init__(self, parent, target_file, theme, on_apply_callback):
        """
        Args:
            parent: 父窗口
            target_file: 目标 PDF 文件路径
            theme: ThemeConfig 实例
            on_apply_callback: 回调函数 (target_file, page_rotations_dict) -> bool
        """
        self.target_file = target_file
        self.T = theme
        self.on_apply = on_apply_callback
        self.selected_pages = set()
        self._thumb_photos = {}    # 缩略图 PhotoImage 引用（防 GC）
        self._pdf_doc = None       # PDF 文档对象（懒加载）

        # 尝试获取页数
        self.total_pages = self._get_page_count(target_file)

        # 创建对话框窗口
        self.dialog = tk.Toplevel(parent)
        self.dialog.title(f"手动修正 - {os.path.basename(target_file)}")
        self.dialog.geometry("720x520")
        self.dialog.configure(bg=self.T.SURFACE)
        self.dialog.resizable(True, True)
        self.dialog.transient(parent)
        self.dialog.grab_set()

        self._build_ui()

        # 直接加载缩略图（不使用 after，避免 EXE 中回调不触发）
        self._load_thumbnails()

    def _get_page_count(self, file_path):
        """尝试获取 PDF 页数。"""
        try:
            import fitz
            doc = fitz.open(file_path)
            count = len(doc)
            doc.close()
            return count
        except Exception:
            return 0

    def _build_ui(self):
        T = self.T

        # ─── 标题栏 ───
        title_bar = tk.Frame(self.dialog, bg=T.SURFACE, height=44)
        title_bar.pack(fill=tk.X)
        title_bar.pack_propagate(False)

        tk.Label(title_bar, text=f"手动修正  \u2014  {os.path.basename(self.target_file)}",
                 font=(T.FONT_FAMILY, 14, "bold"),
                 bg=T.SURFACE, fg=T.TEXT_PRIMARY).pack(side=tk.LEFT, padx=20)

        close_btn = tk.Button(title_bar, text="\u2715", font=(T.FONT_FAMILY, 14),
                             bg=T.SURFACE, fg=T.TEXT_MUTED,
                             activebackground=T.BG, activeforeground=T.TEXT_PRIMARY,
                             borderwidth=0, padx=8, pady=2,
                             command=self._on_close)
        close_btn.pack(side=tk.RIGHT, padx=(0, 12))

        # 分隔线
        tk.Frame(self.dialog, bg=T.BORDER, height=1).pack(fill=tk.X)

        # ─── 主体：左右两栏 ───
        body = tk.Frame(self.dialog, bg=T.SURFACE)
        body.pack(fill=tk.BOTH, expand=True, padx=0, pady=0)

        # 左侧：页面缩略图列表
        self._build_page_list(body)

        # 右侧：控制面板
        self._build_control_panel(body)

        # ─── 底部操作栏 ───
        action_bar = tk.Frame(self.dialog, bg=T.SURFACE)
        action_bar.pack(fill=tk.X, pady=(8, 12))

        tk.Frame(action_bar, bg=T.BORDER, height=1).pack(fill=tk.X)

        inner_bar = tk.Frame(action_bar, bg=T.SURFACE)
        inner_bar.pack(fill=tk.X, padx=20, pady=(10, 0))

        cancel_btn = tk.Button(inner_bar, text="取消",
                                font=(T.FONT_FAMILY, 10),
                                bg=T.BG, fg=T.TEXT_SECONDARY,
                                activebackground=T.BORDER,
                                activeforeground=T.TEXT_PRIMARY,
                                borderwidth=1, relief="solid",
                                highlightbackground=T.BORDER_STRONG,
                                padx=20, pady=6,
                                command=self._on_close)
        cancel_btn.pack(side=tk.RIGHT, padx=(8, 0))

        apply_btn = tk.Button(inner_bar, text="  应用修正",
                               font=(T.FONT_FAMILY, 11, "bold"),
                               bg=T.PRIMARY, fg="#FFFFFF",
                               activebackground=T.PRIMARY_DARK,
                               activeforeground="#FFFFFF",
                               borderwidth=0,
                               padx=24, pady=8,
                               command=self._on_apply)
        apply_btn.pack(side=tk.RIGHT)

    def _build_page_list(self, parent):
        T = self.T

        left = tk.Frame(parent, bg=T.SURFACE)
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True,
                  padx=(0, 0), pady=0)

        # 提示
        hint = tk.Label(left,
                        text="  点击选择页面，Ctrl+点击多选",
                        font=(T.FONT_FAMILY, 9),
                        bg=T.SURFACE, fg=T.TEXT_MUTED)
        hint.pack(anchor="w", padx=14, pady=(12, 4))

        # 分隔线
        tk.Frame(left, bg=T.BORDER, height=1).pack(fill=tk.X, padx=12)

        # 页面列表（使用 Canvas + 滚动条）
        list_container = tk.Frame(left, bg=T.SURFACE)
        list_container.pack(fill=tk.BOTH, expand=True, padx=12, pady=8)

        self.page_canvas = tk.Canvas(list_container, bg=T.SURFACE,
                                      highlightthickness=0,
                                      borderwidth=0)
        scrollbar = ttk.Scrollbar(list_container, orient="vertical",
                                   command=self.page_canvas.yview)
        self.page_canvas.configure(yscrollcommand=scrollbar.set)

        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.page_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.page_list_frame = tk.Frame(self.page_canvas, bg=T.SURFACE)
        self.page_canvas.create_window((0, 0), window=self.page_list_frame,
                                        anchor="nw")

        self.page_list_frame.bind("<Configure>",
            lambda e: self.page_canvas.configure(
                scrollregion=self.page_canvas.bbox("all")))

        # 鼠标滚轮绑定
        self.page_canvas.bind("<Enter>",
            lambda e: self.page_canvas.bind_all("<MouseWheel>", self._on_scroll))
        self.page_canvas.bind("<Leave>",
            lambda e: self.page_canvas.unbind_all("<MouseWheel>"))

        # 生成页面条目
        self.page_items = {}
        max_pages = min(self.total_pages, 200)  # 最多显示200页
        for i in range(1, max_pages + 1):
            self._create_page_item(i)

    def _create_page_item(self, page_num):
        T = self.T
        item = tk.Frame(self.page_list_frame,
                        bg=T.SURFACE,
                        highlightbackground=T.BORDER,
                        highlightthickness=1,
                        padx=6, pady=6)

        item.pack(fill=tk.X, pady=1)

        # 缩略图占位（稍后由 _load_thumbnails 替换为真实渲染）
        thumb = tk.Canvas(item, width=56, height=80,
                          bg="#FFFFFF",
                          highlightbackground=T.BORDER,
                          highlightthickness=1)
        thumb.pack(side=tk.LEFT, padx=(4, 10))

        # 绘制占位内容（模拟页面）
        thumb.create_rectangle(4, 4, 52, 70, outline="#E8E8E8", fill="#FAFAFA")
        for y in [10, 16, 22, 28, 34, 40, 46, 52, 58, 64]:
            thumb.create_line(8, y, 48, y, fill="#DDDDDD", width=1)

        # 页码
        thumb.create_text(28, 76, text=str(page_num),
                          font=(T.FONT_FAMILY, 7),
                          fill=T.TEXT_MUTED)

        # 信息列
        info = tk.Frame(item, bg=T.SURFACE)
        info.pack(side=tk.LEFT, fill=tk.Y, expand=True, padx=(0, 8))

        tk.Label(info, text=f"第 {page_num} 页",
                 font=(T.FONT_FAMILY, 10, "bold"),
                 bg=T.SURFACE, fg=T.TEXT_PRIMARY).pack(anchor="w")

        self.page_items[page_num] = {
            "frame": item,
            "thumb": thumb,
            "selected": False,
            "info_label": tk.Label(info, text="未选择",
                                    font=(T.FONT_FAMILY, 9),
                                    bg=T.SURFACE, fg=T.TEXT_MUTED)
        }
        self.page_items[page_num]["info_label"].pack(anchor="w", pady=(1, 0))

        # 绑定点击
        for widget in [item, thumb, info]:
            widget.bind("<Button-1>",
                         lambda e, p=page_num: self._toggle_page(p, e))
            widget.bind("<Control-Button-1>",
                         lambda e, p=page_num: self._toggle_page(p, e, multi=True))

    # ─── 缩略图渲染 ───

    def _show_thumb_text(self, page_num, text, color="red"):
        """在缩略图 Canvas 上显示诊断文本（替代占位符）。"""
        T = self.T
        data = self.page_items.get(page_num)
        if not data:
            return
        thumb = data["thumb"]
        thumb.delete("all")
        # 分行显示（最多3行，每行约10字符）
        lines = text.split("\n")
        y = 24
        for line in lines[:3]:
            thumb.create_text(28, y, text=line,
                              font=(T.FONT_FAMILY, 7),
                              fill=color)
            y += 14
        thumb.create_text(28, 76, text=str(page_num),
                          font=(T.FONT_FAMILY, 7),
                          fill=T.TEXT_MUTED)

    def _load_thumbnails(self, start_page=1, batch_size=10):
        """批量加载真实缩略图，避免 UI 卡顿。"""
        T = self.T

        if start_page == 1:
            # 诊断标记：证明此方法被调用
            self._show_thumb_text(1, "加载中", T.TEXT_MUTED)

        # 检查文件是否存在
        if not os.path.exists(self.target_file):
            self._show_thumb_text(1, "ERR:\n文件\n不存在")
            return

        try:
            if self._pdf_doc is None:
                import fitz
                self._pdf_doc = fitz.open(self.target_file)
        except Exception as e:
            self._show_thumb_text(1, f"ERR:\nfitz\n{str(e)[:10]}")
            return

        max_pages = min(self.total_pages, 200)
        end_page = min(start_page + batch_size - 1, max_pages)

        for page_num in range(start_page, end_page + 1):
            self._render_single_thumbnail(page_num)

        # 调度下一批
        if end_page < max_pages:
            self.dialog.after(30, lambda: self._load_thumbnails(end_page + 1, batch_size))
        else:
            # 全部加载完毕，关闭文档释放内存
            if self._pdf_doc:
                self._pdf_doc.close()
                self._pdf_doc = None

    def _render_single_thumbnail(self, page_num):
        """渲染单页缩略图并替换占位符。"""
        T = self.T
        data = self.page_items.get(page_num)
        if not data or self._pdf_doc is None:
            return

        thumb = data["thumb"]

        try:
            import base64
            import fitz

            page = self._pdf_doc[page_num - 1]
            rect = page.rect
            scale = min(48 / max(rect.width, 1), 66 / max(rect.height, 1))
            matrix = fitz.Matrix(scale, scale)
            pix = page.get_pixmap(matrix=matrix, alpha=False)
            img_data = pix.tobytes("png")

            # PyInstaller 打包后 PIL.ImageTk 容易受隐藏依赖影响；Tk 8.6
            # 可直接读取 PNG，优先走原生 PhotoImage。
            encoded = base64.b64encode(img_data)
            photo = tk.PhotoImage(data=encoded)

            # 保留引用防止垃圾回收
            self._thumb_photos[page_num] = photo

            # 替换 Canvas 内容
            thumb.delete("all")
            x = max(4, (56 - photo.width()) // 2)
            y = max(4, (72 - photo.height()) // 2)
            thumb.create_image(x, y, image=photo, anchor="nw")

            # 重新绘制页码
            thumb.create_text(28, 76, text=str(page_num),
                              font=(T.FONT_FAMILY, 7),
                              fill=T.TEXT_MUTED)
        except Exception as e:
            # 在 Canvas 上显示错误信息（可见诊断）
            err = str(e)[:15]
            self._show_thumb_text(page_num, f"ERR:\n{err}")

    def _toggle_page(self, page_num, event=None, multi=False):
        """切换页面选中状态。"""
        T = self.T
        data = self.page_items.get(page_num)
        if not data:
            return

        if not multi:
            # 单击：取消其他选中
            for pn, pd in self.page_items.items():
                if pd["selected"]:
                    pd["selected"] = False
                    pd["frame"].configure(
                        highlightbackground=T.BORDER,
                        highlightthickness=1)
                    pd["info_label"].configure(
                        text="未选择", fg=T.TEXT_MUTED)
                    pd["thumb"].configure(
                        highlightbackground=T.BORDER)
            self.selected_pages.clear()

        # 切换当前
        data["selected"] = not data["selected"]
        if data["selected"]:
            self.selected_pages.add(page_num)
            data["frame"].configure(
                highlightbackground=T.PRIMARY,
                highlightthickness=2)
            data["info_label"].configure(
                text="已选择", fg=T.PRIMARY_DARK)
            data["thumb"].configure(
                highlightbackground=T.PRIMARY)
        else:
            self.selected_pages.discard(page_num)
            data["frame"].configure(
                highlightbackground=T.BORDER,
                highlightthickness=1)
            data["info_label"].configure(
                text="未选择", fg=T.TEXT_MUTED)
            data["thumb"].configure(
                highlightbackground=T.BORDER)

        self._update_selection_display()

    def _on_scroll(self, event):
        self.page_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def _build_control_panel(self, parent):
        T = self.T

        right = tk.Frame(parent, bg=T.SURFACE, width=280)
        right.pack(side=tk.RIGHT, fill=tk.Y, padx=(0, 0), pady=0)
        right.pack_propagate(False)

        # 分隔线
        tk.Frame(right, bg=T.BORDER, height=1).pack(fill=tk.X)

        inner = tk.Frame(right, bg=T.SURFACE)
        inner.pack(fill=tk.BOTH, expand=True, padx=16, pady=(16, 12))

        # 已选择
        sel_header = tk.Frame(inner, bg=T.SURFACE)
        sel_header.pack(fill=tk.X, pady=(0, 4))

        tk.Label(sel_header, text="已选择",
                 font=(T.FONT_FAMILY, 13, "bold"),
                 bg=T.SURFACE, fg=T.TEXT_PRIMARY).pack(side=tk.LEFT)

        self.sel_count_badge = tk.Label(sel_header, text="0",
                                         font=(T.FONT_FAMILY, 11, "bold"),
                                         bg=T.PRIMARY, fg="#FFFFFF",
                                         width=3, height=1)
        self.sel_count_badge.pack(side=tk.LEFT, padx=(8, 0))

        self.sel_pages_label = tk.Label(inner, text="请在左侧选择页面",
                                          font=(T.FONT_FAMILY, 10),
                                          bg=T.SURFACE, fg=T.TEXT_MUTED)
        self.sel_pages_label.pack(anchor="w", pady=(0, 16))

        # 旋转操作
        tk.Label(inner, text="旋转操作",
                 font=(T.FONT_FAMILY, 11, "bold"),
                 bg=T.SURFACE, fg=T.TEXT_SECONDARY).pack(anchor="w", pady=(0, 8))

        rot_grid = tk.Frame(inner, bg=T.SURFACE)
        rot_grid.pack(fill=tk.X)

        rotations = [
            ("\u21BA", "逆时针 90\u00B0", "ccw90"),
            ("\u21BB", "顺时针 90\u00B0", "cw90"),
            ("\u21C4", "旋转 180\u00B0", "rotate180"),
            ("\u21BA", "逆时针 270\u00B0", "ccw270"),
        ]

        self.rotation_var = tk.StringVar(value="cw90")
        self._rot_hint_var = tk.StringVar(value="顺时针 90°")
        self.rot_buttons = {}

        for i, (icon, label, value) in enumerate(rotations):
            row = i // 2
            col = i % 2
            btn = tk.Button(rot_grid,
                            text=f"{icon}  {label}",
                            font=(T.FONT_FAMILY, 10),
                            bg=T.SURFACE_ELEVATED,
                            fg=T.TEXT_PRIMARY,
                            activebackground=T.PRIMARY_LIGHT,
                            activeforeground=T.PRIMARY_DARK,
                            borderwidth=1,
                            highlightbackground=T.BORDER_STRONG,
                            relief="solid",
                            padx=8, pady=10)
            btn.grid(row=row, column=col, padx=4, pady=4, sticky="nsew")
            self.rot_buttons[value] = btn
            btn.configure(command=lambda v=value: self._select_rotation(v))

        # 设置默认选中状态的视觉样式（_rot_hint_var 已在上方初始化）
        self._select_rotation(self.rotation_var.get())

        rot_grid.columnconfigure(0, weight=1)
        rot_grid.columnconfigure(1, weight=1)

        # 当前待应用的旋转方向提示
        rot_hint = tk.Label(inner,
                              textvariable=self._rot_hint_var,
                              font=(T.FONT_FAMILY, 10),
                              bg=T.SURFACE, fg=T.PRIMARY_DARK)
        rot_hint.pack(anchor="w", pady=(0, 4))

        # 分隔
        tk.Frame(inner, bg=T.BORDER, height=1).pack(fill=tk.X, pady=16)

        # 快速输入（兼容旧方式）
        tk.Label(inner, text="快速输入（页码:角度 格式）",
                 font=(T.FONT_FAMILY, 10, "bold"),
                 bg=T.SURFACE, fg=T.TEXT_SECONDARY).pack(anchor="w", pady=(0, 6))

        tk.Label(inner, text="示例：7:90 15:180 23:270",
                 font=(T.FONT_FAMILY, 9),
                 bg=T.SURFACE, fg=T.TEXT_MUTED).pack(anchor="w", pady=(0, 6))

        self.quick_entry = tk.Entry(inner,
                                     font=(T.FONT_MONO, 10),
                                     bg=T.SURFACE_ELEVATED,
                                     fg=T.TEXT_PRIMARY,
                                     insertbackground=T.TEXT_PRIMARY,
                                     borderwidth=1,
                                     relief="solid",
                                     highlightbackground=T.BORDER_STRONG,
                                    highlightcolor=T.PRIMARY,
                                    highlightthickness=1)
        self.quick_entry.pack(fill=tk.X, ipady=5)

    def _select_rotation(self, value):
        self.rotation_var.set(value)
        T = self.T
        # 更新按钮外观
        for v, btn in self.rot_buttons.items():
            if v == value:
                btn.configure(bg=T.PRIMARY_LIGHT,
                               fg=T.PRIMARY_DARK,
                               highlightbackground=T.PRIMARY)
            else:
                btn.configure(bg=T.SURFACE_ELEVATED,
                               fg=T.TEXT_PRIMARY,
                               highlightbackground=T.BORDER_STRONG)
        # 更新待应用方向提示
        _hint_map = {
            "ccw90": "逆时针 90°",
            "cw90": "顺时针 90°",
            "rotate180": "旋转 180°",
            "ccw270": "逆时针 270°（=顺时针 90°）",
        }
        self._rot_hint_var.set(_hint_map.get(value, ""))

    def _update_selection_display(self):
        count = len(self.selected_pages)
        self.sel_count_badge.configure(text=str(count))

        if count == 0:
            self.sel_pages_label.configure(text="请在左侧选择页面", fg=self.T.TEXT_MUTED)
        else:
            pages_str = "、".join(str(p) for p in sorted(self.selected_pages))
            if len(pages_str) > 40:
                pages_str = pages_str[:37] + "..."
            self.sel_pages_label.configure(
                text=f"第 {pages_str} 页",
                fg=self.T.PRIMARY_DARK)

    def _on_apply(self):
        T = self.T
        page_rotations = {}

        # 优先使用快速输入框的内容
        quick_text = self.quick_entry.get().strip()
        if quick_text:
            for token in quick_text.split():
                if ":" not in token:
                    continue
                try:
                    p, a = token.split(":")
                    pi = int(p)
                    ai = int(a) % 360
                    if ai in (0, 90, 180, 270):
                        page_rotations[pi] = ai
                except ValueError:
                    continue

            if page_rotations:
                self.dialog.destroy()
                self.on_apply(self.target_file, page_rotations)
                return

        # 否则使用选中的页面 + 旋转按钮
        if not self.selected_pages:
            from tkinter import messagebox
            messagebox.showwarning("未选择页面",
                                   "请在左侧选择要修正的页面，或在快速输入框中输入页码和角度。")
            return

        rotation_map = {
            "ccw90": 270,
            "cw90": 90,
            "rotate180": 180,
            "ccw270": 90,
        }
        angle = rotation_map.get(self.rotation_var.get(), 90)

        for p in self.selected_pages:
            page_rotations[p] = angle

        self.dialog.destroy()
        self.on_apply(self.target_file, page_rotations)

    def _on_close(self):
        if self._pdf_doc:
            self._pdf_doc.close()
            self._pdf_doc = None
        self.dialog.destroy()


