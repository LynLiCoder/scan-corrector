/**
 * scan-corrector CLI 调用封装层
 *
 * 职责：
 *  1. 探测 CLI 可执行位置（支持 PATH 注册命令 / venv 安装 / python -m 回退）
 *  2. 根据参数组装 argv
 *  3. 执行子进程，收集 stdout/stderr，统一成功/失败返回格式
 *  4. 从 stdout 中解析关键信息（输出路径、修正页数等）
 */

import * as fs from 'fs';
import * as path from 'path';
import { spawn, SpawnOptions } from 'child_process';
import {
  CliExecutionContext,
  CliLocation,
  PageCorrectionDetail,
  RunMode,
  ScanCorrectorError,
  ScanCorrectorOutput,
  ScanCorrectorParams,
  ScanCorrectorResult,
} from './types';

// ---------------------------------------------------------------------------
// 常量
// ---------------------------------------------------------------------------

const DEFAULT_TIMEOUT_MS = 5 * 60 * 1000; // 5 分钟
const MAX_BUFFER = 10 * 1024 * 1024;      // 10MB stdout 上限

// ---------------------------------------------------------------------------
// CLI 位置探测
// ---------------------------------------------------------------------------

/**
 * 按优先级探测 scan-corrector 可执行文件的位置
 * 优先级：
 *   1. 环境变量 SCAN_CORRECTOR_CLI 指定的路径（最高，方便用户显式指定）
 *   2. PATH 中的 `scan-corrector` 命令（pip install 后自动注册）
 *   3. 常见 venv 位置（<workspace>/.venv/bin/scan-corrector / .venv/Scripts/scan-corrector.exe）
 *   4. 回退为 `python -m cli` 形式，要求当前目录是 scan-corrector 源码根
 */
export async function detectCli(cwd?: string): Promise<CliLocation> {
  // 1) 环境变量显式指定
  if (process.env.SCAN_CORRECTOR_CLI) {
    const p = process.env.SCAN_CORRECTOR_CLI;
    if (fs.existsSync(p)) {
      return { command: p, source: 'venv' };
    }
    // 可能是不带路径的命令名，交给 PATH 解析
    return { command: p, source: 'path' };
  }

  // 2) PATH 中查找
  const inPath = await commandExists('scan-corrector');
  if (inPath) {
    return { command: 'scan-corrector', source: 'path' };
  }

  // 3) 常见 venv 位置
  const candidates: string[] = [];
  const workspaceDirs = [cwd || process.cwd(), process.cwd()];
  for (const wd of workspaceDirs) {
    candidates.push(path.join(wd, '.venv', 'bin', 'scan-corrector'));
    candidates.push(path.join(wd, '.venv', 'Scripts', 'scan-corrector.exe'));
    candidates.push(path.join(wd, 'venv', 'bin', 'scan-corrector'));
    candidates.push(path.join(wd, 'venv', 'Scripts', 'scan-corrector.exe'));
  }
  for (const cand of candidates) {
    if (fs.existsSync(cand)) {
      return { command: cand, source: 'venv' };
    }
  }

  // 4) 回退：python -m cli（要求运行目录是项目根且存在 cli.py）
  for (const wd of workspaceDirs) {
    if (fs.existsSync(path.join(wd, 'cli.py'))) {
      return {
        command: process.platform === 'win32' ? 'python' : 'python3',
        source: 'fallback-python-module',
      };
    }
  }

  return { command: '', source: 'not-found' };
}

/** 小工具：判断命令是否存在于 PATH */
async function commandExists(cmd: string): Promise<boolean> {
  const isWin = process.platform === 'win32';
  const probe = isWin
    ? spawn('where', [cmd], { stdio: 'ignore' })
    : spawn('which', [cmd], { stdio: 'ignore' });
  return new Promise<boolean>((resolve) => {
    probe.on('close', (code) => resolve(code === 0));
    probe.on('error', () => resolve(false));
  });
}

