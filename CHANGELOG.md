# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-07-05 — 首个公开版本

首个正式开源发布版本。此前的内部迭代（v0.1–v0.9）已完成算法收敛，测评集准确率达到 100%（50/50 页测试文件）。

### Added
- PDF 扫描件方向自动矫正（支持 0°/90°/180°/270° 四向检测与旋转）
- 六路融合决策树：Tesseract OSD（8 变体投票）+ 霍夫变换 + 四向试探法 + 文字密度 + 区域 OSD + 多区域放大重检
- GUI（Tkinter）与 CLI 双入口
- 批量处理、并行加速（ThreadPoolExecutor）
- 可视化手动修正对话框
- 处理报告生成（JSON / Excel）
- 便携发布包：GUI + CLI 共享 `_internal`，含 Tesseract 便携版
- SHA256 校验文件

### Changed
- 共识提前退出：3+ 变体一致非零且各自 >20% 即退出（节省约 5 次 OSD 调用/页）
- 惰性 Hough：t_conf ≥ 20% 快速路径移到 Hough 计算之前
- CLI 报告文件保存到输出 PDF 同级目录
- 输出文件名冲突时自动追加 `_2`、`_3` 后缀

---

## 内部迭代记录（v0.1–v0.9）

> 以下为正式发布前的内部开发记录，保留供参考。测试数据来自不同页数的 PDF 文件，不可直接横向对比。

| 版本 | 检出页数 | 准确率 | 耗时 | 备注 |
|------|---------|--------|------|------|
| v0.1 | 0/1 | 0% | 未知 | DPI=150，完全漏检 |
| v0.2 | 2/13 | ~15% | 未知 | DPI 提升到 300 |
| v0.3 | 2/13 | ~15% | 未知 | 发现 `-l` 参数负优化 |
| v0.4 | 6/36 | ~17% | 未知 | 快速路径短路，大量漏检（后回滚）|
| v0.5 | ~34/36 | ~94% | 未知 | 回滚到稳健架构 |
| v0.6 | ~34/36 | ~94% | ~30s | ThreadPoolExecutor 并行加速 |
| v0.7 | 50/50 | 100% | 3-4min | 区域 OSD 双重背书 |
| v0.8 | 50/50 | 100% | 3-4min | 放大 2 倍重检兜底 |
| v0.9 | **50/50** | **100%** | **2-3min** | 共识提前退出 + 惰性霍夫 |

详细迭代记录见 `backup/版本迭代.md`。
