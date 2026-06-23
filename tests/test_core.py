"""
scan-corrector 基础测试套件

覆盖：模块导入、版本号、核心类实例化、图像预处理辅助方法。
不需要 Tesseract OCR 引擎或 PDF 文件即可运行。
"""

import sys
import os
import numpy as np
import pytest

# 确保项目根目录在 sys.path 中
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


# ============================================================
# 版本号测试
# ============================================================
class TestVersion:
    def test_version_defined(self):
        from core import __version__
        assert __version__ is not None

    def test_version_format(self):
        from core import __version__
        parts = __version__.split(".")
        assert len(parts) == 3, f"版本号应为三段式，实际: {__version__}"
        for part in parts:
            assert part.isdigit(), f"版本号每段应为数字，实际: {part}"


# ============================================================
# 模块导入测试
# ============================================================
class TestImports:
    def test_import_pdf_handler(self):
        from core.pdf_handler import PDFHandler
        assert PDFHandler is not None

    def test_import_orientation_detector(self):
        from core.orientation import OrientationDetector
        assert OrientationDetector is not None

    def test_import_rotator(self):
        from core.rotator import PDFRotator
        assert PDFRotator is not None

    def test_import_core_package(self):
        from core import PDFHandler, OrientationDetector, PDFRotator
        assert all([PDFHandler, OrientationDetector, PDFRotator])


# ============================================================
# 核心类实例化测试
# ============================================================
class TestInstantiation:
    def test_pdf_handler(self):
        from core.pdf_handler import PDFHandler
        handler = PDFHandler()
        assert handler is not None

    def test_orientation_detector(self):
        from core.orientation import OrientationDetector
        detector = OrientationDetector()
        assert detector is not None

    def test_rotator(self):
        from core.rotator import PDFRotator
        rotator = PDFRotator()
        assert rotator is not None

    def test_rotator_has_process_log(self):
        from core.rotator import PDFRotator
        rotator = PDFRotator()
        assert hasattr(rotator, "process_log")
        assert isinstance(rotator.process_log, list)


# ============================================================
# OrientationDetector 辅助方法测试
# ============================================================
class TestOrientationHelpers:
    @pytest.fixture
    def detector(self):
        from core.orientation import OrientationDetector
        return OrientationDetector()

    def test_to_gray_rgb(self, detector):
        """RGB 图像转灰度"""
        from PIL import Image
        rgb = Image.new("RGB", (100, 100), color=(128, 64, 32))
        gray = detector._to_gray(rgb)
        assert gray.ndim == 2, "灰度图应为 2 维"
        assert gray.shape == (100, 100)

    def test_to_gray_grayscale(self, detector):
        """已经是灰度的图像"""
        from PIL import Image
        gs = Image.new("L", (50, 50), color=128)
        gray = detector._to_gray(gs)
        assert gray.ndim == 2
        assert gray.shape == (50, 50)

    def test_rotate_gray_0(self, detector):
        """0° 旋转不改变图像"""
        gray = np.random.randint(0, 255, (80, 60), dtype=np.uint8)
        result = detector._rotate_gray(gray, 0)
        assert np.array_equal(result, gray)

    def test_rotate_gray_90(self, detector):
        """90° 旋转"""
        gray = np.zeros((80, 60), dtype=np.uint8)
        gray[0, :] = 255  # 顶行标记
        result = detector._rotate_gray(gray, 90)
        assert result.shape == (60, 80), f"90° 旋转后尺寸应为 (60,80)，实际: {result.shape}"

    def test_rotate_gray_180(self, detector):
        """180° 旋转"""
        gray = np.zeros((80, 60), dtype=np.uint8)
        gray[0, 0] = 255  # 左上角标记
        result = detector._rotate_gray(gray, 180)
        assert result.shape == (80, 60)
        assert result[-1, -1] == 255, "180° 旋转后左上角应到右下角"

    def test_rotate_gray_270(self, detector):
        """270° 旋转"""
        gray = np.zeros((80, 60), dtype=np.uint8)
        result = detector._rotate_gray(gray, 270)
        assert result.shape == (60, 80), f"270° 旋转后尺寸应为 (60,80)，实际: {result.shape}"

    def test_apply_sharpen(self, detector):
        """锐化预处理"""
        gray = np.random.randint(50, 200, (100, 100), dtype=np.uint8)
        result = detector._apply_sharpen(gray)
        assert result is not None
        assert result.shape == gray.shape

    def test_apply_clahe(self, detector):
        """CLAHE 预处理"""
        gray = np.random.randint(50, 200, (100, 100), dtype=np.uint8)
        result = detector._apply_clahe(gray)
        assert result is not None
        assert result.shape == gray.shape

    def test_apply_binary(self, detector):
        """自适应二值化"""
        gray = np.random.randint(50, 200, (100, 100), dtype=np.uint8)
        result = detector._apply_binary(gray)
        assert result is not None
        assert result.shape == gray.shape

    def test_generate_variants(self, detector):
        """预处理变体生成"""
        from PIL import Image
        image = Image.new("RGB", (200, 300), color=(128, 128, 128))
        gray = detector._to_gray(image)
        variants = detector._preprocess_variants(gray)
        assert len(variants) > 0, "应至少生成 1 个变体"
        # 每个变体应为 (name, ndarray) 元组
        for name, var in variants:
            assert isinstance(name, str)
            assert isinstance(var, np.ndarray)


