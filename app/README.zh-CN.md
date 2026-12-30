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

顶部提供 **精灵 | 素材包** 分段切换：精灵为原有静态精灵 + 动作流程，素材包用于生成静态素材包。两个面板都保持挂载，切换不会丢失状态；键盘快捷键仅在当前页签与当前模式下生效。

**精灵**：

1. **01 Describe**：对象类型（Character / Item / Scene）、视角（Front / Side / Back）、提示词输入框（默认空，placeholder 示例）；右侧骰子按钮从 50 条内置预设中按当前类型随机填入一条（不调用模型）。`生成` 支持 `⌘/Ctrl + Enter`。
2. **02 Choose sprite**：生成中显示进度与骨架，完成后显示 8 个候选；列表生成后 Step 1 仍可编辑并重新生成（未选中满意候选时）。
3. **03 Motion**：角色提供“或者直接描述一个动作”自由输入，提交时按需通过 `engine.planMotion` 规划生成姿势（如“向前扑咬”；有本地 Qwen3 4B MLX 规划模型时用模型，否则规则回退）。独立的“基础动作”行保留 walk/hop/idle/hurt（全视角）、turnaround（全视角）与 expression（正面/侧面）。物品/场景保持 idle/static（场景关键词匹配时显示 idle）。生成自定义动作时发送 `motion: 'custom'` + 计划（`pose_plan`）与所选候选 seed。自动推荐动作 chips 与 CopyAnim 试点已移除。高级选项：帧数、朝向、形态、方式、待机子模式、锁定调色板（默认开启）、表情（hurt）。规划动作保存为 Library 自定义动作并使用规划器名称；`turnaround` 与 `expression` 复用同一预览/接受流程。结果直接内联在第三步展示，不再有独立的第四步：
   - 预览支持播放/暂停、逐帧、洋葱皮。
   - **接受**：把 `strip.png` / `sheet.json` / `preview.gif` 与源图保存到 Library，并可按“打开 Library”查看。
   - **拒绝**：丢弃当前结果，回到动作选项重试。
   - 再次点击已选候选可取消选择，回到未选状态并解锁第一步。
4. **快捷键**：`⌘/Ctrl + Enter` 在 Describe 触发 Generate，在 Motion（无结果时）触发 Generate motion；切到 Create 页签时自动聚焦当前可操作控件；切换页签不会丢失 Create 状态。

**素材包 Packs**（仅静态 32×32 精灵）：

1. **01 描述世界观**：输入一段世界观/场景描述。点击「规划素材包」（`⌘/Ctrl+Enter`）调用 `engine.planPack` → `pack.plan` → 本地规划器 sidecar。已安装 Qwen3 4B 时规划 12–16 个素材（id、名称、固定分类 `type`、英文提示词、视角）与素材包名称/描述；缺少模型/运行时回退为确定性主题规则（15 个素材，`source: "rules"`）。前端 i18n 为 15 个固定类型提供中英文标签（角色/动物/怪物/物品/武器/防具服饰/消耗品食物/场景道具/植物/建筑/背景场景/地形地块/特效/载具/图标UI）。
2. **02 规划预览**：显示素材包名称/描述、来源标签、耗时与每个素材的类型/视角/提示词；可修改世界观、重新规划或「生成全部素材」。分类映射到已有引擎 category：角色/动物/怪物 → `character`；建筑/背景/地形 → `scene`；其余 → `item`。
3. **03 生成与选择**：一次 `engine.generatePack`（`pack.generate`）请求生成整套素材，每个素材 4 个候选；Solstice 以受控 GPU 批处理（默认 batch_size=8，即 2 素材 × 4 候选行）进行真正的批量前向，而不是串行循环。进度通知携带逐素材 `asset_id`/`status`（排队 → 生成中 → 完成/失败）以及整体阶段/百分比；单个素材失败不会中止其它素材（sidecar 会拆分失败批次重试，前端也可单独重试）。结果按素材类型分组并显示数量。每个素材卡片包含可编辑提示词、4 个候选缩略图（默认选中 0）、包含/排除切换、状态标签、单独重新生成（用编辑后的提示词生成新 4 候选）以及失败重试。工具栏：全选 / 取消全选 / 全部丢弃（不保存，回到第一步）/ 接受所选。接受时调用 `storage.savePack`（Tauri `save_pack`），显示保存成功状态并刷新 `libraryTick`；可点击「打开 Library」。
4. **快捷键**：`⌘/Ctrl + Enter` 在第一步规划、第二步生成全部素材；仅在素材包模式可见时生效。

