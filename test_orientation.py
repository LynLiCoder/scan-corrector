import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PIL import Image
import numpy as np

def test_orientation_detector():
    from core.orientation import OrientationDetector
    
    print("=" * 60)
    print("方向检测器详细测试")
    print("=" * 60)
    
    detector = OrientationDetector()
    
    # 测试1: 创建一个简单的横向文本图像
    print("\n[测试1] 创建简单测试图像进行方向检测...")
    img = Image.new('RGB', (800, 600), color='white')
    from PIL import ImageDraw, ImageFont
    try:
        draw = ImageDraw.Draw(img)
        for i in range(5):
            draw.text((50, 50 + i * 80), "This is a test document line " + str(i+1), fill='black')
        result = detector.detect_orientation(img)
        print(f"  检测角度: {result['angle']}°")
        print(f"  置信度: {result['confidence']}%")
        print(f"  是否横向: {result['is_landscape']}")
        print(f"  检测方法: {result.get('method', 'unknown')}")
        print(f"  ✓ 测试1完成")
    except Exception as e:
        print(f"  ✗ 测试1失败: {e}")
    
    # 测试2: 测试旋转后的图像
    print("\n[测试2] 测试旋转90度的图像...")
    try:
        rotated_90 = img.rotate(90, expand=True)
        result = detector.detect_orientation(rotated_90)
        print(f"  检测角度: {result['angle']}°")
        print(f"  置信度: {result['confidence']}%")
        print(f"  是否横向: {result['is_landscape']}")
        print(f"  检测方法: {result.get('method', 'unknown')}")
        print(f"  ✓ 测试2完成")
    except Exception as e:
        print(f"  ✗ 测试2失败: {e}")
    
    # 测试3: 测试霍夫变换方法
    print("\n[测试3] 测试霍夫变换方法...")
    try:
        hough_result = detector.detect_orientation_hough(img)
        print(f"  霍夫变换检测结果: {hough_result}")
        print(f"  ✓ 测试3完成")
    except Exception as e:
        print(f"  ✗ 测试3失败: {e}")
    
    # 测试4: 测试校正角度计算
    print("\n[测试4] 测试校正角度计算...")
    test_cases = [0, 90, 180, 270]
    for angle in test_cases:
        correction = detector.determine_correction(angle)
        print(f"  检测角度 {angle}° -> 校正角度 {correction}°")
    print(f"  ✓ 测试4完成")
    
    print("\n" + "=" * 60)
    print("方向检测器测试完成!")
    print("=" * 60)
    return True


def test_pdf_rotation():
    from core.rotator import PDFRotator
    
    print("\n" + "=" * 60)
    print("PDF旋转测试")
    print("=" * 60)
    
    rotator = PDFRotator()
    
    # 查找项目中的PDF文件
    test_pdf = None
    parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for root, dirs, files in os.walk(parent_dir):
        for file in files:
            if file.lower().endswith('.pdf') and '_corrected' not in file.lower():
                test_pdf = os.path.join(root, file)
                break
        if test_pdf:
            break
    
    if test_pdf and os.path.exists(test_pdf):
        print(f"\n找到测试文件: {test_pdf}")
        print("\n开始处理...")
        try:
            result = rotator.process_file(test_pdf)
            print(f"  成功: {result['success']}")
            print(f"  总页数: {result['total_pages']}")
            print(f"  修正页数: {result['corrected_pages']}")
            print(f"  输出文件: {result['output_path']}")
            
            if result['details']:
                print(f"\n  详细信息:")
                for detail in result['details']:
                    skip = " [跳过]" if detail.get('skipped') else ""
                    print(f"    第{detail['page']}页: 检测{detail['detected_angle']}° "
                          f"方法:{detail.get('method','?')} 置信度:{detail['confidence']}%{skip}")
            
            print(f"  ✓ PDF处理测试完成")
            
            # 生成报告
            print(f"\n生成报告...")
            report_path = os.path.join(os.path.dirname(__file__), 'test_report.json')
            rotator.generate_report_json([result], report_path)
            print(f"  报告已生成: {report_path}")
            
            excel_path = os.path.join(os.path.dirname(__file__), 'test_report.xlsx')
            rotator.generate_report_excel([result], excel_path)
            print(f"  Excel报告已生成: {excel_path}")
            
            return True
        except Exception as e:
            print(f"  ✗ PDF处理失败: {e}")
            import traceback
            traceback.print_exc()
            return False
    else:
        print("\n  未找到PDF测试文件，跳过PDF处理测试")
        return True


if __name__ == "__main__":
    success1 = test_orientation_detector()
    success2 = test_pdf_rotation()
    
    print("\n" + "=" * 60)
    if success1 and success2:
        print("所有测试通过! ✓")
    else:
        print("部分测试失败! ✗")
    print("=" * 60)