# ============================================================
# PDFHandler 辅助方法测试
# ============================================================
class TestPDFHandlerHelpers:
    def test_get_page_count_none(self):
        from core.pdf_handler import PDFHandler
        handler = PDFHandler()
        assert handler.get_page_count(None) == 0

    def test_get_page_dimensions_none(self):
        from core.pdf_handler import PDFHandler
        handler = PDFHandler()
        assert handler.get_page_dimensions(None, 0) == (0, 0)

    def test_get_page_dimensions_out_of_range(self):
        from core.pdf_handler import PDFHandler
        handler = PDFHandler()
        # 用 None 测试，已返回 (0,0)
        assert handler.get_page_dimensions(None, -1) == (0, 0)

    def test_page_to_image_none(self):
        from core.pdf_handler import PDFHandler
        handler = PDFHandler()
        assert handler.page_to_image(None, 0) is None

    def test_rotate_page_none(self):
        from core.pdf_handler import PDFHandler
        handler = PDFHandler()
        assert handler.rotate_page(None, 0, 90) is False

    def test_save_pdf_none(self):
        from core.pdf_handler import PDFHandler
        handler = PDFHandler()
        assert handler.save_pdf(None, "/dev/null") is False


# ============================================================
# Rotator 辅助方法测试
# ============================================================
class TestRotatorHelpers:
    def test_build_correction_entry_rotated(self):
        from core.rotator import PDFRotator
        rotator = PDFRotator()
        result = {
            "angle": 90,
            "confidence": 15.0,
            "is_landscape": True,
            "method": "tesseract_high",
        }
        entry = rotator._build_correction_entry(result, 0.3)
        assert entry["rotated"] is True
        assert entry["correction_angle"] == 90

    def test_build_correction_entry_skipped(self):
        from core.rotator import PDFRotator
        rotator = PDFRotator()
        result = {
            "angle": 90,
            "confidence": 0.1,
            "is_landscape": True,
            "method": "tesseract_weak",
        }
        entry = rotator._build_correction_entry(result, 0.3)
        assert entry.get("skipped") is True
        assert entry["correction_angle"] == 0

    def test_build_correction_entry_no_rotation(self):
        from core.rotator import PDFRotator
        rotator = PDFRotator()
        result = {
            "angle": 0,
            "confidence": 25.0,
            "is_landscape": False,
            "method": "tesseract_0",
        }
        entry = rotator._build_correction_entry(result, 0.3)
        assert entry["rotated"] is False
        assert entry["correction_angle"] == 0

    def test_build_result(self):
        from core.rotator import PDFRotator
        rotator = PDFRotator()
        result = rotator._build_result(
            True, "input.pdf", "output.pdf", 10, [1, 5], 0.3, []
        )
        assert result["success"] is True
        assert result["total_pages"] == 10
        assert result["corrected_pages"] == 2

    def test_analyze_file_does_not_rotate_or_save(self, monkeypatch):
        from core.rotator import PDFRotator
        from core.pdf_handler import PDFHandler
        from core.orientation import OrientationDetector

        fake_doc = object()
        monkeypatch.setattr(PDFHandler, "open_pdf", lambda self, path: fake_doc)
        monkeypatch.setattr(PDFHandler, "get_page_count", lambda self, doc: 1)
        monkeypatch.setattr(PDFHandler, "page_to_image", lambda self, doc, page: object())
        monkeypatch.setattr(PDFHandler, "rotate_page", lambda *args: pytest.fail("分析模式不应旋转页面"))
        monkeypatch.setattr(PDFHandler, "save_pdf", lambda *args: pytest.fail("分析模式不应保存PDF"))
        monkeypatch.setattr(PDFHandler, "close_pdf", lambda self, doc: None)
        monkeypatch.setattr(
            OrientationDetector,
            "detect_orientation",
            lambda self, image: {
                "angle": 90,
                "confidence": 20.0,
                "is_landscape": True,
                "method": "test",
            },
        )

        result = PDFRotator().analyze_file("input.pdf", parallel=False)

        assert result["success"] is True
        assert result["output_path"] is None
        assert result["corrected_pages"] == 1
        assert result["details"][0]["rotated"] is True


# ============================================================
# 工具模块测试
# ============================================================
class TestUtils:
    def test_get_output_directory(self):
        from utils import get_output_directory
        result = get_output_directory("/some/path/file.pdf")
        assert result == "/some/path"

    def test_ensure_directory_exists(self):
        from utils import ensure_directory_exists
        import tempfile
        with tempfile.TemporaryDirectory() as tmpdir:
            new_dir = os.path.join(tmpdir, "subdir")
            ensure_directory_exists(new_dir)
            assert os.path.exists(new_dir)
