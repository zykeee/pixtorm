# Pixtorm

[English](./README.md) | 简体中文

<p align="center">
  <img src="./docs/screenshots/create.png" alt="Pixtorm Create 界面" width="49%" />
  <img src="./docs/screenshots/library.png" alt="Pixtorm Library 界面" width="49%" />
</p>

**Local-first pixel art studio. Fully offline.**

**Pixtorm** 是一个本地优先的像素精灵与动作工作台：描述一个对象或整个游戏世界，生成 32×32 像素精灵（包括由本地 LLM 规划并并行生成的整套静态 **素材包 / Packs**），再为其生成本地动作（walk / run / jump / hop / idle / hurt / emote / slash / cast / shoot / block）与多视角/表情表，并在本地 Library 中管理资产。所有生成都在本机运行，模型按需下载，不上传数据。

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
- **素材包 Packs**（Create 顶部 `精灵 | 素材包` 切换）：描述游戏世界 → 本地 Qwen3 规划器规划 12–16 个静态素材（固定分类：角色/动物/怪物/物品/武器/防具服饰/消耗品食物/场景道具/植物/建筑/背景场景/地形地块/特效/载具/图标UI；缺少规划模型时使用确定性规则回退）→ Solstice 以受控 GPU 批处理并行生成每个素材的 4 个候选（Sprite Canvas v3 回退为单进程逐个生成）→ 逐素材选择候选、包含/排除、编辑提示词后可单独重新生成，最后**接受所选**保存为一个素材包。素材包目前只生成静态精灵。
- **Library 素材包**：支持 全部 / 素材包 / 单个素材 筛选；素材包卡片显示名称、描述、素材数量与封面缩略图，展开后按素材类型分组显示；保留原有的重命名/预览/删除/生成动作。每个素材包内素材都可离线精修：编辑提示词/视角，重新生成 4 个候选，选择并替换该素材的 `source.png`，同时保留素材包归属、ID 与名称。
- **随机提示词**：内置 50 条按对象类型分组的预设提示词。
- **Motion**：帧由 Solstice 62M + Prism 60M + Pixel Art Nodes 渲染。角色保留基础动作（`walk` / `hop` / `idle` / `hurt` / `turnaround` / `expression`），并提供自定义动作描述（如“向前扑咬”），提交时按需由本地规划器（`engine/py/planner_sidecar.py`）规划成姿势序列：已安装时使用 Qwen3 4B Instruct MLX 4-bit（Models → 规划（动作 / 素材包），约 2.3 GB，Apache-2.0），否则使用确定性角色感知规则回退；除非描述里明确提到，否则不会凭空添加装备。规划出的自定义动作通过参考注意力从所选精灵生成关键姿势（调色板锁定）并在本地拼装；`hurt` 是确定性像素变换。全部在本地离线运行；仅 `expression` 仍为实验性（32×32 全身面部只有几个像素）。自动推荐 chips 与 CopyAnim 试点已从界面移除。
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
├── assets/objects/<object>/      # source.png、object.json（含 packId/packName/packType）、actions/<action>/{strip.png,sheet.json,preview.gif}
├── assets/packs/<pack>/          # pack.json（id/name/description/world/时间戳）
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

- 素材包目前只生成静态精灵（Packs 流程内不生成动作；保存后仍可在 Library 里为单个素材生成动作）。素材包规划复用可选的本地 Qwen3 4B 规划模型（缺失时为确定性的主题规则，共 15 个素材）；M1 Pro 冷启动规划约 21 秒。Solstice 素材包生成默认每批 2 个素材（8 个候选行）；在 M1 Pro 32GB 实测 14 素材 × 4 候选：冷启动约 34.9 秒 / 预热约 27.4 秒，对比逐个 `sprite.generate` 串行约 57.3 秒（约 1.6–2.1 倍加速）；批次 4/8/16 预热实测 32.3/28.5/27.0 秒。提示词质量有波动，32×32 下特效/地形等素材可能偏抽象；Sprite Canvas v3 回退路径在单次引擎调用中串行生成；生成/精修暂不支持取消（sidecar 调用为同步）。
- 动作渲染仅使用本地 Solstice；角色建议来自本地规划器（已安装 Qwen3 4B MLX 时使用模型，否则规则回退）以及自定义描述。无 VFX 发射器。规划在 M1 Pro 上约 5–15 秒；未安装规划模型时建议为确定性规则，变化较少。补间在 `auto` 模式下有质量门槛：相邻关键帧像素差异过大时保持干净的关键帧切换（不产生残影），因此大幅姿势变化可能不会插入中间帧；可选的本地补间小模型只对平滑/小幅过渡有效。姿势质量随精灵 seed 变化；`expression` 仍为实验性，因为 32×32 全身面部只有 4–6 像素。
- 规划模型在 macOS arm64 上需要 `mlx-lm`（见 `engine/requirements.txt`）；缺少 `mlx-lm` 或权重时，动作步骤仍可通过规则建议工作。
- 自定义动作仅支持角色；保存时以规划器给出的名称存为自定义动作。旧的固定配方（`run`/`jump`/`emote`/`slash`/`cast`/`shoot`/`block`）仍保留在引擎中以兼容已保存动作，但不再作为全局角色菜单展示。自动推荐动作（Suggested motions）与 CopyAnim 试点因当前不可用已从界面移除。
- 满高 32×32 精灵的 `jump` 画布余量有限，空中姿势会收腿并最多上移 3 像素以避免裁切。
- 多视角/表情表与参考姿势类动作暂未在 UI 中提供遮罩/枢轴控制；姿势词由动作决定（`slash` 会读取提示词里的武器词）。
- 桌面应用目前以 macOS / MPS 为主要目标；其他平台需自备可用的 Python 推理环境。
- 模型与代码许可证不同：Solstice 62M 为 Apache-2.0，Prism 为 Gemma Terms，Pixel Art Nodes 与 `pixelsprite` 代码为 Apache-2.0，Sprite Canvas v3 权重为 CC BY-NC 4.0（非商用）。详见 `RESEARCH.md` 与各 vendor 目录下的 LICENSE/NOTICE。
