"""
core 包 — 在 import 任何模块前自动配置 Tesseract 路径。
"""
__version__ = "1.0.0"

import os
import sys
import logging

logger = logging.getLogger(__name__)


def _setup_tesseract():
    """
    自动定位 tesseract 可执行文件。

    查找顺序：
      1. 便携发布包：exe 同级目录下的 tesseract/tesseract.exe
      2. 源码运行：系统 PATH 中的 tesseract（pytesseract 默认行为）

    便携模式下会强制设置 TESSDATA_PREFIX 指向内置模型目录，
    确保内置 osd.traineddata 优先于用户系统的任何已有配置。
    """
    import pytesseract

    if getattr(sys, 'frozen', False):
        # PyInstaller 打包：exe 同级查找便携版 tesseract
        app_dir = os.path.dirname(sys.executable)
        bundled_exe = os.path.join(app_dir, 'tesseract', 'tesseract.exe')
        if os.path.isfile(bundled_exe):
            tessdata_dir = os.path.join(app_dir, 'tesseract', 'tessdata')
            osd_model = os.path.join(tessdata_dir, 'osd.traineddata')
            if os.path.isfile(osd_model):
                # 强制覆盖：便携版自带模型必须优先于系统环境变量
                os.environ['TESSDATA_PREFIX'] = tessdata_dir
                pytesseract.pytesseract.tesseract_cmd = bundled_exe
                logger.info("便携版 Tesseract: %s", bundled_exe)
                return
            else:
                logger.warning("便携包缺少 osd.traineddata，回退系统 Tesseract")

    # 未找到便携版：依赖系统 PATH
    logger.info("使用系统 Tesseract（PATH 搜索）")


_setup_tesseract()

from .pdf_handler import PDFHandler
from .orientation import OrientationDetector
from .rotator import PDFRotator

__all__ = ['PDFHandler', 'OrientationDetector', 'PDFRotator']


