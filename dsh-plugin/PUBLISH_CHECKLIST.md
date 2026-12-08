# 发布检查清单

执行 `npm publish` 前逐条确认：

## 一、代码层
- [ ] `npm run build` 成功，没有 TS 错误
- [ ] `dist/` 目录生成完整：index.js / index.d.ts / runner.js / runner.d.ts / types.js / types.d.ts
- [ ] 没有遗留 debug 代码（如 console.log 硬编码路径）

## 二、版本号
- [ ] `package.json` 的 `version` 已提升（遵循 semver：修复 bug 升 patch，新功能升 minor，不兼容升 major）
- [ ] CHANGELOG 已更新（如果有）

## 三、npm 包元数据
- [ ] `package.json` 的 `name` 是正确的 scope 格式（`@yourname/xxx`）
- [ ] `publishConfig.access` 为 `"public"`（scope 包默认 private，需手动声明 public）
- [ ] `keywords` 包含 `"dsh-plugin"`（这是社区市场扫描的核心 tag）
- [ ] `homepage`、`repository`、`bugs` 字段填写正确
- [ ] `README.md` 标题和说明准确，含安装、使用、挂载方法

## 四、本地验证（非常重要）
- [ ] 创建一个干净目录，执行：
  ```bash
  npm pack          # 生成 .tgz 包
  tar -tzf *.tgz    # 查看包内文件，确认包含 dist/ README.md cordis.patch.yml cordis.patch.yml.example package.json
  ```
- [ ] 本地链接 + DSH 冒烟测试通过：
  ```bash
  cd dsh-plugin && npm link
  # link 场景的兜底：手动在 profile 的 cordis.patch.yml 插入 tool-scan-corrector 行后重启 DSH
  # 若 dsh 不是全局安装，手动行可能解析不到，改用：dsh plugin --profile web add link:<dsh-plugin 绝对路径>
  # 打开 DSH → 工具面板能看到「扫描件智能纠偏 📄🔧」
  # 对 Agent 说 "scan-corrector --help dry-run 测试.pdf"，确认能调用成功
  ```

## 五、发布
- [ ] `npm login` 登录正常
- [ ] 执行 `npm publish --access public`（--access public 对 scope 包是必须的）
- [ ] 去 npmjs.com 检查包已上线：`https://www.npmjs.com/package/@lynli/dsh-tool-scan-corrector`

## 六、社区市场收录
- [ ] GitHub 仓库 Settings → Topics 打上 **`dsh-plugin`**（非常重要！社区市场靠这个扫描）
- [ ] 可选：给 dsh-plugin-marketplace 等社区市场仓库提 PR 自荐收录
- [ ] README 顶部加徽章（可选）
  ```
  [![DSH Plugin](https://img.shields.io/badge/DSH-Plugin-4f46e5?logo=deepseek)](https://github.com/topics/dsh-plugin)
  ```
