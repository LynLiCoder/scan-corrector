"""
PDF 批处理调度器。

负责 PDF 页面的批量检测、旋转执行、并行调度，以及 JSON/Excel 报告生成。

主要入口：
  - PDFRotator.process_file()       → 自动处理全文件
  - PDFRotator.process_file_manual()  → 手动指定页面旋转
  - PDFRotator.analyze_file()         → 只读分析（不修改文件）
"""
import os
import json
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import datetime
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill
import logging

logger = logging.getLogger(__name__)


class PDFRotator:
    def __init__(self):
        self.process_log = []

    @staticmethod
    def make_output_path(input_path, suffix="_corrected", output_dir=None):
        """Generate a non-overwriting output path."""
        source_dir = os.path.dirname(input_path)
        target_dir = output_dir if output_dir is not None else source_dir
        filename = os.path.basename(input_path)
        base, ext = os.path.splitext(filename)

        if not base.endswith(suffix):
            base = f"{base}{suffix}"

        candidate = os.path.join(target_dir, f"{base}{ext}")
        index = 2
        while os.path.exists(candidate):
            candidate = os.path.join(target_dir, f"{base}_{index}{ext}")
            index += 1

        return candidate

    # ============================================================
    # 自动检测 + 自动修正
    # ============================================================

    def process_file(self, input_path, output_path=None,
                     confidence_threshold=0.3, progress_cb=None,
                     parallel=True, max_workers=8):
        """
        自动检测每个页面方向并旋转。

        默认置信度阈值 0.3% — 有信号即认真评估。

        progress_cb(file_path, page_index, total_pages, latest_detail)
          可选回调，用于实时显示进度。
          page_index 始终是真实页码顺序 (0, 1, 2, ...)，不会乱序。

        parallel: 是否启用多线程并行检测（默认 True，页面>=2时生效）
        max_workers: 并行线程数（默认 4）
        """
        from .pdf_handler import PDFHandler
        from .orientation import OrientationDetector

        handler = PDFHandler()
        detector = OrientationDetector()

        doc = handler.open_pdf(input_path)
        if doc is None:
            return {
                "success": False,
                "message": "无法打开PDF文件",
                "details": []
            }

        page_count = handler.get_page_count(doc)

        if parallel and page_count > 1:
            return self._process_parallel(
                doc, handler, detector, input_path, output_path,
                page_count, confidence_threshold, progress_cb, max_workers,
                save_output=True
            )
        else:
            return self._process_sequential(
                doc, handler, detector, input_path, output_path,
                page_count, confidence_threshold, progress_cb,
                save_output=True
            )

    def analyze_file(self, input_path, confidence_threshold=0.3,
                     progress_cb=None, parallel=True, max_workers=8):
        """检测页面方向并返回报告，不旋转或保存 PDF。"""
        from .pdf_handler import PDFHandler
        from .orientation import OrientationDetector

        handler = PDFHandler()
        detector = OrientationDetector()
        doc = handler.open_pdf(input_path)
        if doc is None:
            return {
                "success": False,
                "message": "无法打开PDF文件",
                "input_path": input_path,
                "output_path": None,
                "details": [],
            }

        page_count = handler.get_page_count(doc)
        if parallel and page_count > 1:
            return self._process_parallel(
                doc, handler, detector, input_path, None,
                page_count, confidence_threshold, progress_cb, max_workers,
                save_output=False
            )
        return self._process_sequential(
            doc, handler, detector, input_path, None,
            page_count, confidence_threshold, progress_cb,
            save_output=False
        )

    # ============================================================
    # 辅助：从检测结果构建修正条目
    # ============================================================
    def _build_correction_entry(self, result, confidence_threshold):
        detected_angle = result["angle"]
        confidence = result["confidence"]
        is_landscape = result["is_landscape"]
        method = result.get("method", "unknown")

        if detected_angle != 0 and confidence >= confidence_threshold:
            correction_angle = detected_angle % 360
            return {
                "page": 0,  # 占位，调用方填充
                "detected_angle": detected_angle,
                "correction_angle": correction_angle,
                "confidence": round(confidence, 2),
                "is_landscape": is_landscape,
                "method": method,
                "rotated": True,
            }
        elif detected_angle != 0 and confidence > 0:
            return {
                "page": 0,
                "detected_angle": detected_angle,
                "correction_angle": 0,
                "confidence": round(confidence, 2),
                "is_landscape": is_landscape,
                "method": method,
                "skipped": True,
                "rotated": False,
                "reason": (
                    f"检测到{detected_angle}°但置信度{round(confidence,2)}% "
                    f"低于阈值{confidence_threshold}% — 建议用手动修正模式验证"
                ),
            }
        else:
            return {
                "page": 0,
                "detected_angle": 0,
                "correction_angle": 0,
                "confidence": round(confidence, 2),
                "is_landscape": is_landscape,
                "method": method,
                "rotated": False,
            }

    # ============================================================
    # 辅助：构建统一返回结果
    # ============================================================
    def _build_result(self, success, input_path, output_path, page_count,
                      rotated_pages, confidence_threshold, corrections):
        return {
            "success": success,
            "input_path": input_path,
            "output_path": output_path,
            "total_pages": page_count,
            "corrected_pages": len(rotated_pages),
            "rotated_pages": rotated_pages,
            "confidence_threshold": confidence_threshold,
            "details": corrections,
        }

    # ============================================================
    # 串行处理（单页或显式指定 parallel=False 时使用）
    # ============================================================
    def _process_sequential(self, doc, handler, detector, input_path,
                            output_path, page_count, confidence_threshold,
                            progress_cb, save_output=True):
        corrections = []
        rotated_pages = []

        for page_num in range(page_count):
            image = handler.page_to_image(doc, page_num)
            result = detector.detect_orientation(image)

            correction = self._build_correction_entry(result, confidence_threshold)
            correction["page"] = page_num + 1
            corrections.append(correction)

            if correction.get("rotated") and correction.get("correction_angle", 0) != 0:
                if save_output:
                    handler.rotate_page(doc, page_num, correction["correction_angle"])
                rotated_pages.append(page_num + 1)

            if progress_cb is not None:
                try:
                    progress_cb(input_path, page_num, page_count, correction)
                except Exception as e:
                    logger.debug("进度回调异常: %s", e)

        success = True
        if save_output:
            if output_path is None:
                output_path = self.make_output_path(input_path)
            success = handler.save_pdf(doc, output_path)
        else:
            output_path = None
        handler.close_pdf(doc)

        return self._build_result(
            success, input_path, output_path, page_count,
            rotated_pages, confidence_threshold, corrections
        )

    # ============================================================
    # 并行处理（默认模式，页面>=2时自动启用）
    # ============================================================
    def _process_parallel(self, doc, handler, detector, input_path,
                          output_path, page_count, confidence_threshold,
                          progress_cb, max_workers, save_output=True):
        """
        并行检测方向，修复点：
        1. _detect_one 捕获所有异常，future 不会抛异常
        2. as_completed + timeout 避免某页 Tesseract 死锁导致永远卡住
        3. 进度回调实时触发，传真实页码 page_num（不乱序显示）
        """
        corrections = [None] * page_count
        rotated_pages = []
        # ------ Stage 1: bounded rendering + parallel orientation detection ------
        # v1.7.9: keep at most max_workers*2 rendered page images in memory.
        DETECT_TIMEOUT = 120
        corrections = [None] * page_count
        results_buffer = {}
        next_expected = 0
        timed_out_pages = set()

        def _emit_pending():
            nonlocal next_expected
            while next_expected in results_buffer:
                corr = results_buffer.pop(next_expected)
                if progress_cb is not None:
                    try:
                        progress_cb(input_path, next_expected,
                                    page_count, corr)
                    except Exception as e:
                        logger.debug("progress callback failed: %s", e)
                next_expected += 1

        def _detect_one(page_num, image):
            try:
                result = detector.detect_orientation(image)
                return page_num, result
            except Exception as e:
                return page_num, {
                    "angle": 0,
                    "confidence": 0.0,
                    "is_landscape": False,
                    "method": f"error:{type(e).__name__}",
                }

        executor = ThreadPoolExecutor(max_workers=max_workers)
        pending = set()
        futures = {}
        next_to_submit = 0
        max_pending = max(1, max_workers * 2)

        def _submit_next():
            nonlocal next_to_submit
            if next_to_submit >= page_count:
                return False
            page_num = next_to_submit
            image = handler.page_to_image(doc, page_num)
            future = executor.submit(_detect_one, page_num, image)
            futures[future] = page_num
            pending.add(future)
            next_to_submit += 1
            return True

        try:
            while len(pending) < max_pending and _submit_next():
                pass

            while pending:
                done, _ = wait(
                    pending,
                    timeout=DETECT_TIMEOUT,
                    return_when=FIRST_COMPLETED,
                )
                if not done:
                    logger.debug("parallel detection timed out; skipping remaining pages")
                    break

                for future in done:
                    pending.discard(future)
                    page_num = futures[future]
                    try:
                        p_num, result = future.result(timeout=5)
                    except Exception:
                        p_num = page_num
                        result = {
                            "angle": 0, "confidence": 0.0,
                            "is_landscape": False,
                            "method": "future_error",
                        }
                    correction = self._build_correction_entry(
                        result, confidence_threshold)
                    correction["page"] = p_num + 1
                    corrections[p_num] = correction
                    results_buffer[p_num] = correction
                    _emit_pending()

                    while len(pending) < max_pending and _submit_next():
                        pass

            # 处理未完成的 future（超时）
            for future in pending:
                page_num = futures[future]
                timed_out_pages.add(page_num)
                correction = {
                    "page": page_num + 1,
                    "detected_angle": 0,
                    "correction_angle": 0,
                    "confidence": 0.0,
                    "is_landscape": False,
                    "method": "timeout_skipped",
                    "rotated": False,
                    "skipped": True,
                    "reason": f"第{page_num + 1}页检测超时，已跳过",
                }
                corrections[page_num] = correction
                results_buffer[page_num] = correction

            # 超时页也按顺序排列发出（此时 next_expected 可能已跳过超时页）
            _emit_pending()
            # 如果还有未发出的（如超时页在中间），直接按页码顺序补发
            all_pending = sorted(results_buffer.keys())
            for pn in all_pending:
                corr = results_buffer.pop(pn)
                if progress_cb is not None:
                    try:
                        progress_cb(input_path, pn, page_count, corr)
                    except Exception as e:
                        logger.debug("进度回调异常(补发): %s", e)
                next_expected = pn + 1
            _emit_pending()
        finally:
            for future in pending:
                future.cancel()
            executor.shutdown(wait=False, cancel_futures=True)

        # ------ 阶段3: 应用旋转（串行，修改PDF元数据）------
        for page_num in range(page_count):
            correction = corrections[page_num]
            if correction is None:
                continue
            if correction.get("rotated") and correction.get("correction_angle", 0) != 0:
                if save_output:
                    handler.rotate_page(doc, page_num, correction["correction_angle"])
                rotated_pages.append(page_num + 1)

        # ------ 阶段4: 保存PDF -------
        success = True
        if save_output:
            if output_path is None:
                output_path = self.make_output_path(input_path)
            success = handler.save_pdf(doc, output_path)
        else:
            output_path = None
        handler.close_pdf(doc)

        return self._build_result(
            success, input_path, output_path, page_count,
            rotated_pages, confidence_threshold, corrections
        )

    # ============================================================
    # 手动指定页面修正（终极手段，当自动检测失败时使用）
    # ============================================================

    def process_file_manual(self, input_path, page_rotations,
                            output_path=None):
        """
        手动指定特定页面的旋转角度。

        参数:
            input_path: 输入 PDF 路径
            page_rotations: dict，键为页面编号(从1开始)，值为旋转角度(0/90/180/270)
                            例如: {9: 90, 20: 180, 21: 90, 26: 270}
            output_path: 输出路径，默认自动命名

        返回:
            同 process_file 的结构
        """
        from .pdf_handler import PDFHandler

        handler = PDFHandler()

        doc = handler.open_pdf(input_path)
        if doc is None:
            return {
                "success": False,
                "message": "无法打开PDF文件",
                "details": []
            }

        page_count = handler.get_page_count(doc)
        corrections = []
        rotated_pages = []

        for page_str, angle in page_rotations.items():
            try:
                page_num = int(page_str) - 1  # 转换为 0-based
            except (ValueError, TypeError):
                continue
            if page_num < 0 or page_num >= page_count:
                continue

            angle_normalized = int(angle) % 360
            if angle_normalized not in (0, 90, 180, 270):
                continue

            if angle_normalized == 0:
                # 0° 不做任何操作，但在报告中标记
                corrections.append({
                    "page": page_num + 1,
                    "detected_angle": 0,
                    "correction_angle": 0,
                    "confidence": 100.0,
                    "method": "manual_0deg_no_change",
                })
                continue

            handler.rotate_page(doc, page_num, angle_normalized)
            rotated_pages.append(page_num + 1)
            corrections.append({
                "page": page_num + 1,
                "detected_angle": angle_normalized,
                "correction_angle": angle_normalized,
                "confidence": 100.0,
                "method": "manual",
            })

        if output_path is None:
            output_path = self.make_output_path(input_path, suffix="_manual")

        success = handler.save_pdf(doc, output_path)
        handler.close_pdf(doc)

        return {
            "success": success,
            "input_path": input_path,
            "output_path": output_path,
            "total_pages": page_count,
            "corrected_pages": len(rotated_pages),
            "rotated_pages": rotated_pages,
            "details": corrections,
        }

    # ============================================================
    # 批处理
    # ============================================================

    def process_files(self, file_paths, output_dir=None,
                      confidence_threshold=0.3, progress_cb=None):
        results = []

        for file_path in file_paths:
            if not os.path.exists(file_path):
                results.append({
                    "success": False,
                    "input_path": file_path,
                    "message": "文件不存在"
                })
                continue

            if output_dir is not None:
                output_path = self.make_output_path(file_path, output_dir=output_dir)
            else:
                output_path = None

            result = self.process_file(file_path, output_path,
                                       confidence_threshold, progress_cb)
            results.append(result)

            log_entry = {
                "timestamp": datetime.now().isoformat(),
                "input_path": file_path,
                "output_path": result.get("output_path"),
                "success": result.get("success"),
                "total_pages": result.get("total_pages", 0),
                "corrected_pages": result.get("corrected_pages", 0),
            }
            self.process_log.append(log_entry)

        return results

    # ============================================================
    # 报告生成
    # ============================================================

    def generate_report_json(self, results, output_path):
        report = {
            "generated_at": datetime.now().isoformat(),
            "total_files": len(results),
            "success_count": sum(1 for r in results if r.get("success")),
            "failed_count": sum(1 for r in results if not r.get("success")),
            "total_pages": sum(r.get("total_pages", 0) for r in results),
            "total_corrected": sum(r.get("corrected_pages", 0) for r in results),
            "results": results
        }

        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)

        return report

    def generate_report_excel(self, results, output_path):
        wb = Workbook()
        ws = wb.active
        ws.title = "处理报告"

        headers = ["序号", "文件名", "状态", "总页数", "修正页数", "输出路径", "备注"]
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = Font(bold=True)
            cell.alignment = Alignment(horizontal="center")
            cell.fill = PatternFill(
                start_color="D3D3D3", end_color="D3D3D3", fill_type="solid"
            )

        for row, result in enumerate(results, 2):
            filename = os.path.basename(result.get("input_path", ""))
            status = "成功" if result.get("success") else "失败"
            total_pages = result.get("total_pages", 0)
            corrected_pages = result.get("corrected_pages", 0)
            output_path_val = result.get("output_path", "")
            message = result.get("message", "")

            ws.cell(row=row, column=1, value=row - 1)
            ws.cell(row=row, column=2, value=filename)
            ws.cell(row=row, column=3, value=status)
            ws.cell(row=row, column=4, value=total_pages)
            ws.cell(row=row, column=5, value=corrected_pages)
            ws.cell(row=row, column=6, value=output_path_val)
            ws.cell(row=row, column=7, value=message)

        for col in range(1, len(headers) + 1):
            ws.column_dimensions[chr(64 + col)].width = 20

        wb.save(output_path)
        return True