// ---------------------------------------------------------------------------
// 参数校验 + argv 组装
// ---------------------------------------------------------------------------

export function validateParams(params: ScanCorrectorParams): string | null {
  if (!params.input_path) return '缺少必填参数 input_path';
  if (!fs.existsSync(params.input_path)) return `文件不存在: ${params.input_path}`;
  if (!params.input_path.toLowerCase().endsWith('.pdf')) return '仅支持 PDF 文件';

  const mode: RunMode = (params.mode as RunMode) || 'auto';
  if (!['auto', 'dry-run', 'manual'].includes(mode)) {
    return `mode 非法: ${mode}，应为 auto / dry-run / manual`;
  }

  if (mode === 'manual') {
    if (!params.manual_pages || params.manual_pages.length === 0) {
      return 'manual 模式必须提供 manual_pages 数组，如 ["3:90"]';
    }
    for (const item of params.manual_pages) {
      if (!/^\d+:(0|90|180|270)$/.test(item)) {
        return `manual_pages 项格式错误: ${item}（应为 "页码:角度"，角度仅 0/90/180/270）`;
      }
    }
  }

  if (params.confidence_threshold !== undefined) {
    if (params.confidence_threshold < 0 || params.confidence_threshold > 1) {
      return 'confidence_threshold 应在 0~1 之间';
    }
  }

  if (params.timeout_ms !== undefined && params.timeout_ms <= 0) {
    return 'timeout_ms 必须 > 0';
  }
  return null;
}

export function buildArgv(params: ScanCorrectorParams, cliSource: CliLocation['source']): string[] {
  const mode: RunMode = (params.mode as RunMode) || 'auto';
  const argv: string[] = [];

  // 回退模式：前缀 "cli.py"
  if (cliSource === 'fallback-python-module') {
    argv.push('cli.py');
  }

  if (mode === 'dry-run') {
    argv.push('--dry-run', params.input_path);
  } else if (mode === 'manual') {
    argv.push('--manual', params.input_path, ...(params.manual_pages || []));
  } else {
    // auto
    argv.push(params.input_path);
    if (params.output_dir) argv.push(params.output_dir);
  }
  return argv;
}

// ---------------------------------------------------------------------------
// 执行子进程
// ---------------------------------------------------------------------------

export interface SpawnResult {
  code: number | null;
  stdout: string;
  stderr: string;
  signal: NodeJS.Signals | null;
}

export function runCli(
  command: string,
  argv: string[],
  ctx: CliExecutionContext,
): Promise<SpawnResult> {
  return new Promise((resolve, reject) => {
    // 强制 Python 使用 UTF-8 输出（修复 Windows GBK 编码导致中文乱码）
    // PYTHONIOENCODING=utf-8 : Python 3.x 标准环境变量，强制 stdin/stdout/stderr 用 UTF-8
    // PYTHONUTF8=1           : Python 3.7+ UTF-8 Mode，全面启用 UTF-8（覆盖系统默认 cp936/GBK）
    // LANG/LC_ALL           : 兜底，部分 Python 库仍会读 locale
    const env: NodeJS.ProcessEnv = {
      ...process.env,
      PYTHONIOENCODING: 'utf-8',
      PYTHONUTF8: '1',
      LANG: 'en_US.UTF-8',
      LC_ALL: 'en_US.UTF-8',
      ...(ctx.env || {}),
    };

    const opts: SpawnOptions = {
      cwd: ctx.cwd || process.cwd(),
      env,
      windowsHide: true,
    };

    let timedOut = false;
    let proc: ReturnType<typeof spawn> | null = null;

    try {
      proc = spawn(command, argv, opts);
    } catch (e) {
      reject(e);
      return;
    }

    const timeout = setTimeout(() => {
      timedOut = true;
      try { proc?.kill('SIGTERM'); } catch {}
      setTimeout(() => {
        try { proc?.kill('SIGKILL'); } catch {}
      }, 5_000);
    }, ctx.timeoutMs);

    const stdoutChunks: Buffer[] = [];
    const stderrChunks: Buffer[] = [];
    let stdoutLen = 0;
    let stderrLen = 0;

    if (proc.stdout) {
      proc.stdout.on('data', (d: Buffer) => {
        if (stdoutLen < MAX_BUFFER) {
          stdoutChunks.push(d);
          stdoutLen += d.length;
        }
      });
    }
    if (proc.stderr) {
      proc.stderr.on('data', (d: Buffer) => {
        if (stderrLen < MAX_BUFFER) {
          stderrChunks.push(d);
          stderrLen += d.length;
        }
      });
    }

    proc.on('error', (err) => {
      clearTimeout(timeout);
      reject(err);
    });

    proc.on('close', (code, signal) => {
      clearTimeout(timeout);
      const stdout = Buffer.concat(stdoutChunks).toString('utf-8');
      const stderr = Buffer.concat(stderrChunks).toString('utf-8');
      if (timedOut) {
        resolve({
          code: code ?? -1,
          stdout,
          stderr: (stderr ? stderr + '\n' : '') + `[scan-corrector 插件] 执行超时（> ${ctx.timeoutMs} ms），已终止进程`,
          signal,
        });
      } else {
        resolve({ code, stdout, stderr, signal });
      }
    });
  });
}

