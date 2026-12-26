# Pixtorm App

[English](./README.md) | 简体中文

**Local-first pixel art studio. Fully offline.**

Tauri 2 + Rust + Svelte 5 + TypeScript + Vite 的本地桌面应用：描述对象 → 生成候选 → 选择精灵 → 生成动作 → 预览接受/拒绝 → 写入 Library。全部推理在本机完成，模型按需下载。

## 快速开始

```bash
# 在仓库根目录创建 Python sidecar 环境
python3 -m venv .venv-sprite
.venv-sprite/bin/pip install -r engine/requirements.txt

cd app
source "$HOME/.cargo/env"
(cd ../engine && cargo build --release)
pnpm install
pnpm tauri dev
```

- 浏览器 `pnpm dev` 没有 Rust/Python 后端，只显示桌面端提示。
- `pnpm check` / `pnpm build` / `cd src-tauri && cargo test` 可验证前后端；真实模型端到端测试见 `engine/README.md`。

## UI 概览

侧栏：品牌 Pixtorm、创建 / 作品 / 模型（`⌘1/2/3` 或 `Ctrl+1/2/3`）、语言切换、`Pixtorm Engine` 连接状态。

### Create

1. **01 Describe**：对象类型（Character / Item / Scene）、视角（Front / Side / Back）、提示词输入框（默认空，placeholder 示例）；右侧骰子按钮从 50 条内置预设中按当前类型随机填入一条（不调用模型）。`生成` 支持 `⌘/Ctrl + Enter`。
2. **02 Choose sprite**：生成中显示进度与骨架，完成后显示 8 个候选；列表生成后 Step 1 仍可编辑并重新生成（未选中满意候选时）。
3. **03 Motion**：根据对象类型显示可选动作（character: walk/hop/idle；item: idle/static；scene: static，含关键词时 idle）。高级选项：帧数、朝向、形态、方式、待机子模式。结果直接内联在第三步展示，不再有独立的第四步：
   - 预览支持播放/暂停、逐帧、洋葱皮。
   - **接受**：把 `strip.png` / `sheet.json` / `preview.gif` 与源图保存到 Library，并可按“打开 Library”查看。
   - **拒绝**：丢弃当前结果，回到动作选项重试。
   - 再次点击已选候选可取消选择，回到未选状态并解锁第一步。
4. **快捷键**：`⌘/Ctrl + Enter` 在 Describe 触发 Generate，在 Motion（无结果时）触发 Generate motion；切到 Create 页签时自动聚焦当前可操作控件；切换页签不会丢失 Create 状态。

### Library

- 按对象聚合资产，显示缩略图、显示名（可内联重命名）、提示词、动作标签、更新时间。
- 对象操作：预览、打开目录、清除（二次确认）；动作行提供 `＋ 生成动作`，跳回 Create 并以该对象源图直接进入 Motion，接受后追加到同一对象。
- 预览弹窗：切换动作播放 GIF 或逐帧条；打开动作/对象目录；清除单个动作。

### Models

- 仅保留静态精灵分类：
  - **Solstice 62M**：Apache-2.0；约 520 MB（teacher + student-20-step），附带 Solstice Prism 60M 文本编码器（Gemma Terms）。
  - **Sprite Canvas v3**（`pixelsprite-canvas-v3`）：CC BY-NC 4.0；约 875 MB，附带 MiniLM 文本编码器。
- 支持并发下载逐行进度、启用切换、删除确认与依赖清理。

## 存储结构 `~/.pixtorm/`

```text
~/.pixtorm/
├── models/
│   ├── active.json
│   ├── sprite/{solstice-62m-pixel-art,pixelsprite-canvas-v3}/
│   └── text/{solstice-prism-60m,minilm-l12-v2}/
├── assets/objects/<object>/
│   ├── source.png
│   ├── object.json                  # id/name/prompt/spriteId/category/view/actions[]
│   └── actions/<action>/
│       ├── strip.png                # 192px/帧，4px gap
│       ├── sheet.json
│       └── preview.gif
└── cache/
    ├── sprites/                     # 候选 PNG + .json 元数据
    └── render/<job_id>/             # Solstice 动作帧、strip、gif
```

旧 `~/.pixelcraft/` 会在首次启动时自动迁移为 `~/.pixtorm/`。

## 引擎边界

```text
UI (Svelte)
  │ status / generateSprites / animate / cancel
  ▼
TauriEngineClient → invoke('engine_call') / engine_status / engine_cancel
  ▼
StdioWorkerClient (src-tauri/src/engine/worker.rs)
  │ line-delimited JSON-RPC 2.0 over stdin/stdout
  ▼
engine/target/release/pixtorm-engine
  ├── sprite.generate → solstice_sidecar.py 或 sprite_sidecar.py
  └── solstice.animate → solstice_sidecar.py (walk/hop/idle/static)
```

- 前端接口：`src/lib/engine/types.ts`（`EngineClient`）。
- 浏览器回退：`UnavailableEngine`。
- `sprite.generate`：`models/active.json` 的 sprite 为 `solstice-62m-pixel-art` 时走 Solstice sidecar；否则走 Sprite Canvas sidecar。
- `solstice.animate`：始终使用 Solstice 62M + Prism + vendored Pixel Art Nodes，输出 32×32 帧与 192px 条带/GIF；进度经 sidecar `notify` 转为 `job.progress` 事件。
- 结果映射在 `engine/worker.rs::map_animate()`；`solstice.animate` 支持 `sprite_path`（Library 已有对象重生成动作时直接读取对象目录的 `source.png`）。

## 关键文件

```text
app/src/
├── App.svelte                         # 侧栏、常驻 tab、⌘1/2/3、语言、引擎状态
├── app.css
└── lib/
    ├── i18n.svelte.ts
    ├── models.ts
    ├── promptPresets.ts               # 50 条预设提示词
    ├── types.ts
    ├── engine/{types,tauriEngine,unavailable,media,index}.ts
    ├── storage/{types,tauriStorage,browserStorage,index}.ts
    └── components/
        ├── CreateView.svelte
        ├── LibraryView.svelte
        ├── ObjectPreview.svelte
        └── ModelsView.svelte
app/src-tauri/src/
├── lib.rs
├── commands.rs
├── storage.rs                       # ~/.pixtorm 读写、迁移、重命名、删除
├── models.rs                        # 模型目录/下载/启用/依赖
└── engine/{protocol.rs,worker.rs}
app/src-tauri/icons/                 # 应用图标（icns/ico/png/svg）
```

## 已知限制

- 动作只支持 Solstice 的 walk / hop / idle / static，没有 slash/cast/dodge/jump 与 VFX。
- 桌面端依赖本机 Python 推理环境（默认 `$HOME/ComfyUI/.venv/bin/python`，或 `PIXTORM_SOLSTICE_PYTHON` / `PIXTORM_SPRITE_PYTHON`），尚未打包独立运行时。
- 模型下载端点自动探测 `huggingface.co` / `hf-mirror.com`，未接 ModelScope；未做 sha256 校验。
- 旧版本遗留的 rig 动作在 Library 中可能仍可只读预览，不会转成 Solstice 动作。
