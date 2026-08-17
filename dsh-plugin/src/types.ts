/**
 * scan-corrector DSH 插件 —— 类型定义
 */

// ============ 工具输入参数 ============

/** 运行模式 */
export type RunMode = 'auto' | 'dry-run' | 'manual';

/** 工具调用参数 schema（与 DSH ToolRegistry schema 对应） */
export interface ScanCorrectorParams {
  /** 要修正的 PDF 文件绝对路径（必填） */
  input_path: string;
  /** 可选：输出目录，默认写入输入文件同级目录 */
  output_dir?: string;
  /** 运行模式
   * - auto:    自动检测并修正（默认）
   * - dry-run: 仅输出检测报告，不修改文件
   * - manual:  手动指定页码旋转角度
   */
  mode?: RunMode;
  /** manual 模式下必填，页码:角度 数组
   *  示例: ["3:90", "5:180", "12:270"]
   *  页码从 1 开始，角度仅支持 0 / 90 / 180 / 270
   */
  manual_pages?: string[];
  /** 置信度阈值（0~1），低于此值的页面不旋转，仅在报告中标记。默认 0.5 */
  confidence_threshold?: number;
  /** 超时时间（毫秒），默认 300_000（5 分钟），大文件可适当调大 */
  timeout_ms?: number;
}

// ============ 工具输出结果 ============

/** 单页修正详情（对应 Python 侧 details 字段） */
export interface PageCorrectionDetail {
  page: number;
  detected_angle: 0 | 90 | 180 | 270;
  correction_angle: 0 | 90 | 180 | 270;
  confidence: number;
  method: string;
  skipped?: boolean;
  reason?: string;
}

/** CLI 执行成功返回结构 */
export interface ScanCorrectorResult {
  success: true;
  input_path: string;
  output_path?: string;
  /** 总页数（从 stdout 解析，极少数情况解析不到，留空） */
  total_pages?: number;
  /** 修正页数（同上） */
  corrected_pages?: number;
  mode: RunMode;
  details?: PageCorrectionDetail[];
  report_path?: string;
  /** CLI 标准输出的摘要文本，给 agent 快速浏览 */
  summary: string;
}

/** CLI 执行失败返回结构 */
export interface ScanCorrectorError {
  success: false;
  error: string;
  exit_code?: number;
  stderr?: string;
  stdout?: string;
}

export type ScanCorrectorOutput = ScanCorrectorResult | ScanCorrectorError;

// ============ 内部类型 ============

/** CLI 可执行位置检测结果 */
export interface CliLocation {
  command: string;          // 实际调用的命令（可能是完整路径）
  source: 'path' | 'venv' | 'fallback-python-module' | 'not-found';
  version?: string;         // 如果能探测到版本号
}

/** CLI 执行上下文 */
export interface CliExecutionContext {
  cwd?: string;
  timeoutMs: number;
  env?: NodeJS.ProcessEnv;
}
