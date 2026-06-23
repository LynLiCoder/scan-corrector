import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog, scrolledtext
import os
import threading
import logging
from core.rotator import PDFRotator
from core import __version__

logger = logging.getLogger(__name__)


class MainWindow:
    def __init__(self, root):
        self.root = root
        self.root.title(f"扫描件智能纠偏工具 v{__version__}")
        self.root.geometry("1000x780")
        self.root.minsize(900, 700)
        self.root.resizable(True, True)

        self.rotator = PDFRotator()
        self.file_list = []
        self.processing = False
        self.worker_thread = None
        self.results_by_file = {}  # 保存每个文件的详细结果用于详情面板

        self.setup_ui()

    def setup_ui(self):
        self.main_frame = ttk.Frame(self.root, padding="10")
        self.main_frame.pack(fill=tk.BOTH, expand=True)

        # 标题
        title_label = ttk.Label(
            self.main_frame,
            text="扫描件智能纠偏工具",
            font=("Helvetica", 16, "bold"),
        )
        title_label.pack(pady=(0, 4))

        subtitle = ttk.Label(
            self.main_frame,
            text="自动检测 PDF 页面方向并旋转。如仍有漏检，使用「手动修正指定页面」按钮。",
            font=("Helvetica", 9),
            foreground="#555",
            justify="center",
        )
        subtitle.pack(pady=(0, 6))

        # ========= 文件选择区 =========
        file_frame = ttk.LabelFrame(
            self.main_frame, text=" 1. 选择 PDF 文件 ", padding=8
        )
        file_frame.pack(fill=tk.X, pady=4)

        btn_row = ttk.Frame(file_frame)
        btn_row.pack(fill=tk.X)

        self.select_btn = ttk.Button(btn_row, text="选择文件…",
                                      command=self.select_files)
        self.select_btn.pack(side=tk.LEFT, padx=4)

        self.select_folder_btn = ttk.Button(btn_row, text="选择文件夹…",
                                             command=self.select_folder)
        self.select_folder_btn.pack(side=tk.LEFT, padx=4)

        self.clear_btn = ttk.Button(btn_row, text="清空列表",
                                     command=self.clear_list)
        self.clear_btn.pack(side=tk.RIGHT, padx=4)

        # 文件列表（只显示文件名 + 状态 + 总页数 + 修正数）
        list_header = ttk.Frame(file_frame)
        list_header.pack(fill=tk.X, pady=(6, 2))

        tree_frame = ttk.Frame(file_frame)
        tree_frame.pack(fill=tk.BOTH, expand=False)

        self.file_tree = ttk.Treeview(
            tree_frame,
            columns=("filename", "status", "pages", "corrected"),
            show="headings",
            height=5,
        )
        self.file_tree.heading("filename", text="文件名")
        self.file_tree.heading("status", text="状态")
        self.file_tree.heading("pages", text="页数")
        self.file_tree.heading("corrected", text="已修正")
        self.file_tree.column("filename", width=380, anchor="w")
        self.file_tree.column("status", width=80, anchor="center")
        self.file_tree.column("pages", width=70, anchor="center")
        self.file_tree.column("corrected", width=80, anchor="center")
        self.file_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        tree_sb = ttk.Scrollbar(tree_frame, orient="vertical",
                                 command=self.file_tree.yview)
        self.file_tree.configure(yscrollcommand=tree_sb.set)
        tree_sb.pack(side=tk.RIGHT, fill=tk.Y)

        self.file_tree.bind("<<TreeviewSelect>>", self._on_tree_select)

        # ========= 操作区 =========
        action_frame = ttk.LabelFrame(
            self.main_frame, text=" 2. 执行操作 ", padding=8
        )
        action_frame.pack(fill=tk.X, pady=4)

        action_row = ttk.Frame(action_frame)
        action_row.pack(fill=tk.X)

        self.process_btn = ttk.Button(
            action_row, text="🚀 自动检测并修正",
            command=self.start_processing, state=tk.DISABLED
        )
        self.process_btn.pack(side=tk.LEFT, padx=5, ipadx=6, ipady=4)

        self.analyze_btn = ttk.Button(
            action_row, text="🔍 仅查看检测报告（不修改文件）",
            command=self.start_analysis, state=tk.DISABLED
        )
        self.analyze_btn.pack(side=tk.LEFT, padx=5, ipadx=6, ipady=4)

        self.manual_btn = ttk.Button(
            action_row, text="✏️ 手动修正指定页面",
            command=self.open_manual_dialog, state=tk.DISABLED
        )
        self.manual_btn.pack(side=tk.RIGHT, padx=5, ipadx=6, ipady=4)

        # ========= 进度区 =========
        progress_frame = ttk.Frame(self.main_frame)
        progress_frame.pack(fill=tk.X, pady=(6, 2))

        self.progress_label = ttk.Label(progress_frame, text="就绪")
        self.progress_label.pack(anchor="w")

        self.progress_bar = ttk.Progressbar(progress_frame, mode="determinate",
                                             maximum=100, value=0)
        self.progress_bar.pack(fill=tk.X, pady=(2, 0))

        # ========= 页面详情区 =========
        details_frame = ttk.LabelFrame(
            self.main_frame, text=" 3. 逐页检测结果（可滚动） ", padding=6
        )
        details_frame.pack(fill=tk.BOTH, expand=True, pady=4)

        # 详情顶部：显示当前选中的文件名
        self.details_header = ttk.Label(
            details_frame, text="请选择文件或开始处理后查看。",
            font=("Helvetica", 9, "bold"), foreground="#333"
        )
        self.details_header.pack(anchor="w", padx=2, pady=(0, 4))

        # 可滚动文本区，显示每一页的检测结果
        self.details_text = scrolledtext.ScrolledText(
            details_frame, height=14, width=120, wrap="word",
            font=("Consolas", 9),
        )
        self.details_text.pack(fill=tk.BOTH, expand=True)

        # 标签页分类
        self.details_text.tag_configure("rotate", foreground="#c62828",
                                         background="#ffebee")
        self.details_text.tag_configure("skip", foreground="#ef6c00",
                                        background="#fff8e1")
        self.details_text.tag_configure("ok", foreground="#2e7d32")
        self.details_text.tag_configure("default", foreground="#555")
        self.details_text.tag_configure("header", foreground="#1a237e",
                                        font=("Consolas", 9, "bold"))

        # 状态栏
        self.status_bar = ttk.Label(self.main_frame, text="就绪",
                                     relief=tk.SUNKEN, anchor="w",
                                     font=("Helvetica", 8))
        self.status_bar.pack(fill=tk.X, pady=(4, 0))

    # ==================== 文件列表 ====================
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
                    "", tk.END, values=(os.path.basename(file), "待处理", "-", 0)
                )
                added += 1
        if self.file_list:
            self.process_btn.config(state=tk.NORMAL)
            self.manual_btn.config(state=tk.NORMAL)
            self.analyze_btn.config(state=tk.NORMAL)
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
        self.update_status("列表已清空。")

    def _on_tree_select(self, event=None):
        sel = self.file_tree.selection()
        if not sel:
            return
        idx = self.file_tree.index(sel[0])
        if 0 <= idx < len(self.file_list):
            fp = self.file_list[idx]
            self._render_details_for_file(fp)

    # ==================== 开始处理 / 分析 ====================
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

    # ==================== 进度回调（在工作线程） ====================
    def _on_progress(self, file_path, page_index, total_pages, detail):
        # 计算整体进度
        try:
            file_idx = self.file_list.index(file_path)
        except ValueError:
            file_idx = 0
        total_files = len(self.file_list) if self.file_list else 1
        # 每个文件均分一段进度
        per_file_frac = 1.0 / total_files
        page_frac = (page_index + 1) / total_pages if total_pages > 0 else 0
        overall = (file_idx + page_frac) * 100.0
        overall = min(100.0, overall)

        def update_gui():
            if not self.processing:
                return
            self.progress_bar["value"] = overall
            short = os.path.basename(file_path)
            self.progress_label.config(
                text=f"正在处理：{short}  第 {page_index + 1}/{total_pages} 页 ({overall:.0f}%)"
            )
            # 追加到详情（只追加当前文件）
            self._append_detail_line(file_path, detail, total_pages)

        self.root.after(0, update_gui)

    def _append_detail_line(self, file_path, detail, total_pages):
        # 直接实时写入当前文件的详情区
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
                    f"  第{page:>3}页   ✅ 旋转{angle:>3}°    "
                    f"置信度 {conf:>5.2f}%    方法: {method}\n",
                    "rotate")
            elif skipped:
                self.details_text.insert(
                    tk.END,
                    f"  第{page:>3}页   ⚠ 检测{angle:>3}° 已跳过 "
                    f"(置信度 {conf:>5.2f}%)  方法: {method}\n",
                    "skip")
            else:
                self.details_text.insert(
                    tk.END,
                    f"  第{page:>3}页   OK 方向正确               "
                    f"置信度 {conf:>5.2f}%    方法: {method}\n",
                    "ok")
            self.details_text.see(tk.END)
            self.details_text.configure(state="disabled")
        except Exception as e:
            logger.debug("详情区写入异常: %s", e)

    # ==================== 开始/结束处理 状态管理 ====================
    def _begin_processing(self):
        self.processing = True
        self.process_btn.config(state=tk.DISABLED)
        self.manual_btn.config(state=tk.DISABLED)
        self.analyze_btn.config(state=tk.DISABLED)
        self.progress_bar["value"] = 0
        self.progress_label.config(text="准备中…")
        # 清空详情区
        self._active_files_tracked = {}
        self.details_text.configure(state="normal")
        self.details_text.delete("1.0", tk.END)
        self.details_text.insert(tk.END,
            "正在处理中，本区域实时显示逐页检测结果。\n", "header")
        self.details_text.configure(state="disabled")

    def _end_processing(self, final_message="处理完成！"):
        self.processing = False
        self.process_btn.config(state=tk.NORMAL)
        self.manual_btn.config(state=tk.NORMAL)
        self.analyze_btn.config(state=tk.NORMAL)
        self.progress_label.config(text=final_message)
        self.update_status(final_message)

    # ==================== 处理完成，更新 UI ====================
    def _post_process(self, results, is_analysis=False):
        # 更新列表
        for i, result in enumerate(results):
            if i >= len(self.file_tree.get_children()):
                break
            item_id = self.file_tree.get_children()[i]
            fname = os.path.basename(result["input_path"])
            if result.get("success"):
                status = "完成" if not is_analysis else "分析完毕"
                pages = result.get("total_pages", 0)
                corrected = result.get("corrected_pages", 0)
            else:
                status = "失败"
                pages = "-"
                corrected = 0
            self.file_tree.item(item_id, values=(fname, status, pages, corrected))

        # 保存结果用于详情浏览
        for result in results:
            self.results_by_file[result["input_path"]] = result

        # 默认显示第一个文件的完整详情（重新渲染为更易读的格式）
        if results:
            self._render_details_for_file(results[0]["input_path"])

        # 生成报告 + 弹窗
        try:
            self._save_reports(results,
                               "analysis_report" if is_analysis else "processing_report")
        except Exception as e:
            logger.warning("报告生成失败: %s", e)

        success_count = sum(1 for r in results if r.get("success"))
        total_corrected = sum(r.get("corrected_pages", 0) for r in results)

        msg = (f"处理 {len(results)} 个文件，成功 {success_count} 个。\n"
               f"共自动修正 {total_corrected} 页。\n\n"
               "如有页面仍方向不正，可点击右上「手动修正指定页面」。")
        self.root.after(0, lambda: self._show_completion(msg))

    def _show_completion(self, msg):
        self._end_processing(msg)
        messagebox.showinfo("完成", msg)

    # ==================== 详情区渲染（点击文件列表） ====================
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
                "尚未处理该文件。请点击「自动检测并修正」后查看。\n",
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
                    f"  第{page:>3}页   ✅ 已旋转 {corr}°     "
                    f"置信度 {conf:>5.2f}%    方法: {method}\n",
                    "rotate")
            elif skipped:
                self.details_text.insert(
                    tk.END,
                    f"  第{page:>3}页   ⚠ 检测{angle}°  已跳过（置信度 {conf:>5.2f}% < 阈值） "
                    f"方法: {method}\n",
                    "skip")
            else:
                self.details_text.insert(
                    tk.END,
                    f"  第{page:>3}页   OK 方向正确               "
                    f"置信度 {conf:>5.2f}%    方法: {method}\n",
                    "ok")

        # 末尾提示行
        self.details_text.insert(tk.END, "\n" + "-" * 90 + "\n")
        skipped_pages = [d for d in details if d.get("skipped")]
        rotated_pages = [d for d in details if d.get("rotated")]
        if skipped_pages:
            hint = (f"提示：有 {len(skipped_pages)} 页被标记「跳过」"
                    f"（页号: {', '.join(str(p['page']) for p in skipped_pages)}）。\n"
                    f"如果它们确实方向不正，可点右上「手动修正指定页面」。")
            self.details_text.insert(tk.END, hint + "\n", "skip")
        if not rotated_pages and not skipped_pages:
            self.details_text.insert(
                tk.END,
                "本文件所有页检测为正向，无需修改。\n", "ok")

        self.details_text.configure(state="disabled")

    # ==================== 手动修正对话框 ====================
    def open_manual_dialog(self):
        if not self.file_list:
            return

        # 选择文件
        if len(self.file_list) == 1:
            target_file = self.file_list[0]
        else:
            top = tk.Toplevel(self.root)
            top.title("选择 PDF")
            top.geometry("420x320")
            top.transient(self.root)
            top.grab_set()
            ttk.Label(top, text="请选择要手动修正的 PDF：", padding=6).pack()

            lb = tk.Listbox(top, height=10)
            for fp in self.file_list:
                lb.insert(tk.END, os.path.basename(fp))
            lb.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
            lb.select_set(0)

            chosen = {}

            def on_ok():
                sel = lb.curselection()
                if sel:
                    chosen["file"] = self.file_list[sel[0]]
                top.destroy()

            ttk.Button(top, text="确定", command=on_ok).pack(pady=6)
            self.root.wait_window(top)
            target_file = chosen.get("file")

        if not target_file:
            return

        # 输入页:角度映射
        raw = simpledialog.askstring(
            "手动修正",
            "请输入要手动旋转的页面和角度（用空格分隔）：\n\n"
            "格式：页码:角度     角度仅支持 0 / 90 / 180 / 270\n\n"
            "示例：7:90 15:180 23:270\n",
            parent=self.root,
        )
        if not raw:
            return

        page_rotations = {}
        invalid_lines = []
        for token in raw.split():
            if ":" not in token:
                invalid_lines.append(token)
                continue
            try:
                p, a = token.split(":")
                pi = int(p)
                ai = int(a) % 360
                if ai not in (0, 90, 180, 270):
                    invalid_lines.append(token)
                    continue
                page_rotations[pi] = ai
            except ValueError:
                invalid_lines.append(token)

        if not page_rotations:
            messagebox.showerror("输入错误",
                                 f"未能解析出有效的页面和角度。\n收到：{raw}")
            return

        confirm = messagebox.askyesno(
            "确认",
            f"将对 {os.path.basename(target_file)}\n"
            f"应用以下手动修正：\n"
            + "\n".join(f"  第 {p} 页 → {a}°" for p, a in sorted(page_rotations.items()))
            + "\n\n继续？"
        )
        if not confirm:
            return

        self._begin_processing()

        def worker():
            result = self.rotator.process_file_manual(target_file, page_rotations)
            # 更新该文件在列表里的状态
            for idx, fp in enumerate(self.file_list):
                if fp == target_file and idx < len(self.file_tree.get_children()):
                    item_id = self.file_tree.get_children()[idx]
                    if result.get("success"):
                        self.file_tree.item(item_id, values=(
                            os.path.basename(target_file),
                            "已手动修正",
                            result.get("total_pages", "-"),
                            result.get("corrected_pages", 0),
                        ))
                    else:
                        self.file_tree.item(item_id, values=(
                            os.path.basename(target_file), "失败", "-", 0))

            # 将手动结果写入 results_by_file，方便点击列表查看
            self.results_by_file[target_file] = result
            # 保存报告
            try:
                self._save_reports([result], "manual_report")
            except Exception as e:
                logger.warning("手动修正报告生成失败: %s", e)

            # 详情区刷新
            self.root.after(0,
                lambda: self._render_details_for_file(target_file))

            msg = (f"手动修正完成。\n输出文件：{result.get('output_path','')}\n"
                   f"共修改 {result.get('corrected_pages',0)} 页。"
                   if result.get("success")
                   else f"修正失败：{result.get('message','未知错误')}")
            self.root.after(0, lambda: self._show_completion(msg))

        self.worker_thread = threading.Thread(target=worker, daemon=True)
        self.worker_thread.start()

    # ==================== 报告保存 ====================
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
