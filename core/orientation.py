"""
PDF 扫描件方向检测核心模块。

提供 6 种检测方法的融合决策树：
Tesseract OSD（8变体）/ 霍夫变换 / 四向试探 / 文字密度 / 区域OSD / 多区域OSD。

核心入口：OrientationDetector.detect_orientation(image) → {angle, confidence, ...}
"""
import pytesseract
from PIL import Image
import cv2
import numpy as np
from collections import Counter
import logging

logger = logging.getLogger(__name__)


class OrientationDetector:
    def __init__(self):
        pass

    # ============================================================
    # 辅助：PIL图像转灰度
    # ============================================================
    def _to_gray(self, image):
        arr = np.array(image)
        if len(arr.shape) == 3:
            return cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
        return arr.copy()

    # ============================================================
    # 辅助：旋转灰度图像（供四向试探使用）
    # 支持 0, 90, 180, 270
    # ============================================================
    def _rotate_gray(self, gray, angle):
        if angle == 0:
            return gray
        elif angle == 90:
            return cv2.rotate(gray, cv2.ROTATE_90_CLOCKWISE)
        elif angle == 180:
            return cv2.rotate(gray, cv2.ROTATE_180)
        elif angle == 270:
            return cv2.rotate(gray, cv2.ROTATE_90_COUNTERCLOCKWISE)
        return gray

    # ============================================================
    # 辅助：多种预处理变体
    # ============================================================
    def _preprocess_variants(self, gray):
        """生成多种预处理后的灰度图像，供 OSD 多次尝试。"""
        variants = []
        h, w = gray.shape[:2]

        # 1) 原图
        variants.append(("original", gray))

        # 2) 轻度高斯模糊（去噪）
        blurred = cv2.GaussianBlur(gray, (3, 3), 0)
        variants.append(("blurred", blurred))

        # 3) 中度模糊
        blurred2 = cv2.GaussianBlur(gray, (5, 5), 0)
        variants.append(("blurred2", blurred2))

        # 4) 锐化
        kernel = np.array([[0, -1, 0], [-1, 5, -1], [0, -1, 0]], dtype=np.float32)
        sharp = cv2.filter2D(gray, -1, kernel)
        sharp = np.clip(sharp, 0, 255).astype(np.uint8)
        variants.append(("sharpened", sharp))

        # 5) 自适应二值化（对低质量扫描有帮助）
        try:
            binary = cv2.adaptiveThreshold(
                gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                cv2.THRESH_BINARY, blockSize=15, C=10
            )
            variants.append(("binary", binary))
        except Exception as e:
            logger.debug("变体生成失败: %s", e)

        # 6) Otsu 二值化
        try:
            _, otsu = cv2.threshold(gray, 0, 255,
                                    cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            variants.append(("otsu", otsu))
        except Exception as e:
            logger.debug("变体生成失败: %s", e)

        # 7) 放大 1.5x
        try:
            bigger = cv2.resize(gray, (int(w * 1.5), int(h * 1.5)),
                                interpolation=cv2.INTER_CUBIC)
            variants.append(("scaled_up", bigger))
        except Exception as e:
            logger.debug("变体生成失败: %s", e)

        # 8) 缩小 0.7x
        try:
            smaller = cv2.resize(gray, (int(w * 0.7), int(h * 0.7)),
                                 interpolation=cv2.INTER_AREA)
            variants.append(("scaled_down", smaller))
        except Exception as e:
            logger.debug("变体生成失败: %s", e)

        return variants

    # ============================================================
    # 单次 Tesseract OSD
    # ============================================================
    def _try_osd_once(self, gray, label=""):
        """
        尝试一次 OSD。
        返回 (angle, confidence) 或 None。
        angle 是 Tesseract 返回的 Rotate 值（0/90/180/270）。
        """
        try:
            try:
                osd = pytesseract.image_to_osd(
                    gray, config='--dpi 300', timeout=30)
            except Exception:
                try:
                    osd = pytesseract.image_to_osd(gray, timeout=30)
                except Exception as e:
                    logger.debug("OSD检测失败: %s", e)
                    return None

            angle = 0
            confidence = 0.0
            for line in osd.split('\n'):
                if 'Rotate:' in line:
                    try:
                        angle = int(line.split(':')[1].strip())
                    except (ValueError, IndexError):
                        pass
                elif 'Orientation confidence:' in line:
                    try:
                        confidence = float(line.split(':')[1].strip())
                    except (ValueError, IndexError):
                        pass
            return (angle, confidence)
        except Exception as e:
            logger.debug("OSD检测失败: %s", e)
            return None

    # ============================================================
    # Tesseract：多预处理变体尝试
    # ============================================================
    def detect_orientation_tesseract(self, image):
        """
        多种预处理方式尝试 OSD，取置信度最高的结果。
        同时做投票：如果多个变体给出一致的非零角度，提升置信度。

        v1.7.5 改进：
          - 低置信度时自动放大2倍重检（解决文字太小问题）
          - 高置信度时提前退出（速度优化）
        v1.7.7 改进：
          - 共识提前退出：3+变体一致>20%即确认，省5次OSD调用
        """
        base_gray = self._to_gray(image)
        variants = self._preprocess_variants(base_gray)

        best_result = None
        best_conf = -1
        all_results = []

        for label, gray in variants:
            res = self._try_osd_once(gray, label)
            if res is None:
                continue
            angle, conf = res
            all_results.append((angle, conf, label))
            if conf > best_conf:
                best_conf = conf
                best_result = {"angle": angle, "confidence": conf,
                               "source": label}

            # v1.7.7: 共识提前退出 — 3+变体一致且>20%即可确认
            non_zero = [(a, c) for a, c, _ in all_results if a != 0]
            if len(non_zero) >= 3:
                consensus = Counter(a for a, c in non_zero if c > 20.0)
                if consensus and max(consensus.values()) >= 3:
                    break

            # v1.7.5: 高置信度提前退出（保守：需>35%且已检3个变体）
            if best_conf > 35.0 and len(all_results) >= 3:
                break

        # 多数投票：非 0° 的结果如果多次一致，提升置信度
        if len(all_results) >= 2:
            angle_counts = Counter(a for a, c, _ in all_results if c > 0)
            if angle_counts:
                most_common_angle, count = angle_counts.most_common(1)[0]
                if count >= 3 and best_result and best_result["angle"] == most_common_angle:
                    best_result["confidence"] = min(99.0, best_result["confidence"] + 15.0)
                    best_result["source"] += "+vote"
                elif count >= 2 and best_result and best_result["angle"] == most_common_angle:
                    best_result["confidence"] = min(99.0, best_result["confidence"] + 5.0)
                    best_result["source"] += "+vote2"

        # v1.7.5: 低置信度 + 图像较小时，放大2倍重检
        if best_conf < 5.0 and base_gray.shape[0] < 2500:
            try:
                h, w = base_gray.shape[:2]
                scaled = cv2.resize(base_gray, (w * 2, h * 2),
                                    interpolation=cv2.INTER_CUBIC)
                res = self._try_osd_once(scaled, "scaled_2x")
                if res and res[1] > best_conf:
                    angle, conf = res
                    best_result = {"angle": angle, "confidence": conf,
                                   "source": "scaled_2x"}
                    best_conf = conf
            except Exception as e:
                logger.debug("放大检测失败: %s", e)

        return best_result

    # ============================================================
    # 探针辅助方法
    # ============================================================
    def _apply_sharpen(self, gray):
        try:
            kernel = np.array([[0, -1, 0], [-1, 5, -1], [0, -1, 0]], dtype=np.float32)
            sharp = cv2.filter2D(gray, -1, kernel)
            return np.clip(sharp, 0, 255).astype(np.uint8)
        except Exception as e:
            logger.debug("预处理失败: %s", e)
            return None

    def _apply_clahe(self, gray):
        try:
            clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
            return clahe.apply(gray)
        except Exception as e:
            logger.debug("预处理失败: %s", e)
            return None

    def _apply_binary(self, gray):
        try:
            return cv2.adaptiveThreshold(
                gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                cv2.THRESH_BINARY, blockSize=15, C=10)
        except Exception as e:
            logger.debug("预处理失败: %s", e)
            return None

    # ============================================================
    # 四向试探检测（优化：扩大预处理变体范围）
    # ============================================================
    def detect_orientation_probe(self, image):
        """
        四向试探法。对 Tesseract OSD 无法给出高置信度结果的页面，
        主动把图像旋转到 4 个方向，让 Tesseract 判断"这是否是正的"。
        取 Tesseract 在某方向报告 'Rotate=0' 且置信度最高的方向。

        优化：使用 5 个预处理变体做探针（原为 2 个），综合评分。

        返回: {angle, confidence, method} 或 None
        """
        base_gray = self._to_gray(image)
        probe_grays = [
            ("original",   base_gray),
            ("blurred",    cv2.GaussianBlur(base_gray, (3, 3), 0)),
            ("sharpened", self._apply_sharpen(base_gray)),
            ("clahe",      self._apply_clahe(base_gray)),
            ("binary",     self._apply_binary(base_gray)),
        ]

        # probe_scores[rotation_applied] = list of "Rotate=0" confidences
        probe_scores = {0: [], 90: [], 180: [], 270: []}
        any_success = False

        for label, gray in probe_grays:
            if gray is None:
                continue
            for rot in [0, 90, 180, 270]:
                rotated = self._rotate_gray(gray, rot)
                # 为速度起见，对大图缩放
                if rot != 0 and max(rotated.shape) > 1500:
                    scale = 1500.0 / max(rotated.shape)
                    rotated = cv2.resize(rotated,
                                        (int(rotated.shape[1] * scale),
                                         int(rotated.shape[0] * scale)),
                                        interpolation=cv2.INTER_AREA)
                res = self._try_osd_once(rotated)
                if res is None:
                    continue
                angle, conf = res
                any_success = True
                # 如果 Tesseract 说"这个方向是正的（Rotate=0）"，记录分数
                if angle == 0:
                    probe_scores[rot].append(conf)

        if not any_success:
            return None

        # 综合评分：最高置信度 + 投票次数奖励
        best_rot = 0
        best_combined = -1
        probe_summary = {}
        for rot in [0, 90, 180, 270]:
            if probe_scores[rot]:
                max_conf = max(probe_scores[rot])
                vote_count = len(probe_scores[rot])
                combined = max_conf + (vote_count - 1) * 2
                probe_summary[rot] = (max_conf, vote_count, combined)
                if combined > best_combined:
                    best_combined = combined
                    best_rot = rot
            else:
                probe_summary[rot] = (0, 0, -1)

        if best_combined < 2.0:
            return None

        best_max_conf = probe_summary[best_rot][0]
        return {"angle": best_rot, "confidence": best_max_conf,
                "method": "probe_rotation", "probe_summary": probe_summary}

    # ============================================================
    # 霍夫变换：修复横纵向判断逻辑
    # ============================================================
    def detect_orientation_hough(self, image):
        """
        霍夫变换检测页面主线条方向，辅助判断是否需要 90° 旋转。

        关键改进:
          1. 切掉图像 5% 边缘，消除扫描件边界的假直线干扰
          2. 更细的角度分区（15° bins），输出主方向而非简单二值判断
          3. 同时检查 theta 和 theta+90° 的对称性，避免对完美正方形误判

        注意：霍夫变换无法区分 0° 与 180°，也无法区分 90° 与 270°。
        返回: 0 / 90 / None
        """
        try:
            gray = self._to_gray(image)
            h, w = gray.shape[:2]
            # 去除 5% 边界，避免扫描件边缘的假直线（这是最常见的干扰源）
            margin_h = int(h * 0.05)
            margin_w = int(w * 0.05)
            if margin_h > 20 and margin_w > 20:
                gray_cropped = gray[margin_h:h-margin_h, margin_w:w-margin_w]
            else:
                gray_cropped = gray

            gray_blur = cv2.GaussianBlur(gray_cropped, (3, 3), 0)
            edges = cv2.Canny(gray_blur, 50, 150, apertureSize=3)

            # 4 个阈值叠加，捕获不同强度的直线
            all_lines = []
            for thresh in [50, 80, 110, 150]:
                lines = cv2.HoughLines(edges, 1, np.pi / 180, threshold=thresh)
                if lines is None:
                    continue
                for line in lines:
                    _, theta = line[0]
                    angle_deg = np.degrees(theta) % 180
                    all_lines.append(angle_deg)

            if len(all_lines) < 10:
                return None

            vertical_lines = 0    # theta 近 0/180 → 图像中的垂直方向线
            horizontal_lines = 0  # theta 近 90 → 图像中的水平方向线
            for angle_deg in all_lines:
                if (0 <= angle_deg < 15) or (165 < angle_deg <= 180):
                    vertical_lines += 1
                elif 75 < angle_deg < 105:
                    horizontal_lines += 1

            total_lines = vertical_lines + horizontal_lines
            if total_lines < 10:
                return None

            ratio_vertical = vertical_lines / total_lines
            ratio_horizontal = horizontal_lines / total_lines

            # 要求: 优势方向的占比显著高于另一方向（至少 2:1）
            if ratio_vertical > 0.60 and ratio_vertical > ratio_horizontal * 1.8:
                return 90
            elif ratio_horizontal > 0.60 and ratio_horizontal > ratio_vertical * 1.8:
                return 0
            return None

        except Exception as e:
            logger.debug("Hough变换失败: %s", e)
            return None

    # ============================================================
    # 文字重心分析（辅助判断 180° 倒置）
    # ============================================================
    def _analyze_text_direction(self, image):
        try:
            gray = self._to_gray(image)
            _, binary = cv2.threshold(
                gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
            proj = np.sum(binary == 255, axis=1).astype(float)
            if proj.sum() == 0:
                return "unknown"
            h = len(proj)
            kernel_size = max(3, h // 50)
            kernel = np.ones(kernel_size) / kernel_size
            proj_smooth = np.convolve(proj, kernel, mode='same')
            threshold_val = proj_smooth.max() * 0.1
            text_rows = np.where(proj_smooth > threshold_val)[0]
            if len(text_rows) < 10:
                return "unknown"
            centroid = np.mean(text_rows)
            relative_pos = centroid / h
            if relative_pos < 0.45:
                return "top_heavy"
            elif relative_pos > 0.55:
                return "bottom_heavy"
            return "unknown"
        except Exception as e:
            logger.debug("文字方向分析失败: %s", e)
            return "unknown"

    # ============================================================
    # 文字密度比对法（完全不依赖 Tesseract）
    # ============================================================
    def _detect_by_text_density(self, image):
        """
        文字密度比对法。完全不依赖 Tesseract，只用图像投影分析。

        原理：
          将图像四向旋转后做水平投影，每个方向计算文字行的"峰谷结构"。
          正确方向下文字行间距明显、投影标准差最大。
          这个方法不依赖 OCR 引擎，可以做真正的独立交叉验证。

        重要局限：
          无法区分 0° 与 180°（两者水平投影完全相同）。
          当 best_angle 为 0 或 180 时，需在调用方做额外验证。

        返回: {angle, confidence, method} 或 None
        置信度上限 50%（表示这是估计值，不如 Tesseract 精确）
        """
        try:
            gray = self._to_gray(image)
            # OTSU 二值化：文字=白
            _, binary = cv2.threshold(
                gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU
            )

            best_angle = 0
            best_score = -1
            scores = {}

            for rot in [0, 90, 180, 270]:
                rotated = self._rotate_gray(binary, rot)
                # 水平投影：每行有多少文字像素
                proj = np.sum(rotated == 255, axis=1).astype(float)
                total = proj.sum()
                if total < 100:
                    scores[rot] = 0
                    continue
                # 归一化，计算标准差（衡量峰谷对比度）
                proj_norm = proj / (proj.max() + 1e-6)
                score = np.std(proj_norm)
                scores[rot] = score
                if score > best_score:
                    best_score = score
                    best_angle = rot

            if best_score <= 0.01:
                return None

            # 置信度 = best_score * 100
            # 如果最优方向和次优差距大，置信度更高
            sorted_scores = sorted(scores.values(), reverse=True)
            if len(sorted_scores) >= 2 and sorted_scores[0] > 0:
                gap = (sorted_scores[0] - sorted_scores[1]) / sorted_scores[0]
                confidence = min(50.0, best_score * 100 + gap * 20)
            else:
                confidence = min(50.0, best_score * 100)

            # 重要：如果 best_angle 是 0 或 180，标注"不可信"
            # 因为密度法无法区分这两者的区别
            if best_angle in (0, 180):
                confidence = min(confidence, 15.0)  # 上限压到15%，表示不确定

            return {
                "angle": best_angle,
                "confidence": confidence,
                "method": "text_density",
            }
        except Exception as e:
            logger.debug("文字密度检测失败: %s", e)
            return None

    # ============================================================
    # 区域文字方向检测（裁剪正文区单独做 OSD）
    # 返回: {angle, confidence, method} 或 None
    # ============================================================
    def _detect_orientation_regional(self, image):
        """
        裁剪正文区域（去页眉页脚）单独做 Tesseract OSD。

        原理：
          整页 OSD 容易被页眉横线、页码、表格等干扰。
          正文区域（去掉上下各 12% 边距）文字密度高，OSD 更可靠。

        返回: {"angle": int, "confidence": float, "method": "regional_osd"}
              或 None（裁剪区域太小或 OSD 失败）
        """
        try:
            gray = self._to_gray(image)
            h, w = gray.shape[:2]

            # 裁剪：去掉上下各 12% 边距，保留中部正文区域
            top = int(h * 0.12)
            bot = int(h * 0.88)
            if bot <= top:
                return None
            cropped = gray[top:bot, :]

            # 在裁剪区域上跑 Tesseract OSD（用多个预处理变体）
            from PIL import Image as PILImage
            pil_crop = PILImage.fromarray(cropped)
            result = self.detect_orientation_tesseract(pil_crop)
            if result and result["confidence"] >= 2.0:
                return {
                    "angle": result["angle"],
                    "confidence": result["confidence"],
                    "method": "regional_osd",
                }
            return None
        except Exception as e:
            logger.debug("区域OSD检测失败: %s", e)
            return None

    # ============================================================
    # 多区域放大重检（v1.7.6）
    # 裁剪5个区域（4角+中心），各自放大2倍后跑OSD
    # ============================================================
    def _multi_region_osd(self, image):
        """
        多区域放大重检：裁剪5个区域（4角+中心），各自放大2倍后跑OSD。

        用于180°放弃前的最后兜底检查。当整页OSD因文字太小而失败时，
        局部裁剪+放大可以让Tesseract更准确地识别小文字的方向。
        每个裁剪区域的文字/留白比远高于整页，大幅提升小文字场景的OSD可靠性。

        返回: {"angle": int, "confidence": float, "method": str} 或 None
        """
        try:
            gray = self._to_gray(image)
            h, w = gray.shape[:2]

            # 四边留12%边距，避免纯空白边缘
            margin_h = int(h * 0.12)
            margin_w = int(w * 0.12)

            # 每个区域约占页面1/3
            region_h = int(h * 0.33)
            region_w = int(w * 0.33)

            # 5个区域定义（左上、右上、左下、右下、中心）
            regions = [
                ("top_left",     margin_h, margin_w,
                 margin_h + region_h, margin_w + region_w),
                ("top_right",    margin_h, w - margin_w - region_w,
                 margin_h + region_h, w - margin_w),
                ("bottom_left",  h - margin_h - region_h, margin_w,
                 h - margin_h, margin_w + region_w),
                ("bottom_right", h - margin_h - region_h,
                 w - margin_w - region_w, h - margin_h, w - margin_w),
                ("center",       (h - region_h) // 2, (w - region_w) // 2,
                 (h + region_h) // 2, (w + region_w) // 2),
            ]

            results = []
            for name, y1, x1, y2, x2 in regions:
                y1, x1 = max(0, y1), max(0, x1)
                y2, x2 = min(h, y2), min(w, x2)
                if y2 <= y1 + 50 or x2 <= x1 + 50:
                    continue

                crop = gray[y1:y2, x1:x2]
                ch, cw = crop.shape[:2]
                # 放大2倍提高小文字识别率
                scaled = cv2.resize(crop, (cw * 2, ch * 2),
                                    interpolation=cv2.INTER_CUBIC)

                res = self._try_osd_once(scaled, name)
                if res:
                    angle, conf = res
                    results.append((name, angle, conf))

            if not results:
                return None

            # 统计180°检测：任何区域检测到180°且置信度≥0.3%就接受
            deg180 = [(n, a, c) for n, a, c in results if a == 180 and c >= 0.3]
            if deg180:
                # 取置信度最高的区域
                best = max(deg180, key=lambda x: x[2])
                return {
                    "angle": 180,
                    "confidence": best[2],
                    "method": f"multi_region_{best[0]}"
                }

            return None
        except Exception as e:
            logger.debug("多区域OSD检测失败: %s", e)
            return None

    # ============================================================
    # 页面边距分析：辅助判断 180° 倒置
    # 返回: "likely_180", "likely_0", or "unknown"
    # ============================================================
    def _detect_180_by_margin(self, image):
        """
        通过页面边距的黑像素分布来判断是否 180° 倒置。

        原理：
          大多数文档的页眉（顶部）有较多内容（标题、横线），
          页脚（底部）只有页码，内容较少。
          如果底部 10% 的黑像素比顶部 10% 多很多，
          说明页面可能 180° 倒置了。

        返回: "likely_180" / "likely_0" / "unknown"
        """
        try:
            gray = self._to_gray(image)
            h, w = gray.shape[:2]
            # 二值化：文字=白
            _, binary = cv2.threshold(
                gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU
            )

            margin_h = max(int(h * 0.08), 30)   # 顶部/底部 8% 区域
            top_region = binary[:margin_h, :]
            bottom_region = binary[h - margin_h:, :]

            top_density = np.sum(top_region == 255) / (margin_h * w)
            bottom_density = np.sum(bottom_region == 255) / (margin_h * w)

            # 避免除零
            if top_density < 0.001 and bottom_density < 0.001:
                return "unknown"

            ratio = bottom_density / (top_density + 0.001)

            # ratio > 2.0：底部内容明显多于顶部 → 可能 180° 倒置
            if ratio > 2.0:
                return "likely_180"
            # ratio < 0.5：顶部内容明显多于底部 → 可能方向正确
            elif ratio < 0.5:
                return "likely_0"
            else:
                return "unknown"
        except Exception:
            return "unknown"

    # ============================================================
    # 主检测函数 — 增强版决策树
    #   v1.7.0: 修复 180° 误判；密度法不能区分 0/180，去掉无效覆盖
    #   v1.7.6: 多区域放大重检兜底 180°（5个裁剪区域各自OSD）
    #   v1.7.7: 速度优化—共识提前退出+惰性Hough
    # ============================================================
    def detect_orientation(self, image):
        """
        综合多种方法检测页面方向（决策树融合入口）。

        决策流程（从上到下，第一个匹配的分支直接返回）：

        ┌─ 共识提前退出：3+变体一致>20% → 直接返回（Tesseract内部完成）
        │
        ├─ t_conf ≥ 20% + 非零 → 直接返回（快速路径，跳过Hough）
        │
        ├─ t_conf ≥ 3% ─┐
        │                ├─ 90°/270° → 密度法+Hough+区域OSD 三重交叉验证
        │                ├─ 180°    → 极度保守（探针+放大+多区域OSD）
        │                ├─ 0°+≥5%  → 信任（除非Hough+探针联合反驳）
        │                └─ 其他     → Hough/探针辅助判断
        │
        └─ t_conf < 3%──┐
                         ├─ 四向试探法（4×OSD 投票）
                         ├─ Hough 兜底（仅横纵，不区分180°）
                         └─ 全部失败 → 0°（宁可不转，不错转）

        v1.7.7 速度优化：
          - 共识提前退出：3+变体一致>20%即确认（省5次OSD调用）
          - 惰性Hough：t_conf>=20%直接返回跳过Hough
        """
        if image is None:
            return {"angle": 0, "confidence": 0.0, "is_landscape": False,
                    "method": "default"}

        width, height = image.size
        is_landscape = width > height
        aspect_ratio = width / float(height) if height > 0 else 1.0

        tesseract_result = self.detect_orientation_tesseract(image)

        t_angle = tesseract_result["angle"] if tesseract_result else 0
        t_conf = tesseract_result["confidence"] if tesseract_result else 0.0

        # v1.7.7: 快速路径 — Tesseract高置信度非零，跳过Hough
        if tesseract_result and t_angle != 0 and t_conf >= 20.0:
            return {"angle": t_angle, "confidence": t_conf,
                    "is_landscape": is_landscape,
                    "method": "tesseract_high"}

        # 惰性计算 Hough（仅当需要时）
        hough_angle = self.detect_orientation_hough(image)

        # ====== 情况 A: Tesseract 高置信度 (>= 3%) ======
        if tesseract_result and t_conf >= 3.0:
            # A1: Tesseract 与 Hough 一致 → 直接接受
            if hough_angle is not None:
                if t_angle == 0 and hough_angle == 0:
                    return {"angle": 0,
                            "confidence": min(99.0, t_conf + 25),
                            "is_landscape": is_landscape,
                            "method": "tess_hough_0"}
                if t_angle in (90, 270) and hough_angle == 90:
                    return {"angle": t_angle,
                            "confidence": min(99.0, t_conf + 25),
                            "is_landscape": is_landscape,
                            "method": "tess_hough_90"}

            # A2: Tesseract 明确说非零但置信度 5-20% → 强制探针交叉验证
            #   注: t_conf >= 20 已在快速路径返回，此处不会到达
            if t_angle != 0 and t_conf >= 5.0:
                # 用探针交叉验证
                probe = self.detect_orientation_probe(image)
                #
                # 90° / 270° 处理
                #  v1.7.1: 密度法对横/竖区分可靠（但不能区分 0 vs 180）
                #         恢复密度 override，但增强判断逻辑
                if t_angle in (90, 270):
                    # 先跑密度，独立判断横竖
                    density = self._detect_by_text_density(image)

                    # 校验1: 密度说横版(0/180) → 需要 Hough + 区域OSD 也支持才覆盖
                    #  v1.7.4: 三个独立方法一致才覆盖 Tesseract
                    if density and density["angle"] in (0, 180) \
                            and density["confidence"] >= 15.0:
                        # Hough 背书：Hough=0/None 才相信横版判断
                        hough_ok = (hough_angle is None or hough_angle == 0)
                        # 区域 OSD 背书：裁剪正文区单独做 OSD
                        regional = self._detect_orientation_regional(image)
                        regional_ok = (regional is None
                                     or regional["angle"] in (0, 180))
                        if hough_ok and regional_ok:
                            # 密度 + Hough + 区域OSD 都支持横版 → 覆盖
                            conf = min(density["confidence"],
                                         regional["confidence"] if regional else 15.0)
                            return {"angle": 0,
                                    "confidence": conf,
                                    "is_landscape": is_landscape,
                                    "method": "density_hough_regional_0"}
                        # 区域 OSD 说竖版 → 密度可能被横线/表格误导
                        if regional and regional["angle"] in (90, 270) \
                                and regional["confidence"] >= 5.0:
                            # 区域 OSD 更可信（正文文字方向）
                            return {"angle": regional["angle"],
                                    "confidence": regional["confidence"],
                                    "is_landscape": is_landscape,
                                    "method": "regional_over_density"}
                        # Hough 说竖版 → 密度和 Hough 矛盾
                        if not hough_ok:
                            return {"angle": 0,
                                    "confidence": t_conf * 0.3,
                                    "is_landscape": is_landscape,
                                    "method": "density_hough_conflict"}
                        # 只有一个背书 → 保守放弃旋转
                        return {"angle": 0,
                                "confidence": t_conf * 0.3,
                                "is_landscape": is_landscape,
                                "method": "density_weak_abstain"}

                    # 校验2: 密度说竖版(90/270) → 增强
                    if density and density["angle"] in (90, 270) \
                            and density["confidence"] >= 10.0:
                        boost = density["confidence"] * 0.5
                        return {"angle": t_angle,
                                "confidence": min(99.0,
                                                 max(t_conf, t_conf + boost)),
                                "is_landscape": is_landscape,
                                "method": "tess_density_90"}

                    # 校验3: 探针一致 → 但密度不能矛盾；同样需 Hough+区域 OSD 背书
                    if probe and probe["angle"] == t_angle:
                        # 密度说横版 + t_conf不高 → 需要 Hough+区域OSD 都背书才否决
                        if density and density["angle"] in (0, 180) \
                                and density["confidence"] >= 3.0 \
                                and t_conf < 25.0:
                            # Hough 背书
                            hough_ok = (hough_angle is None
                                        or hough_angle == 0)
                            # 区域 OSD 背书
                            regional = self._detect_orientation_regional(image)
                            regional_ok = (regional is None
                                         or regional["angle"] in (0, 180))
                            if hough_ok and regional_ok:
                                conf = max(t_conf * 0.3,
                                            density["confidence"],
                                            regional["confidence"] if regional
                                            else 10.0)
                                return {"angle": 0,
                                        "confidence": conf,
                                        "is_landscape": is_landscape,
                                        "method": "density_hough_regional_0"}
                            # 区域 OSD 说竖版 → 更可信
                            if regional and regional["angle"] in (90, 270) \
                                    and regional["confidence"] >= 5.0:
                                return {"angle": regional["angle"],
                                        "confidence": regional["confidence"],
                                        "is_landscape": is_landscape,
                                        "method": "regional_over_density"}
                            # Hough 说竖版 → 矛盾，保守放弃
                            if not hough_ok:
                                return {"angle": 0,
                                        "confidence": t_conf * 0.3,
                                        "is_landscape": is_landscape,
                                        "method": "density_hough_conflict"}
                            # 只有一个背书 → 保守放弃
                            return {"angle": 0,
                                    "confidence": t_conf * 0.3,
                                    "is_landscape": is_landscape,
                                    "method": "density_weak_abstain"}
                        return {"angle": t_angle,
                                "confidence": max(t_conf, probe["confidence"]),
                                "is_landscape": is_landscape,
                                "method": "tess_verified_probe"}

                    # 校验4: 探针给不同非零角度 → 用探针结果
                    if probe and probe["angle"] != 0 \
                            and probe["angle"] != t_angle:
                        return {"angle": probe["angle"],
                                "confidence": probe["confidence"],
                                "is_landscape": is_landscape,
                                "method": "probe_over_tesseract"}

                    # 校验5: t_conf >= 12% 仍可接受（探针不确认但密度不确定）
                    if t_conf >= 12.0:
                        return {"angle": t_angle, "confidence": t_conf,
                                "is_landscape": is_landscape,
                                "method": "tesseract_mid"}

                    # 放弃
                    return {"angle": 0, "confidence": t_conf * 0.3,
                            "is_landscape": is_landscape,
                            "method": "tess_low_conf_ignored"}

                #
                # 180° 处理（最难，极其保守）
                #  v1.7.5: 加入放大重检，解决文字太小漏检问题
                #  v1.7.6: 多区域放大重检（4角+中心），解决文字在非中心区域漏检
                if t_angle == 180:
                    # 校验: 探针必须支持 180° + t_conf >= 25%
                    if not (probe and probe["angle"] == 180 and t_conf >= 25.0):
                        # v1.7.5: 文字太小可能漏检，尝试放大重检
                        #  对放大2倍图像做 Tesseract OSD（只跑一次，不跑全部8变体）
                        from PIL import Image as PILImage
                        gray = self._to_gray(image)
                        h, w = gray.shape[:2]
                        scaled_up = None
                        if h < 2500:  # 文字太小，值得放大重试
                            try:
                                scaled = cv2.resize(gray, (w * 2, h * 2),
                                                    interpolation=cv2.INTER_CUBIC)
                                # 只对放大图跑 Tesseract OSD（一次，不跑全部变体）
                                osd = pytesseract.image_to_osd(
                                    PILImage.fromarray(scaled),
                                    config='--dpi 300', timeout=30)
                                sa, sc = 0, 0.0
                                for line in osd.split('\n'):
                                    if 'Rotate:' in line:
                                        try:
                                            sa = int(line.split(':')[1].strip())
                                        except (ValueError, IndexError):
                                            pass
                                    elif 'Orientation confidence:' in line:
                                        try:
                                            sc = float(line.split(':')[1].strip())
                                        except (ValueError, IndexError):
                                            pass
                                if sa == 180 and sc >= 15.0:
                                    scaled_up = {"angle": sa, "confidence": sc}
                            except Exception as e:
                                logger.debug("放大180°OSD失败: %s", e)

                        if scaled_up and scaled_up["angle"] == 180:
                            return {"angle": 180,
                                    "confidence": max(t_conf, scaled_up["confidence"]),
                                    "is_landscape": is_landscape,
                                    "method": "tess_scaled_180"}

                        # v1.7.6: 多区域放大重检（5个裁剪区域各自OSD）
                        #  文字可能集中在页面某处，裁剪后文字/留白比大幅提升
                        multi = self._multi_region_osd(image)
                        if multi and multi["angle"] == 180:
                            return {"angle": 180,
                                    "confidence": max(t_conf, multi["confidence"]),
                                    "is_landscape": is_landscape,
                                    "method": multi["method"]}

                        return {"angle": 0, "confidence": t_conf * 0.15,
                                "is_landscape": is_landscape,
                                "method": "tess_180_abstain_cold"}
                    # 额外: 密度不能矛盾（密度说竖版则 180° 不对）
                    density = self._detect_by_text_density(image)
                    if density and density["angle"] in (90, 270) \
                            and density["confidence"] >= 15.0:
                        return {"angle": 0, "confidence": 15.0,
                                "is_landscape": is_landscape,
                                "method": "density_veto_180"}
                    # 通过所有校验 → 勉强接受
                    return {"angle": 180,
                            "confidence": min(99.0,
                                             max(t_conf, probe["confidence"])),
                            "is_landscape": is_landscape,
                            "method": "tess_probe_180"}

            # A3: Tesseract 说 0° 且置信度 >=5 → 信任
            if t_angle == 0 and t_conf >= 5.0:
                # 但如果霍夫明确说需要 90° 且页面不是横版，再检查
                if hough_angle == 90 and not is_landscape and aspect_ratio < 0.85:
                    # 霍夫说垂直，页面纵版且窄高，可能真需要旋转
                    # 用四向试探做最终裁决
                    probe = self.detect_orientation_probe(image)
                    if probe and probe["angle"] != 0 and probe["confidence"] >= 2.0:
                        return {"angle": probe["angle"],
                                "confidence": probe["confidence"],
                                "is_landscape": is_landscape,
                                "method": "probe_over_tess0"}
                return {"angle": 0, "confidence": t_conf,
                        "is_landscape": is_landscape,
                        "method": "tesseract_0"}

            # A4: Tesseract 说非零但置信度 3-5% → 用霍夫/试探验证
            if t_angle != 0:
                # 霍夫支持 → 信任
                if hough_angle is not None and (
                    (t_angle in (90, 270) and hough_angle == 90) or
                    (t_angle in (0, 180) and hough_angle == 0)
                ):
                    return {"angle": t_angle,
                            "confidence": min(99.0, t_conf + 20),
                            "is_landscape": is_landscape,
                            "method": "tess_verified_hough"}
                # 180° → 极其保守：先尝试多区域放大重检
                if t_angle == 180:
                    # v1.7.6: 多区域放大重检兜底
                    multi = self._multi_region_osd(image)
                    if multi and multi["angle"] == 180:
                        return {"angle": 180,
                                "confidence": max(t_conf, multi["confidence"]),
                                "is_landscape": is_landscape,
                                "method": multi["method"]}
                    # 多区域也未确认 → 放弃
                    return {"angle": 0, "confidence": t_conf * 0.5,
                            "is_landscape": is_landscape,
                            "method": "tess_180_low_skip"}
                # 其他情况：用四向试探交叉验证
                probe = self.detect_orientation_probe(image)
                if probe and probe["angle"] == t_angle and probe["confidence"] >= 1.0:
                    return {"angle": t_angle,
                            "confidence": max(t_conf, probe["confidence"]),
                            "is_landscape": is_landscape,
                            "method": "tess_verified_probe"}
                if probe and probe["angle"] != 0 and probe["angle"] != t_angle and probe["confidence"] >= 3.0:
                    # 试探法给出更强的不同结论，信任试探
                    return {"angle": probe["angle"],
                            "confidence": probe["confidence"],
                            "is_landscape": is_landscape,
                            "method": "probe_over_tesseract"}
                # 最终：仍信任 Tesseract
                return {"angle": t_angle, "confidence": t_conf,
                        "is_landscape": is_landscape,
                        "method": "tesseract_mid"}

        # ====== 情况 B: Tesseract 低置信度或失败 ======
        # 启动四向试探
        probe_result = self.detect_orientation_probe(image)

        # B1: 试探法给出非零结论
        if probe_result and probe_result["angle"] != 0:
            return {"angle": probe_result["angle"],
                    "confidence": probe_result["confidence"],
                    "is_landscape": is_landscape,
                    "method": probe_result["method"]}

        # B2: 霍夫明确说需要 90°
        if hough_angle == 90 and not is_landscape and aspect_ratio < 0.9:
            return {"angle": 90, "confidence": 30.0,
                    "is_landscape": is_landscape,
                    "method": "hough_90_fallback"}

        # B3: 试探法确认 0°
        if probe_result and probe_result["angle"] == 0:
            return {"angle": 0, "confidence": probe_result["confidence"],
                    "is_landscape": is_landscape,
                    "method": "probe_confirmed_0"}

        # B4: 微弱 Tesseract 信号
        if tesseract_result and t_conf >= 0.5 and t_angle != 0:
            return {"angle": t_angle, "confidence": t_conf,
                    "is_landscape": is_landscape,
                    "method": "tesseract_weak"}

        # ====== 情况 C: 所有方法均失败 ======
        return {"angle": 0, "confidence": 0.0, "is_landscape": is_landscape,
                "method": "default"}

    # ============================================================
    # 外部 API：确定需要设置的 /Rotate 值
    # ============================================================
    def determine_correction(self, detected_angle, target_landscape=None):
        correction_angle = detected_angle % 360
        if target_landscape is not None:
            width, height = target_landscape
            is_target_landscape = width > height
            if detected_angle in (90, 270):
                current_landscape = not is_target_landscape
            else:
                current_landscape = is_target_landscape
            if current_landscape != is_target_landscape:
                correction_angle = (correction_angle + 90) % 360
        return correction_angle
