import sys
import os
from core.rotator import PDFRotator
from core import __version__


def _make_report_path(result, filename):
    target = result.get("output_path") or result.get("input_path") or os.getcwd()
    report_dir = os.path.dirname(os.path.abspath(target))
    base, ext = os.path.splitext(filename)
    candidate = os.path.join(report_dir, filename)
    index = 2
    while os.path.exists(candidate):
        candidate = os.path.join(report_dir, f"{base}_{index}{ext}")
        index += 1
    return candidate


def _print_result_details(result):
    print(f"  输出文件: {result['output_path']}")
    print(f"  总页数: {result['total_pages']}")
    print(f"  修正页数: {result['corrected_pages']}")

    if result.get("details"):
        print("  修正详情:")
        for detail in result["details"]:
            page = detail.get("page", "?")
            angle = detail.get("detected_angle", 0)
            corr = detail.get("correction_angle", 0)
            conf = detail.get("confidence", 0)
            method = detail.get("method", "?")
            skipped = detail.get("skipped", False)
            if skipped:
                reason = detail.get("reason", "跳过")
                print(f"    第{page}页: 检测{angle}° -> [跳过, {reason}] "
                      f"(方法:{method}, 置信度:{conf}%)")
            else:
                print(f"    第{page}页: 检测{angle}° -> 旋转{corr}° "
                      f"(方法:{method}, 置信度:{conf}%)")


def main():
    """
    CLI 入口，支持四种调用模式：
      1) 自动模式：检测每页方向并旋转      → py cli.py <input.pdf> [output_dir]
      2) 手动模式：指定页面强制旋转        → py cli.py --manual <input.pdf> <page:angle> ...
      3) 只读模式：打印检测报告不修改文件  → py cli.py --dry-run <input.pdf>
      4) 帮助：显示用法说明                → py cli.py --help
    """

    if len(sys.argv) < 2 or "--help" in sys.argv or "-h" in sys.argv:
        print(f"=== 扫描件智能纠偏工具 CLI v{__version__} ===")
        print()
        print("【自动模式】检测每个页面方向并旋转:")
        print("  用法: py cli.py <input.pdf> [output_dir]")
        print("  示例: py cli.py 合同.pdf")
        print()
        print("【手动模式】对指定页面强制旋转（当自动检测失败时使用）:")
        print("  用法: py cli.py --manual <input.pdf> <page:angle> [page:angle]...")
        print("  说明: page 从 1 开始；angle 可选: 0/90/180/270")
        print("  示例: py cli.py --manual 合同.pdf 9:90 20:180 21:90 26:270")
        print()
        print("【只看报告】打印自动检测报告（不修改文件）:")
        print("  用法: py cli.py --dry-run <input.pdf>")
        sys.exit(0)

    arg1 = sys.argv[1]

    # === 手动修正模式 ===
    if arg1 == "--manual":
        if len(sys.argv) < 4:
            print("错误: --manual 需要 <input.pdf> 和 <page:angle> 参数")
            sys.exit(1)
        input_path = sys.argv[2]
        page_rotations = {}
        for item in sys.argv[3:]:
            try:
                page_str, angle_str = item.split(":")
                page_rotations[int(page_str)] = int(angle_str)
            except (ValueError, IndexError):
                print(f"警告: 跳过格式错误的参数 '{item}' (应为 page:angle)")

        if not os.path.exists(input_path):
            print(f"错误: 文件不存在 - {input_path}")
            sys.exit(1)

        if not page_rotations:
            print("错误: 未指定任何 page:angle")
            sys.exit(1)

        rotator = PDFRotator()
        print(f"【手动模式】开始处理文件: {input_path}")
        print(f"  待修正页面: {sorted(page_rotations.items())}")

        result = rotator.process_file_manual(input_path, page_rotations)
        if result["success"]:
            print("处理成功!")
            _print_result_details(result)
            report_path = _make_report_path(result, "manual_report.json")
            rotator.generate_report_json([result], report_path)
            print(f"  报告已生成: {report_path}")
        else:
            print(f"处理失败: {result.get('message', '未知错误')}")
        sys.exit(0 if result["success"] else 1)

    # === 只看报告（不写文件）模式 ===
    if arg1 == "--dry-run":
        if len(sys.argv) < 3:
            print("错误: --dry-run 需要 <input.pdf>")
            sys.exit(1)
        input_path = sys.argv[2]
        if not os.path.exists(input_path):
            print(f"错误: 文件不存在 - {input_path}")
            sys.exit(1)
        rotator = PDFRotator()
        print(f"【只读报告模式】分析文件: {input_path}")
        result = rotator.analyze_file(input_path, confidence_threshold=0.5)
        if result["success"]:
            print(f"  总页数: {result['total_pages']}")
            print(f"  建议修正: {result['corrected_pages']} 页")
            if result.get("details"):
                print("  每页分析:")
                for detail in result["details"]:
                    print(f"    第{detail['page']}页: "
                          f"检测到{detail['detected_angle']}° "
                          f"(置信度:{detail['confidence']}%, "
                          f"方法:{detail.get('method','?')})")
            print("\n提示: 如某页方向仍不正确，可以用 --manual 模式强制修正。")
        else:
            print(f"分析失败: {result.get('message','未知错误')}")
        sys.exit(0)

    # === 自动模式（默认） ===
    input_path = arg1
    output_dir = sys.argv[2] if len(sys.argv) > 2 else None

    if not os.path.exists(input_path):
        print(f"错误: 文件不存在 - {input_path}")
        sys.exit(1)
    if not input_path.lower().endswith(".pdf"):
        print("错误: 只支持 PDF 文件")
        sys.exit(1)

    rotator = PDFRotator()
    print(f"开始处理文件: {input_path}")

    if output_dir:
        os.makedirs(output_dir, exist_ok=True)
        filename = os.path.basename(input_path)
        output_path = PDFRotator.make_output_path(input_path, output_dir=output_dir)
        result = rotator.process_file(input_path, output_path)
    else:
        result = rotator.process_file(input_path)

    if result["success"]:
        print("处理成功!")
        _print_result_details(result)
        report_path = _make_report_path(result, "processing_report.json")
        rotator.generate_report_json([result], report_path)
        print(f"处理报告已生成: {report_path}")
        print("\n提示: 如果某些页面方向仍然不正确，可使用 --manual 模式强制修正。")
    else:
        print(f"处理失败: {result.get('message', '未知错误')}")


if __name__ == "__main__":
    main()
