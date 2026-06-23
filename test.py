import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def test_imports():
    print("测试模块导入...")
    
    try:
        from core.pdf_handler import PDFHandler
        print("✓ PDFHandler 导入成功")
    except Exception as e:
        print(f"✗ PDFHandler 导入失败: {e}")
        return False
    
    try:
        from core.orientation import OrientationDetector
        print("✓ OrientationDetector 导入成功")
    except Exception as e:
        print(f"✗ OrientationDetector 导入失败: {e}")
        return False
    
    try:
        from core.rotator import PDFRotator
        print("✓ PDFRotator 导入成功")
    except Exception as e:
        print(f"✗ PDFRotator 导入失败: {e}")
        return False
    
    try:
        from gui.main_window import MainWindow
        print("✓ MainWindow 导入成功")
    except Exception as e:
        print(f"✗ MainWindow 导入失败: {e}")
        print("  (注意: GUI模块需要图形界面环境)")
    
    print("\n所有核心模块导入测试通过!")
    return True

def test_tesseract():
    print("\n测试Tesseract OCR...")
    try:
        import pytesseract
        print("✓ pytesseract 导入成功")
        
        try:
            version = pytesseract.get_tesseract_version()
            print(f"✓ Tesseract 版本: {version}")
        except Exception as e:
            print(f"✗ 无法获取Tesseract版本: {e}")
            print("  请确保已安装Tesseract OCR引擎")
        
    except Exception as e:
        print(f"✗ pytesseract 导入失败: {e}")

def test_pymupdf():
    print("\n测试PyMuPDF...")
    try:
        import fitz
        print("✓ PyMuPDF 导入成功")
        print(f"✓ PyMuPDF 版本: {fitz.__version__}")
    except Exception as e:
        print(f"✗ PyMuPDF 导入失败: {e}")

if __name__ == "__main__":
    print("=" * 50)
    print("扫描件智能纠偏工具 - 功能测试")
    print("=" * 50)
    
    test_imports()
    test_tesseract()
    test_pymupdf()
    
    print("\n" + "=" * 50)
    print("测试完成!")
    print("=" * 50)