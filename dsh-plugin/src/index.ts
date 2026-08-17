/**
 * @lynli/dsh-tool-scan-corrector — DSH 工具插件主入口
 *
 * 遵循 Cordis 插件规范：默认导出 { name, apply }
 *  - name: 插件 ID，DSH 插件名册唯一标识
 *  - apply(ctx): 插件挂载钩子，在 DSH 宿主启动时调用
 *
 * 本插件向 ToolRegistry 注册一个工具：scan_corrector
 *  Agent 会根据 description + schema 自动选择何时调用它。
 */

import type { Context, Service } from '@deepseek-ai/cordis';
import { executeScanCorrector } from './runner';
import type { PageCorrectionDetail, ScanCorrectorParams } from './types';

// ---------------------------------------------------------------------------
// 插件元数据
// ---------------------------------------------------------------------------

export const name = 'tool-scan-corrector';

// ---------------------------------------------------------------------------
// 参数 JSON Schema（对应 dsh-tools.register 的 parameters 字段）
// 严格 Draft-07 风格，会被 assertSupportedJsonSchema 校验
// ---------------------------------------------------------------------------

const PARAMETERS_SCHEMA = {
  type: 'object',
  $schema: 'http://json-schema.org/draft-07/schema#',
  required: ['input_path'],
  additionalProperties: false,
  properties: {
    input_path: {
      type: 'string',
      minLength: 1,
      description:
        '【必填】需要方向修正的 PDF 文件的**绝对路径**。必须是 .pdf 结尾，且文件存在。',
    },
    output_dir: {
      type: 'string',
      minLength: 1,
      description:
        '【可选】输出目录路径。若未提供，修正后的 PDF 将默认写入输入文件所在目录，文件名追加 "_fixed" 后缀。',
    },
    mode: {
      type: 'string',
      enum: ['auto', 'dry-run', 'manual'],
      default: 'auto',
      description: [
        '运行模式，三选一：',
        '  • auto    （默认）自动检测每页方向并旋转修正，适合初次处理',
        '  • dry-run 不修改文件，只输出方向检测报告（总页数、建议修正页数、每页置信度与方法），',
        '            适合先评估文件情况再决定是否修正，或定位疑难页',
        '  • manual  手动强制旋转指定页面，当 auto 模式有漏检页时结合 dry-run 报告使用',
      ].join('\n'),
    },
    manual_pages: {
      type: 'array',
      items: {
        type: 'string',
        pattern: '^\\d+:(0|90|180|270)$',
      },
      description:
        '【仅 manual 模式必填】页码:角度数组，页码从 1 开始，角度仅支持 0 / 90 / 180 / 270。' +
        '示例：["3:90", "5:180", "12:270"] 表示将第 3 页顺时针旋转 90 度，第 5 页旋转 180 度，第 12 页旋转 270 度。',
    },
    confidence_threshold: {
      type: 'number',
      minimum: 0,
      maximum: 1,
      default: 0.5,
      description:
        '【可选】置信度阈值 0~1，默认 0.5。检测置信度低于此阈值的页面不会被自动旋转，' +
        '仅在报告中标记为需人工检查。值越高越保守（漏检多，误转少）；值越低越激进（误转多，漏检少）。' +
        '普通扫描件建议 0.5；极高准确率要求建议 0.7；批量快速处理建议 0.3。',
    },
    timeout_ms: {
      type: 'integer',
      minimum: 1000,
      default: 300000,
      description:
        '【可选】单次执行超时（毫秒），默认 300_000 ms = 5 分钟。' +
        '超过 100 页的大 PDF 可适当调大（如 600_000）。',
    },
  },
  allOf: [
    {
      // 当 mode=manual 时，manual_pages 必须存在且非空
      if: { properties: { mode: { const: 'manual' } } },
      then: {
        required: ['manual_pages'],
        properties: {
          manual_pages: { minItems: 1 },
        },
      },
    },
  ],
} as const;

