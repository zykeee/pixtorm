# Pixtorm

[English](./README.md) | 简体中文

<p align="center">
  <img src="./docs/screenshots/create.png" alt="Pixtorm Create 界面" width="49%" />
  <img src="./docs/screenshots/library.png" alt="Pixtorm Library 界面" width="49%" />
</p>

**Local-first pixel art studio. Fully offline.**

**Pixtorm** 是一个本地优先的像素精灵与动作工作台：输入一句描述，生成 32×32 像素精灵，再为其生成 walk / hop / idle / static 动作，并在本地 Library 中管理资产。所有生成都在本机运行，模型按需下载，不上传数据。

> 研究结论与模型选型记录见 [`RESEARCH.md`](./RESEARCH.md)。早期实验代码、脚本、权重和输出已从仓库移除。

## 仓库结构

```text
app/                 Tauri 2 + Svelte 5 + TypeScript 桌面应用
engine/              Rust stdio worker（pixtorm-engine）+ Python 模型 sidecars
README.md            本文件（英文默认版见 README.md）
ARCHITECTURE.md      架构与数据流
AGENTS.md            贡献者 / 编码 Agent 指南
RESEARCH.md          模型调研与实验结论
THIRD_PARTY_NOTICES.md 第三方代码与模型许可证
CONTRIBUTING.md      贡献指南
SECURITY.md          安全问题上报
docs/screenshots/    README 使用的界面截图
```

## 当前功能

- **Create**：描述对象（Character / Item / Scene + Front / Side / Back）→ 生成 8 个候选 → 选择精灵 → 生成动作 → 预览，**接受**后写入 Library，或**拒绝**后调整重试。
- **随机提示词**：内置 50 条按对象类型分组的预设提示词。
- **Motion**：基于 Solstice 62M + Prism 60M + Pixel Art Nodes，支持 `walk` / `hop` / `idle` / `static`；高级选项可调帧数、朝向、形态（biped/quadruped）、方式（shear/redraw）和 idle 子模式。
- **结果预览**：逐帧 / 播放暂停 / 洋葱皮；接受 / 拒绝；不再单独显示导出步骤。
- **Library**：按对象聚合动作；预览、重命名显示名、打开目录、清除对象/动作；已有对象可继续“生成动作”。
- **Models**：Solstice 62M（默认，Apache-2.0）与可选 Sprite Canvas v3（`pixelsprite-canvas-v3`，CC BY-NC 4.0）；按需选择性下载、启用、删除和依赖清理。
- **桌面体验**：常驻 tab 保留 Create 状态；`⌘1/2/3` 切换页签；`⌘/Ctrl + Enter` 在 Create 生成候选/动作。

## 快速开始

前置：macOS、Node.js + pnpm、Rust、Python 3（依赖见 [`engine/requirements.txt`](./engine/requirements.txt)）。worker 会自动查找仓库根目录的 `.venv-sprite`，其次 `~/.pixtorm/.venv-sprite/bin/python`、`$HOME/ComfyUI/.venv/bin/python`，最后 `python3`（也可通过 `PIXTORM_*_PYTHON` 指定）。

```bash
# 0) Python sidecar 环境（仓库根目录）
python3 -m venv .venv-sprite
.venv-sprite/bin/pip install -r engine/requirements.txt

# 1) 构建 Rust worker
cd engine && cargo build --release

# 2) 启动桌面应用
cd ../app && pnpm install && pnpm tauri dev
```

首次运行到 **Models** 页下载 **Solstice 62M**（约 520 MB，含 teacher / student-20-step 与 Prism 60M 文本编码器）。可选模型 `Sprite Canvas v3` 约 875 MB，需额外下载 MiniLM 文本编码器。

### 环境变量

所有路径/解释器变量均以 `PIXTORM_` 开头：

- `PIXTORM_HOME`：数据根目录，默认 `~/.pixtorm`（首次启动会自动迁移旧的 `~/.pixelcraft`）
- `PIXTORM_ENGINE_BIN`：指定 `pixtorm-engine` 可执行文件
- `PIXTORM_SPRITE_PYTHON` / `PIXTORM_SOLSTICE_PYTHON`：sidecar Python 解释器
- `PIXTORM_SPRITE_DEVICE` / `PIXTORM_SOLSTICE_DEVICE`：`mps` / `cpu` 等设备覆盖
- `PIXTORM_HF_ENDPOINT` / `PIXTORM_HF_ENDPOINTS`：模型下载端点覆盖

## 存储结构

```text
~/.pixtorm/
├── models/                      # 按需下载的模型与 active.json
├── assets/objects/<object>/      # source.png、object.json、actions/<action>/{strip.png,sheet.json,preview.gif}
└── cache/                       # 候选精灵与渲染中间产物
```

## 验证

```bash
cd app && pnpm check && pnpm build
cd app/src-tauri && cargo test
cd engine && cargo build --release
```

真实模型端到端测试（需本机已安装 Solstice 模型）：

```bash
cd app/src-tauri && cargo test --lib engine::worker::tests::real_solstice_end_to_end -- --ignored
```

## 贡献与安全

欢迎提交 Issue 和 PR。开发约定见 [`CONTRIBUTING.md`](./CONTRIBUTING.md)、[`CODE_OF_CONDUCT.md`](./CODE_OF_CONDUCT.md) 和 [`AGENTS.md`](./AGENTS.md)；安全漏洞请按 [`SECURITY.md`](./SECURITY.md) 私下上报。

## 发布（GitHub Release）

推送 `v*` tag 会触发 [`.github/workflows/release.yml`](./.github/workflows/release.yml)：构建 `pixtorm-engine`，与 Python sidecars 一起打包进 macOS Tauri 应用，校验应用 bundle 签名与资源完整性，并创建一个 **draft GitHub Release**，附带 `.dmg`、`.app.zip` 和 `SHA256SUMS.txt`。当前构建使用 **ad-hoc 签名且未公证**。在 macOS 15/26 上，拦截弹窗本身没有“Open Anyway”按钮：先把应用拖到 Applications，尝试打开一次，然后到 **系统设置 → 隐私与安全性 → 仍要打开（Open Anyway）**（该按钮仅在拦截尝试后约一小时内出现），或执行 `xattr -dr com.apple.quarantine /Applications/Pixtorm.app`。要做到完全无提示，需要 Apple Developer ID 证书并完成公证。打包后的应用仍需要本地 Python 环境（`~/.pixtorm/.venv-sprite`、`$HOME/ComfyUI/.venv` 或 `PIXTORM_*_PYTHON`）；模型权重不会进入 Release。

## 许可证

Pixtorm 源码采用 **MIT License**，见 [`LICENSE`](./LICENSE)。第三方组件、vendored 代码与运行时下载的模型遵循各自许可证，详见 [`THIRD_PARTY_NOTICES.md`](./THIRD_PARTY_NOTICES.md)。

## 已知限制

- 动作仅支持 `walk` / `hop` / `idle` / `static`；不支持 `slash` / `cast` / `dodge` / `jump` 或 VFX。
- 桌面应用目前以 macOS / MPS 为主要目标；其他平台需自备可用的 Python 推理环境。
- 模型与代码许可证不同：Solstice 62M 为 Apache-2.0，Prism 为 Gemma Terms，Pixel Art Nodes 与 `pixelsprite` 代码为 Apache-2.0，Sprite Canvas v3 权重为 CC BY-NC 4.0（非商用）。详见 `RESEARCH.md` 与各 vendor 目录下的 LICENSE/NOTICE。