// ---------------------------------------------------------------------------
// stdout 解析 —— 从 CLI 打印的内容提取结构化结果
// ---------------------------------------------------------------------------

function extractLineValue(stdout: string, label: string): string | undefined {
  const re = new RegExp(`^\\s*${label}[:：]\\s*(.+)$`, 'mi');
  const m = stdout.match(re);
  return m ? m[1].trim() : undefined;
}

function extractInt(stdout: string, label: string): number | undefined {
  const v = extractLineValue(stdout, label);
  if (v === undefined) return undefined;
  const n = parseInt(v, 10);
  return isNaN(n) ? undefined : n;
}

/**
 * 解析 CLI 输出中的详情段落，形如：
 *   修正详情:
 *     第3页: 检测90° -> 旋转90° (方法:tess_hough_0, 置信度:92%)
 *     第5页: 检测0° -> [跳过, 置信度不足] (方法:tesseract_high, 置信度:18%)
 */
function parseDetails(stdout: string): PageCorrectionDetail[] | undefined {
  const lines = stdout.split(/\r?\n/);
  const result: PageCorrectionDetail[] = [];
  let inSection = false;

  const pageRe = /第\s*(\d+)\s*页[:：]\s*检测\s*(\d+)°\s*->\s*(?:\[跳过,\s*([^\]]+)\]|旋转\s*(\d+)°)\s*\(方法[:：]([^,]+),\s*置信度[:：](\d+)%\s*\)/;

  for (const line of lines) {
    if (/修正详情[:：]/.test(line)) {
      inSection = true;
      continue;
    }
    if (!inSection) continue;
    if (line.trim() === '' || /报告已生成|处理报告已生成/.test(line)) {
      inSection = false;
      continue;
    }
    const m = line.match(pageRe);
    if (m) {
      const [, page, detected, skipReason, rotation, method, conf] = m;
      const skipped = !!skipReason;
      result.push({
        page: parseInt(page, 10),
        detected_angle: safeAngle(detected),
        correction_angle: skipped ? 0 : safeAngle(rotation),
        confidence: parseInt(conf, 10),
        method: method.trim(),
        skipped,
        reason: skipped ? skipReason.trim() : undefined,
      });
    }
  }
  return result.length > 0 ? result : undefined;
}

function safeAngle(s: string): 0 | 90 | 180 | 270 {
  const n = parseInt(s, 10);
  if (n === 90 || n === 180 || n === 270) return n;
  return 0;
}

