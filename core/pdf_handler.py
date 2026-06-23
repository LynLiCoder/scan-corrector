"""
PDF 文件读写封装。

基于 PyMuPDF (fitz) 提供：
  - 打开/保存 PDF
  - 逐页渲染为 PIL Image（渲染 DPI: 300）
  - 页面旋转（0/90/180/270°）
"""
import fitz
from PIL import Image
import io
import logging

logger = logging.getLogger(__name__)

class PDFHandler:
    def __init__(self):
        pass
    
    def open_pdf(self, file_path):
        try:
            doc = fitz.open(file_path)
            return doc
        except Exception as e:
            logger.error("无法打开PDF文件: %s", e)
            return None
    
    def get_page_count(self, doc):
        if doc is None:
            return 0
        return len(doc)
    
    def get_page_dimensions(self, doc, page_num):
        if doc is None or page_num < 0 or page_num >= len(doc):
            return (0, 0)
        page = doc[page_num]
        rect = page.rect
        return (rect.width, rect.height)
    
    def page_to_image(self, doc, page_num, dpi=300):
        """
        将PDF页面渲染为PIL Image。
        修复1: DPI从150提升至300，Tesseract官方推荐OSD至少使用300 DPI，
        低分辨率是导致中文扫描件OSD置信度系统性偏低的根本原因。
        """
        if doc is None or page_num < 0 or page_num >= len(doc):
            return None
        
        page = doc[page_num]
        pix = page.get_pixmap(dpi=dpi)
        
        img_data = pix.tobytes("png")
        image = Image.open(io.BytesIO(img_data))
        
        return image
    
    def rotate_page(self, doc, page_num, angle):
        """
        旋转PDF页面到指定角度。
        修复7: 直接设置页面的 /Rotate 值，不做叠加。
        原代码 (page.rotation + angle) 会导致：如果扫描件出厂时已有 /Rotate 标记，
        新旧旋转值会被叠加（例如已有 90° + 检测到 270° = 360° = 0°，等于没旋转）。
        Tesseract 检测到的 Rotate 值本身就是"页面应该设置的最终 /Rotate"，
        直接 set_rotation 即可，不应与现有 rotation 叠加。
        """
        if doc is None or page_num < 0 or page_num >= len(doc):
            return False
        
        page = doc[page_num]
        page.set_rotation(angle % 360)
        return True
    
    def save_pdf(self, doc, output_path):
        """
        保存PDF文件。
        修复6: 使用 garbage=4, deflate=True 确保旋转元数据被完整写入，
        减少部分PDF阅读器忽略 /Rotate 字段的问题。
        """
        if doc is None:
            return False
        
        try:
            doc.save(output_path, garbage=4, deflate=True)
            return True
        except Exception as e:
            logger.error("无法保存PDF文件: %s", e)
            return False
    
    def close_pdf(self, doc):
        if doc is not None:
            doc.close()