// ---------------------------------------------------------------------------
// 返回值 JSON Schema（对应 output.schema，必须是合法 Draft-07）
// execute 返回的是 ScanCorrectorOutput（成功对象 / 失败对象二选一）
// ---------------------------------------------------------------------------

const PAGE_DETAIL_SCHEMA = {
  type: 'object',
  properties: {
    page: { type: 'integer' },
    detected_angle: { type: 'integer', enum: [0, 90, 180, 270] },
    correction_angle: { type: 'integer', enum: [0, 90, 180, 270] },
    confidence: { type: 'number' },
    method: { type: 'string' },
    skipped: { type: 'boolean' },
    reason: { type: 'string' },
  },
  required: ['page', 'detected_angle', 'correction_angle', 'confidence', 'method'],
  additionalProperties: true,
} as const;

const OUTPUT_SCHEMA = {
  oneOf: [
    {
      title: 'ScanCorrectorSuccess',
      type: 'object',
      required: ['success', 'input_path', 'mode', 'summary'],
      additionalProperties: true,
      properties: {
        success: { type: 'boolean', const: true },
        input_path: { type: 'string' },
        output_path: { type: 'string' },
        total_pages: { type: 'integer' },
        corrected_pages: { type: 'integer' },
        mode: { type: 'string', enum: ['auto', 'dry-run', 'manual'] },
        details: { type: 'array', items: PAGE_DETAIL_SCHEMA },
        report_path: { type: 'string' },
        summary: { type: 'string' },
      },
    },
    {
      title: 'ScanCorrectorError',
      type: 'object',
      required: ['success', 'error'],
      additionalProperties: true,
      properties: {
        success: { type: 'boolean', const: false },
        error: { type: 'string' },
        exit_code: { type: 'integer' },
        stderr: { type: 'string' },
        stdout: { type: 'string' },
      },
    },
  ],
} as const;

// ---------------------------------------------------------------------------
// Tool description —— 极其重要，决定 agent 会不会选它
// ---------------------------------------------------------------------------
// 写 description 的原则：
//   1. 开头一句话说清工具是干什么的（给模型"一眼理解"的钩子）
//   2. 列出"用户会怎么说"的触发词（用户自然语言描述的关键词映射）
//   3. 列出"不要用我"的反模式（避免模型在不合适场景乱调）
//   4. 简要说明 3 种模式的选用建议
//   5. 用自然语言，不要用太技术的词

const TOOL_DESCRIPTION = [
  '【工具名】scan_corrector —— 扫描件 / PDF 页面方向智能纠偏工具。',
  '',
  '【功能】自动检测 PDF 中方向错误的页面（颠倒 180°、向左/向右旋转 90°/270°、横版竖版混排），',
  '逐页独立判定后批量旋转修正，并输出可解释的 JSON 修正报告（检测方法、置信度、每页详情）。',
  '所有处理 100% 在本地完成，无需联网，文件不离开用户电脑。',
  '',
  '【什么时候调用我——用户说这些话时】',
  '  • "这个 PDF / 扫描件方向倒了 / 歪了 / 是横的，帮我扶正 / 旋转 / 纠正方向"',
  '  • "扫描件第 N 页是倒的，帮我转一下"',
  '  • "合同 / 发票 / 档案 / 试卷 / 审计底稿方向不对，批量处理一下"',
  '  • "先看看这份 PDF 有多少页方向有问题（不修改）"',
  '  • "这份 PDF 打印出来是歪的 / 阅读器显示是倒的"',
  '',
  '【什么时候不要调用我】',
  '  • 不是 PDF 文件（是 Word / Excel / 图片单张等）—— 我只处理 .pdf',
  '  • 用户要做 OCR 文字识别本身 —— 我只管方向，不做文字识别',
  '  • PDF 已经是方向正确的 —— 直接告诉用户无需处理，不要浪费时间调用',
  '',
  '【三种模式选用建议】',
  '  1. 初次处理不知道情况 → 用 dry-run 先看报告，告诉用户"一共 X 页，Y 页建议修正，其中 Z 页置信度较低你确认下"',
  '  2. 用户说"直接改" / 常见扫描件（合同/发票等） → 用 auto 模式直接处理，处理完把结果摘要汇报给用户',
  '  3. auto 模式有漏检页（用户指出某页仍不对） / 用户明确指定旋转 → 用 manual 模式精确指定页码和角度',
  '',
  '【注意事项】',
  '  • 只支持 90° 的整数倍旋转（0/90/180/270），不支持 1°~89° 任意小角度',
  '  • 180° 倒置检测极其保守，如果漏检请用 manual 模式强制 180°',
  '  • 处理报告 JSON 默认写入输出文件同级目录，文件名 processing_report.json 或 manual_report.json',
].join('\n');