### Library

- 提供 全部 / 素材包 / 单个素材 筛选标签。素材包卡片显示最多 5 个封面缩略图、名称、描述、世界观片段、素材数量、更新时间，以及打开文件夹和展开/收起按钮；展开后按 `packType` 分组显示类型标题与数量。
- 素材包内素材与单个素材共用同一行：缩略图、可内联重命名的显示名、提示词、动作标签、`＋ 生成动作` 虚线按钮（仅 Tauri）、元数据以及预览/打开目录/清除按钮。素材包素材额外提供「重新生成」动作，打开离线的 `AssetRefineModal`：编辑提示词/视角，通过 `engine.generateSprites`（当前静态模型）生成 4 个候选，选择后应用（通过 `update_object_source` 只替换 `source.png` + 提示词/视角，保留素材包 ID/名称与对象 ID）或取消。
- 预览弹窗：切换动作播放 GIF 或逐帧条；没有动作的纯静态素材直接显示 `source.png`；打开动作/对象目录；清除单个动作。
- 重命名调用 `storage.renameObject`；清除/删除需二次确认并刷新素材包统计。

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
│   ├── object.json                  # id/name/prompt/spriteId/category/view/packId/packName/packType/actions[]
│   └── actions/<action>/
│       ├── strip.png                # 192px/帧，4px gap
│       ├── sheet.json
│       └── preview.gif
├── assets/packs/<pack>/
│   └── pack.json                    # id/name/description/world/createdAt/updatedAt
└── cache/
    ├── sprites/                     # 候选 PNG + .json 元数据
    └── render/<job_id>/             # Solstice 动作帧、strip、gif
```

素材包元数据位于 `assets/packs/<pack_id>/pack.json`；接受后的素材仍是普通对象目录，带 `packId`/`packName`/`packType` 字段（`#[serde(default)]` 保证旧 `object.json` 兼容）。Tauri 命令 `save_pack`、`list_packs`、`update_object_source` 在 `~/.pixtorm/` 内做路径校验；`update_object_source` 仅替换 `source.png` 与提示词/视角/spriteId，保留对象 ID/名称/素材包归属。

旧 `~/.pixelcraft/` 会在首次启动时自动迁移为 `~/.pixtorm/`。

## 引擎边界

```text
UI (Svelte)
  │ status / generateSprites / planMotion / planPack / generatePack / animate / cancel
  ▼
TauriEngineClient → invoke('engine_call') / engine_status / engine_cancel
  ▼
StdioWorkerClient (src-tauri/src/engine/worker.rs)
  │ line-delimited JSON-RPC 2.0 over stdin/stdout
  ▼
engine/target/release/pixtorm-engine
  ├── sprite.generate → solstice_sidecar.py 或 sprite_sidecar.py
  ├── pack.plan → planner_sidecar.py（Qwen3 素材包规划 + 规则回退）
  ├── pack.generate → solstice_sidecar.py 或 sprite_sidecar.py（静态素材包批次）
  ├── solstice.animate → solstice_sidecar.py（配方注册表：原有 walk/hop/idle/static + 本地动作）
  ├── solstice.turnaround → solstice_sidecar.py（front/left/right/back/three-quarter）
  └── solstice.expression → solstice_sidecar.py（表情表）
```