// ---------------------------------------------------------------------------
// 对外统一入口：校验 → 探测 → 运行 → 解析
// ---------------------------------------------------------------------------

export async function executeScanCorrector(
  params: ScanCorrectorParams,
): Promise<ScanCorrectorOutput> {
  // 1) 参数校验
  const vErr = validateParams(params);
  if (vErr) {
    return { success: false, error: vErr };
  }

  // 2) 探测 CLI
  const cwd = params.output_dir
    ? path.dirname(path.resolve(params.output_dir))
    : path.dirname(path.resolve(params.input_path));
  const loc = await detectCli(cwd);

  if (loc.source === 'not-found') {
    return {
      success: false,
      error:
        '未找到 scan-corrector CLI。请先安装：\n' +
        '  1) pip install scan-corrector   # 从 PyPI 安装\n' +
        '  2) 或在项目根目录执行 pip install .\n' +
        '  3) 或设置环境变量 SCAN_CORRECTOR_CLI=<可执行文件路径>',
    };
  }

  // 3) 组装 argv + 运行
  const argv = buildArgv(params, loc.source);
  const timeoutMs = params.timeout_ms ?? DEFAULT_TIMEOUT_MS;

  let runResult: SpawnResult;
  try {
    runResult = await runCli(loc.command, argv, { cwd, timeoutMs });
  } catch (e: any) {
    return {
      success: false,
      error: `启动 scan-corrector 子进程失败：${e?.message || String(e)}`,
    };
  }

  const { code, stdout, stderr } = runResult;

  // 4) 整理输出
  if (code === 0) {
    const output_path = extractLineValue(stdout, '输出文件');
    const total_pages = extractInt(stdout, '总页数');
    const corrected_pages = extractInt(stdout, '修正页数');
    const report_path =
      extractLineValue(stdout, '报告已生成') ||
      extractLineValue(stdout, '处理报告已生成');
    const details = parseDetails(stdout);
    const summary = buildSummary(stdout, params);

    const result: ScanCorrectorResult = {
      success: true,
      input_path: path.resolve(params.input_path),
      mode: (params.mode as RunMode) || 'auto',
      summary,
    };
    if (output_path) result.output_path = path.resolve(output_path);
    if (total_pages !== undefined) result.total_pages = total_pages;
    if (corrected_pages !== undefined) result.corrected_pages = corrected_pages;
    if (report_path) result.report_path = path.resolve(report_path);
    if (details) result.details = details;
    return result;
  } else {
    return {
      success: false,
      error:
        extractFirstErrorLine(stderr || stdout) ||
        `scan-corrector 异常退出 (exit code ${code ?? 'null'})`,
      exit_code: code ?? undefined,
      stderr: stderr || undefined,
      stdout: stdout || undefined,
    } as ScanCorrectorError;
  }
}

function buildSummary(stdout: string, params: ScanCorrectorParams): string {
  const mode = params.mode || 'auto';
  const modeZh = mode === 'auto' ? '自动修正' : mode === 'dry-run' ? '检测报告' : '手动修正';
  const total = extractInt(stdout, '总页数');
  const corrected = extractInt(stdout, '修正页数');
  const report = extractLineValue(stdout, '报告已生成') || extractLineValue(stdout, '处理报告已生成');
  const parts: string[] = [`[${modeZh}] ${path.basename(params.input_path)}`];
  if (total !== undefined) parts.push(`共 ${total} 页`);
  if (corrected !== undefined) parts.push(`修正 ${corrected} 页`);
  if (report) parts.push(`报告: ${path.basename(report)}`);
  return parts.join(' | ');
}

function extractFirstErrorLine(text: string): string | undefined {
  for (const line of text.split(/\r?\n/)) {
    const t = line.trim();
    if (!t) continue;
    if (/^错误[:：]/.test(t)) return t.replace(/^错误[:：]\s*/, '');
  }
  return undefined;
}