// ---------------------------------------------------------------------------
// 主函数：Cordis 插件 apply
// ---------------------------------------------------------------------------
// 标准 DSH 工具插件模式：
//   • apply.inject = ['tools'] 声明依赖 DSH 工具注册表服务
//     （这是 dsh-agent-loop、dsh-plan-mode、dsh-mcp-client、dsh-tool-web 等
//      所有官方工具插件统一的注入方式，DSH Host Runner 会在注入 tools 后才调用 apply）
//   • ctx.tools.register(...) 直接注册，无需手动探测服务名
//   • 注册失败抛错（DSH Loader 会记录失败日志，不影响 profile 其他插件加载）
//   • dispose 钩子注销工具

export const inject = ['tools'] as const;

export async function apply(ctx: Context & { tools: any }): Promise<void> {
  // 从注入拿到工具注册表（apply.inject = ['tools'] 保证此处非空）
  // 为兼容 DSH 旧版本或未走 inject 路径的 profile，做一次兜底检查
  const registry =
    ctx.tools ??
    (typeof (ctx as any).service === 'function' ? (ctx as any).service?.('tools') : null);

  if (!registry || typeof registry.register !== 'function') {
    ctx.logger?.warn?.(
      '[tool-scan-corrector] 未找到 DSH 工具注册表 (ctx.tools)，跳过工具注册。' +
        '请确认 profile 中已包含 dsh-tools/base layer，且插件声明了 inject: ["tools"]。'
    );
    return;
  }

  // ---------- 工具实现 ----------
  const toolImpl = async (rawParams: Record<string, unknown>) => {
    const params = rawParams as unknown as ScanCorrectorParams;
    ctx.logger?.info?.(`[tool-scan-corrector] 调用开始 mode=${params.mode || 'auto'} file=${params.input_path}`);

    const result = await executeScanCorrector(params);

    if (result.success) {
      ctx.logger?.info?.(`[tool-scan-corrector] 调用成功 ${result.summary}`);
      return result;
    } else {
      ctx.logger?.warn?.(`[tool-scan-corrector] 调用失败 ${result.error}`);
      // 抛出错误让 DSH agent 层做决策（重试 / 换工具 / 告诉用户）
      const err = new Error(result.error);
      (err as any).exit_code = result.exit_code;
      (err as any).stderr = result.stderr;
      throw err;
    }
  };

  // ---------- 注册工具 ----------
  try {
    registry.register({
      // ================ DSH 规范必填字段 ================
      name: 'scan_corrector',
      description: TOOL_DESCRIPTION,
      parameters: PARAMETERS_SCHEMA,
      // 工具返回值的 schema + 渲染函数（register 强校验，缺一不可）
      output: {
        schema: OUTPUT_SCHEMA,
        /**
         * DSH GUI 面板渲染工具执行结果用（给人类用户看的）。
         * 官方所有工具统一写法：return [{type:'text', text:'Markdown 文本'}] 数组。
         */
        render(_args: unknown, value: unknown) {
          const v = value as any;
          const lines: string[] = [];
          if (!v || typeof v !== 'object') {
            return [{ type: 'text', text: '📄 扫描件纠偏（无返回数据）' }] as const;
          }

          if (v.success === true) {
            lines.push('# 📄 扫描件纠偏 — 执行成功');
            lines.push('');
            lines.push(`**模式**：\`${v.mode || 'auto'}\``);
            lines.push('');
            lines.push(`- **输入文件**：\`${v.input_path || '—'}\``);
            if (v.output_path) lines.push(`- **修正后 PDF**：\`${v.output_path}\``);
            if (v.report_path) lines.push(`- **JSON 报告**：\`${v.report_path}\``);
            lines.push(`- **总页数**：${v.total_pages ?? '未知'}`);
            lines.push(`- **已修正**：${v.corrected_pages ?? '未知'} 页`);
            if (v.summary) lines.push(`\n> ${v.summary}`);

            // 如果有每页详情，打印前 15 页（太长截断）
            const details: PageCorrectionDetail[] | undefined = v.details;
            if (details && details.length > 0) {
              lines.push('');
              lines.push('## 页面修正详情');
              lines.push('| 页码 | 检测角度 | 实际旋转 | 置信度 | 方法 | 备注 |');
              lines.push('|:-:|:-:|:-:|:-:|:--|:--|');
              const showList = details.slice(0, 15);
              for (const d of showList) {
                const skip = d.skipped ? `⚠️ ${d.reason || '跳过'}` : (d.correction_angle > 0 ? '已修正' : '方向正确');
                lines.push(
                  `| ${d.page} | ${d.detected_angle}° | ${d.correction_angle}° | ${d.confidence}% | \`${d.method}\` | ${skip} |`
                );
              }
              if (details.length > 15) {
                lines.push(`| … | | | | | 其余 ${details.length - 15} 页省略，详见 JSON 报告 |`);
              }
            }
          } else {
            lines.push('# ⚠️ 扫描件纠偏 — 执行失败');
            lines.push('');
            lines.push(`**错误信息**：${v.error || '未知错误'}`);
            if (typeof v.exit_code === 'number') lines.push(`- **退出码**：${v.exit_code}`);
            if (v.stderr) lines.push(`\n\`\`\`\n${String(v.stderr).slice(0, 1500)}\n\`\`\``);
          }

          return [{ type: 'text', text: lines.join('\n') }] as const;
        },
      },
      // 默认执行超时：10 分钟（用户还可以在参数 timeout_ms 里单独覆盖单次调用）
      timeoutMs: 10 * 60 * 1000,

      execute: toolImpl,

      // ================ 以下字段 register 不强校验，可留作元数据 ================
      // id 作为注册时的额外机器标识（注销时用），displayName/icon 留给未来面板展示
      id: 'scan-corrector',
      displayName: '扫描件智能纠偏',
      icon: '📄🔧',
      categories: ['document', 'pdf', 'ocr', 'local-only'],
      security: {
        network: false,
        filesystem: 'read-write',
        shell: true,
      },
    });

    ctx.logger?.info?.('[tool-scan-corrector] 工具 scan_corrector 注册成功');
  } catch (e: any) {
    ctx.logger?.error?.(`[tool-scan-corrector] 工具注册失败: ${e?.message || String(e)}`);
    throw e;
  }

  // ---------- 插件卸载清理 ----------
  ctx.on?.('dispose', () => {
    try {
      if (typeof registry.unregister === 'function') {
        registry.unregister?.('scan-corrector');
        registry.unregister?.('scan_corrector');
      }
      ctx.logger?.info?.('[tool-scan-corrector] 已卸载');
    } catch {
      /* ignore */
    }
  });
}

// 给 apply 函数挂 inject 属性（两种 Cordis 风格都兼容）：
//   风格 A：模块级导出 inject 常量 (apply 可访问)
//   风格 B：apply.inject = ['tools'] (部分 Cordis 插件框架识别)
(apply as any).inject = inject;

// ---------------------------------------------------------------------------
// 默认导出（Cordis 插件两种导入方式都兼容：命名导入 / 默认导入）
// ---------------------------------------------------------------------------
export default { name, inject, apply };