- 前端接口：`src/lib/engine/types.ts`（`EngineClient`）。
- 浏览器回退：`UnavailableEngine`。
- `sprite.generate`：`models/active.json` 的 sprite 为 `solstice-62m-pixel-art` 时走 Solstice sidecar；否则走 Sprite Canvas sidecar。
- `pack.plan`：路由到规划器 sidecar（`world` → 12–16 个素材、素材包名称/描述，`source: llm|rules`）；sidecar 内校验（ASCII 清理、ID 去重、固定分类、视角后缀、12–16 截断/补齐、规则回退）。
- `pack.generate`：默认路由到 Solstice（受控 GPU 批处理、每素材 4 候选、`job.progress` 携带 `asset_id`/`status`）；Sprite Canvas v3 回退在单次调用内串行生成但返回相同结构。Worker 的 `map_pack_generate` 将候选路径转换为 data URL 并保留逐素材错误状态。
- `solstice.animate`：始终使用 Solstice 62M + Prism + vendored Pixel Art Nodes（经 `engine/py/motion_recipes.py` 分发），输出 32×32 帧与 192px 条带/GIF；进度经 sidecar `notify` 转为 `job.progress` 事件。
- `solstice.turnaround` / `solstice.expression`：本地多视角/表情表，产物布局相同；动作配方默认锁定调色板。
- 结果映射在 `engine/worker.rs::map_animate()`；`solstice.animate`、`solstice.turnaround`、`solstice.expression` 支持 `sprite_path`（Library 已有对象重生成动作时直接读取对象目录的 `source.png`）。渲染结果会把 `loop`、`experimental`、`palette_lock`、`recipe` 元数据写入 `plan`/`planBundle`/`sheet.json`。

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
        ├── CreateView.svelte          # 精灵 | 素材包 模式切换，原精灵流程不变
        ├── PacksView.svelte           # 素材包规划/生成/选择/保存界面
        ├── LibraryView.svelte         # 全部/素材包/单个素材筛选与分组
        ├── AssetRefineModal.svelte    # 离线精修素材包素材弹窗
        ├── ObjectPreview.svelte
        └── ModelsView.svelte
app/src-tauri/src/
├── lib.rs
├── commands.rs
├── storage.rs                       # ~/.pixtorm 读写、素材包、迁移、重命名、删除
├── models.rs                        # 模型目录/下载/启用/依赖
└── engine/{protocol.rs,worker.rs}
app/src-tauri/icons/                 # 应用图标（icns/ico/png/svg）
```

## 已知限制

- 素材包目前只生成静态精灵（Packs 流程内不生成动作）。素材包规划复用可选的本地 Qwen3 规划模型（M1 Pro 上 14 个素材冷启动约 21 秒），缺失时使用确定性规则；Solstice 默认每次前向批处理 2 个素材（8 行），14×4 在 M1 Pro 上约 27–35 秒，对比串行约 57 秒；Sprite Canvas v3 回退在单次调用内串行；生成/精修运行中无法取消。32×32 下部分素材（特效/地形）可能较抽象。精修保留原有分类/名称/素材包归属；空提示词/视角不会覆盖原值。
- 角色自定义动作文本在提交时由本地动作规划器（`motion.plan`）按需展开为姿势：可选下载的 Qwen3 4B Instruct MLX 4-bit（约 2.3 GB）或确定性的规则回退；M1 Pro 上规划约 5–15 秒。自定义描述不会凭空添加提示词/描述里没有的装备。规划动作通过参考引导的关键姿势渲染（M1 Pro 上约 6–16 秒；效果随精灵 seed 变化）。仅 `expression` 仍为实验性（32×32 全身面部只有 4–6 像素）。自动推荐 chips 与 CopyAnim 试点已移除。旧的固定配方 `run`/`jump`/`emote`/`slash`/`cast`/`shoot`/`block` 仍保留在引擎中以兼容已保存动作，但不再显示在菜单中。
- 桌面端依赖本机 Python 推理环境（默认 `$HOME/ComfyUI/.venv/bin/python`，或 `PIXTORM_SOLSTICE_PYTHON` / `PIXTORM_SPRITE_PYTHON`），尚未打包独立运行时。
- 模型下载端点自动探测 `huggingface.co` / `hf-mirror.com`，未接 ModelScope；未做 sha256 校验。
- 旧版本遗留的 rig 动作在 Library 中可能仍可只读预览，不会转成 Solstice 动作。
