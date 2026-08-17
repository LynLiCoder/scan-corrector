/**
 * DSH / Cordis 运行时依赖类型占位 shim
 *
 * 说明：
 * @deepseek-ai/cordis、@deepseek-ai/dsh-tools
 * 这些包由 DSH 宿主（profile 运行时）提供，在本地开发环境中不直接安装。
 * 为了让 TypeScript 编译通过且插件代码类型安全，这里给它们提供足够的 minimal 类型声明。
 *
 * 已通过 DSH 安装目录 pnpm-lock + dsh-cordis-host-runner 源码确认的事实：
 *   • 工具注册表包名是 @deepseek-ai/dsh-tools（复数，不是单数 dsh-tool）
 *   • 所有官方插件（dsh-agent-loop、dsh-plan-mode、dsh-mcp-client、dsh-tool-web、
 *     dsh-spill-policy、dsh-cordis-host-runner）统一使用：
 *       static inject = ["tools"]
 *       ctx.tools.register(...)
 *       ctx.tools.unregister(...)
 *   • 工具服务名叫 "tools"（字符串常量），通过 ctx.tools 属性直接访问
 *
 * 当在实际 DSH 环境中运行时，这些包会由宿主真正提供，本 shim 仅用于开发/编译期。
 */

declare module '@deepseek-ai/cordis' {
  /**
   * Cordis 插件上下文。
   * DSH 工具插件 inject: ['tools'] 后，ctx.tools 非空。
   */
  export interface Context {
    /** 日志器（可选，不保证一定存在） */
    logger?: {
      info?: (...args: any[]) => void;
      warn?: (...args: any[]) => void;
      error?: (...args: any[]) => void;
      debug?: (...args: any[]) => void;
    };

    /**
     * 按名称获取服务（inject: ['tools'] 声明后也会挂 ctx.tools 属性）
     */
    service?: <T = any>(name: string) => T;

    /**
     * 注册生命周期钩子
     */
    on?: (event: 'dispose' | string, handler: () => void) => void;

    /**
     * DSH 工具注册表（插件声明 inject: ['tools'] 后由宿主注入到这里）
     */
    tools?: import('@deepseek-ai/dsh-tools').ToolRegistry;
  }

  /** 服务基类标记 */
  export abstract class Service {}
}

declare module '@deepseek-ai/dsh-tools' {
  /**
   * DSH 工具注册表 (Tools Registry)。
   * 通过 `inject: ['tools']` 获取后调用 register / unregister。
   * 仅声明插件实际使用到的最小字段集合。
   */
  export interface ToolRegistry {
    register(definition: ToolDefinition): void;
    unregister(idOrName: string): void;
  }

  /**
   * 工具定义（DSH 原生工具注册格式，与 dsh-tools/lib/types/schema.js/Proxy.register contract 一致）。
   * 已通过 DSH 安装目录 dsh-tools@0.1.0-rc.6 源码精确核验：
   *   • name / description / parameters / output / execute 为必填（register 强校验）
   *   • output 必须同时声明：
   *       - output.schema (合法 Draft-07 JSON Schema，会被 assertSupportedJsonSchema 校验)
   *       - output.render(args,value) : function 返回内容块数组 [{type:'text', text:string}]
   *       - output.presentationMeta(args,value)? : function (可选，给 GUI 面板元信息)
   *   • timeoutMs 可选，正数
   *   • 其余字段（id, displayName, icon, categories, security 等）可透传，不强校验
   */
  export interface ToolDefinition {
    /** 模型调用时的函数名 snake_case */
    name: string;
    /** 给 Agent/模型读的自然语言描述（越详细越准确，含触发词/反模式） */
    description: string;
    /** 参数 JSON Schema Draft-07 object（必填） */
    parameters: Record<string, any>;
    /** 返回值 contract：schema + 渲染函数 + 可选展示元数据（register 强校验） */
    output: {
      /** 返回值的 JSON Schema Draft-07（会被 assertSupportedJsonSchema 校验） */
      schema: Record<string, any>;
      /**
       * 渲染工具执行结果，返回内容块数组给 GUI 面板展示。
       * DSH 官方工具统一写法：return [{ type: 'text', text: 'Markdown 字符串' }]
       */
      render: (args: Record<string, unknown>, value: unknown) =>
        | Array<{ type: 'text'; text: string }>
        | readonly [{ type: 'text'; text: string }];
      /**
       * 可选：返回面板展示元信息（标题、图标、摘要等）。
       * 如果提供，必须是函数。
       */
      presentationMeta?: (args: Record<string, unknown>, value: unknown) => Record<string, any>;
    };
    /** 执行函数，参数由模型按 schema 填好后传入 */
    execute: (params: Record<string, unknown>) => Promise<any>;
    /**
     * 可选：单次工具调用超时（毫秒）。
     * 正数；如果 execute 内部自己处理了超时，这里做顶层兜底。
     */
    timeoutMs?: number;

    // ---- 以下字段 register 不强校验，可留作元数据或未来面板用 ----
    /** 机器 ID（英文 kebab-case，插件内唯一，用于注销定位） */
    id?: string;
    /** 工具面板展示名 */
    displayName?: string;
    /** 分类标签（用于 GUI 面板分组） */
    categories?: string[];
    /** 安全标签 */
    security?: {
      network?: boolean;
      filesystem?: 'none' | 'read' | 'read-write';
      shell?: boolean;
    };
    /** 可选图标（emoji 或 URL） */
    icon?: string;
  }
}
