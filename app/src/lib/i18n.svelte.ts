import { isTauriRuntime } from './engine/tauriEngine';
import type { EngineStatus } from './types';

export type Locale = 'zh' | 'en';

const zh = {
  'app.title': 'Pixtorm · 本地优先的像素艺术工作台 · 全程离线',
  'lang.label': '语言',

  'nav.create': '创建',
  'nav.library': '作品',
  'nav.models': '模型',

  'engine.fallback': 'Pixtorm Engine',
  'engine.tip': '查看引擎状态',

  'create.title': '创建',
  'create.subtitle': '描述一个对象，生成像素精灵与动作。',
  'create.mode.label': '创建模式',
  'create.mode.sprite': '精灵',
  'create.mode.packs': '素材包',
  'pack.subtitle': '描述一个游戏世界，自动规划并并行生成一整套静态像素素材。',
  'pack.staticNote': '素材包当前只生成静态 32×32 精灵，暂不包含动作；保存后仍可在 Library 中为单个素材生成动作。',
  'pack.step.world': '描述世界观',
  'pack.step.plan': '规划素材包',
  'pack.step.generate': '生成与选择',
  'pack.worldPlaceholder': '例如：A snowbound frontier village of timber lodges, frozen lakes and hardy rangers, with frost magic and old ruins under the northern lights.',
  'pack.worldHint': '建议使用英文描述；本地 Qwen3 会规划 12–16 个素材，缺失本地模型时会自动使用规则规划。',
  'pack.randomWorld': '随机世界观',
  'pack.planButton': '规划素材包',
  'pack.planning': '规划中…',
  'pack.planEmpty': '输入世界观描述后点击「规划素材包」，本地模型会给出素材清单。',
  'pack.source.llm': '本地 Qwen3 规划',
  'pack.source.rules': '规则规划',
  'pack.assetsCount': '{n} 个素材',
  'pack.generateAll': '生成全部素材',
  'pack.replan': '重新规划',
  'pack.backToWorld': '修改世界观',
  'pack.timing': '{ms} ms',
  'pack.assetPromptLabel': '提示词',
  'pack.assetViewLabel': '视角',
  'pack.status.queued': '排队中',
  'pack.status.generating': '生成中',
  'pack.status.done': '完成',
  'pack.status.error': '失败',
  'pack.retryFailed': '重试失败素材',
  'pack.retry': '重试',
  'pack.regenerate': '重新生成',
  'pack.regenerating': '重新生成中…',
  'pack.assetError': '该素材生成失败',
  'pack.promptRequired': '请先填写提示词',
  'pack.include': '包含',
  'pack.exclude': '排除',
  'pack.selectAll': '全选',
  'pack.deselectAll': '取消全选',
  'pack.discardAll': '全部丢弃',
  'pack.acceptSelected': '接受所选',
  'pack.selectedCount': '已选 {selected}/{total} 个素材',
  'pack.acceptEmpty': '至少选择一个已生成的素材',
  'pack.saving': '保存中…',
  'pack.savedTitle': '已保存到 Library',
  'pack.savedBody': '素材包「{name}」已保存 {count} 个素材。',
  'pack.openLibrary': '打开 Library',
  'pack.newPack': '创建新素材包',
  'pack.type.character': '角色',
  'pack.type.animal': '动物',
  'pack.type.monster': '怪物',
  'pack.type.item': '物品',
  'pack.type.weapon': '武器',
  'pack.type.armor': '防具/服饰',
  'pack.type.consumable': '消耗品/食物',
  'pack.type.prop': '场景道具',
  'pack.type.plant': '植物',
  'pack.type.building': '建筑',
  'pack.type.background': '背景/场景',
  'pack.type.terrain': '地形/地块',
  'pack.type.effect': '特效',
  'pack.type.vehicle': '载具',
  'pack.type.icon': '图标/UI',
  'create.type.label': '对象类型',
  'create.type.character': '角色',
  'create.type.item': '物品',
  'create.type.scene': '场景',
  'create.view.label': '视角',
  'create.view.front': '正面',
  'create.view.side': '侧面',
  'create.view.back': '背面',
  'create.generateMotion': '生成动作',
  'create.generateCustom': '生成自定义动作',
  'create.stage.planning': '规划动作中',
  'create.suggest.title': '推荐动作',
  'create.suggest.planning': '正在推导适合这个角色的动作…',
  'create.suggest.llm': '本地 Qwen3 推荐',
  'create.suggest.rules': '规则推荐',
  'create.suggest.empty': '暂无推荐，可输入自定义动作或使用下方基础动作。',
  'create.custom.title': '或者直接描述一个动作',
  'create.custom.placeholder': '例如：向前扑咬、开心地摇尾巴、跳起来转一圈',
  'create.base.title': '基础动作',
  'create.copyanim.title': '本地试点：CopyAnim 模型（4.4M）',
  'create.copyanim.action': '动作',
  'create.copyanim.generate': '用 CopyAnim 生成',
  'create.copyanim.generating': 'CopyAnim 生成中',
  'create.copyanim.hint': '本地训练的 copy_animator 试跑（仅列出数据充分的动作：idle/walk/run/slash/thrust/jump/emote）。对训练分布外的高细节/非人形精灵，动作仍可能变形；spellcast/shoot/hurt 数据不足，暂未开放。',
  'create.accept': '接受',
  'create.reject': '拒绝',
  'create.accepted': '已加入 Library',
  'create.openLibrary': '打开 Library',
  'create.stage.animating': '生成动作中',
  'create.advShow': '高级选项',
  'create.advHide': '收起高级',
  'create.step.describe': '描述对象',
  'create.step.choose': '选择精灵',
  'create.step.motion': '动作',
  'create.promptHint': '建议使用英文描述',
  'create.randomPrompt': '随机提示词',
  'create.candDeselect': '取消选择',
  'create.promptPlaceholder': 'a knight in red armor holding a small sword',
  'create.generate': '生成',
  'create.generating': '生成中…',
  'create.candidatesEmpty': '点击「生成」后，这里会出现 8 个小精灵。',
  'create.buildStatic': '生成静态预览',
  'create.motionEmpty': '先选一个精灵，再为它生成动作。',
  'create.cancel': '取消',
  'create.cancelled': '已取消',
  'create.restart': '重新开始',
  'create.stage.working': '处理中',
  'motion.walk': '行走',
  'motion.hop': '弹跳',
  'motion.idle': '待机',
  'motion.static': '静态',
  'motion.idleAuto': '待机效果：{mode}',
  'motion.walkAuto': '自动识别人形 / 四足（按提示词关键词）',
  'motion.hopAuto': '适合史莱姆、团子等圆团对象',
  'motion.run': '奔跑',
  'motion.jump': '跳跃',
  'motion.hurt': '受击',
  'motion.emote': '表情动作',
  'motion.slash': '挥砍',
  'motion.cast': '施法',
  'motion.shoot': '射击',
  'motion.block': '格挡',
  'motion.turnaround': '多视角',
  'motion.expression': '表情表',
  'motion.runAuto': '参考原图生成左右跨步姿势并快速交替',
  'motion.jumpAuto': '参考原图生成下蹲与腾空收腿姿势，叠加上下位移',
  'motion.hurtAuto': '后仰位移与倾斜，叠加调色板锁定闪白（可选表情）',
  'motion.emoteAuto': '参考原图生成情绪姿势（欢呼、低头、握拳、举手），加轻微起伏',
  'motion.slashAuto': '侧面：参考原图生成蓄力、下劈与收势三个姿势',
  'motion.castAuto': '正面/侧面：参考原图生成抬手与施法发光姿势',
  'motion.shootAuto': '侧面：参考原图生成拉弓瞄准与放箭姿势',
  'motion.blockAuto': '正面/侧面：参考原图生成举盾防御姿势并加入呼吸起伏',
  'motion.turnaroundAuto': '以当前精灵为正面参考生成 front / left / right / back / three-quarter 视图',
  'motion.expressionAuto': '生成 happy / sad / angry / surprised 表情帧，保留身体与配色；实验性',
  'expr.happy': '开心',
  'expr.sad': '悲伤',
  'expr.angry': '生气',
  'expr.surprised': '惊讶',
  'expr.sleepy': '困倦',
  'expr.laughing': '大笑',
  'expr.scared': '害怕',
  'idle.mode.body': '呼吸',
  'idle.mode.float': '漂浮',
  'idle.mode.flame': '火焰跳动',
  'idle.mode.liquid': '液体冒泡',
  'idle.mode.sway': '摇摆',
  'create.opt.frames': '帧数',
  'create.opt.facing': '朝向',
  'create.opt.facing.right': '向右',
  'create.opt.facing.left': '向左',
  'create.opt.method': '方式',
  'create.opt.method.shear': '像素位移（保身份）',
  'create.opt.method.redraw': '腿部重绘（更有活力）',
  'create.opt.kind': '形态',
  'create.opt.kind.auto': '自动',
  'create.opt.kind.biped': '人形',
  'create.opt.kind.quadruped': '四足',
  'create.opt.idleMode': '待机效果',
  'create.opt.idleMode.auto': '自动',
  'create.opt.paletteLock': '锁定调色板',
  'create.opt.expression': '表情',
  'create.opt.expression.none': '无',
  'create.stage.loading': '加载模型',
  'create.stage.sampling': '生成中',
  'create.stage.saving': '保存中',

  'preview.prev': '上一帧',
  'preview.next': '下一帧',
  'preview.play': '播放',
  'preview.pause': '暂停',
  'preview.onion': '洋葱皮',
  'result.meta': '{frames} 帧 · {duration} ms · {frameMs} ms/帧 · {unique} 个唯一帧',
  'result.customNote': '自定义动作',

  'action.static': '静态',
  'action.walk': '行走',
  'action.hop': '弹跳',
  'action.idle': '待机',
  'action.run': '奔跑',
  'action.jump': '跳跃',
  'action.hurt': '受击',
  'action.emote': '表情动作',
  'action.slash': '挥砍',
  'action.thrust': '突刺',
  'action.spellcast': '法术',
  'action.cast': '施法',
  'action.shoot': '射击',
  'action.block': '格挡',
  'action.turnaround': '多视角',
  'action.expression': '表情表',

  'object.sprite': '精灵',
  'object.character': '角色',
  'object.item': '物品',
  'object.scene': '场景',

  'library.title': '作品',
  'library.subtitle': '按对象归档的本地资产，一个对象包含所有已导出的动作。',
  'library.loading': '读取中…',
  'library.empty': '还没有资产。',
  'library.goCreate': '去创建',
  'library.actions': '{n} 个动作',
  'library.updated': '更新于 {date}',
  'library.actionMeta': '{frames} 帧 · {duration} ms',
  'library.open': '打开',
  'library.openAction': '打开动作文件夹',
  'library.promptEmpty': '无提示词',
  'library.preview': '预览',
  'library.rename': '重命名',
  'library.previewClose': '关闭',
  'library.previewLoading': '加载预览中…',
  'library.previewNone': '这个动作还没有可预览的图片。',
  'library.previewOpenAction': '打开动作文件夹',
  'library.previewOpenObject': '打开对象文件夹',
  'library.generateMotion': '生成动作',
  'library.clear': '清除',
  'library.clearConfirmTitle': '清除对象资产？',
  'library.clearConfirmBody': '将删除 {name} 及其所有动作、导出文件和预览。此操作无法恢复。',
  'library.clearCancel': '取消',
  'library.clearConfirm': '确认清除',
  'library.clearAction': '清除动作',
  'library.clearActionConfirm': '清除这个动作？',
  'library.filter.label': '作品筛选',
  'library.filter.all': '全部',
  'library.filter.packs': '素材包',
  'library.filter.singles': '单个素材',
  'library.packsTitle': '素材包',
  'library.singlesTitle': '单个素材',
  'library.packsEmpty': '还没有素材包。',
  'library.singlesEmpty': '还没有单个素材。',
  'library.pack.assets': '{n} 个素材',
  'library.pack.open': '展开素材',
  'library.pack.close': '收起素材',
  'library.pack.openFolder': '打开素材包文件夹',
  'library.pack.world': '世界观',
  'library.refine': '重新生成',
  'library.refineTitle': '重新生成素材',
  'library.refineHint': '修改提示词或视角，重新生成 4 个候选并替换该素材的源图；素材包归属与名称保持不变。',
  'library.refinePrompt': '提示词',
  'library.refineView': '视角',
  'library.refineRegenerate': '生成 4 个候选',
  'library.refineRegenerating': '生成中…',
  'library.refineApply': '应用所选',
  'library.refineCancel': '取消',
  'library.refineCurrent': '当前素材',
  'library.refineCandidates': '新候选',
  'library.refineEmpty': '点击「生成 4 个候选」后在这里选择一张。',
  'library.refineError': '重新生成失败',

  'models.title': '模型',
  'models.subtitle': '按用途分类的本地模型。每个分类启用一个。',
  'models.empty': '当前没有可显示的模型。',
  'models.desktopOnly': '模型管理仅在桌面应用中可用。',
  'models.download': '下载',
  'models.downloading': '下载中…',
  'models.use': '启用',
  'models.active': '使用中',
  'models.delete': '删除',
  'models.deleteConfirmTitle': '删除模型？',
  'models.deleteConfirmBody': '将删除已下载的模型文件 {name}，之后可以重新下载。',
  'models.deleteCancel': '取消',
  'models.deleteConfirm': '确认删除',
  'models.cat.sprite': '静态精灵生成',
  'models.cat.spriteDesc': '文字 → 像素精灵',
  'models.cat.planner': '规划（动作 / 素材包）',
  'models.cat.plannerDesc': '本地模型推导角色动作与姿势编排，并规划素材包素材清单（缺失时使用规则回退）',
  'models.model.solstice.desc': '原生 32×32 像素生成，作为本地动作的姿势与修补后端',
  'models.model.v3.desc': '文字生成像素精灵',
  'models.model.planner.desc': '本地 Qwen3 4B（MLX 4-bit），既按角色推导动作、名称与姿势编排，也规划素材包清单',

  'models.details': '详情',
  'models.repo': '仓库',
  'models.license': '许可证',
  'models.dep': '下载时会一并安装 MiniLM 文本编码器（约 470 MB）。',
  'models.dep.solstice': '下载时会一并安装 Solstice Prism 60M 文本编码器（约 276 MB，受 Gemma 条款约束）。',
  'models.loading': '读取中…',
  'models.refresh': '刷新',
  'models.engine': '引擎',
  'models.storage': '存储',
  'models.open': '打开',
  'models.status.ready': '就绪',
  'models.status.not_installed': '未安装',
  'models.status.missing': '未安装',
  'models.slot.sprite': '静态精灵',
  'models.notes.worker': 'Pixtorm 本地生成精灵、动作配方、多视角与表情表；无云端服务，VFX 尚未接入。',
} as const;

type MessageKey = keyof typeof zh;

const en: Record<MessageKey, string> = {
  'app.title': 'Pixtorm · Local-first pixel art studio. Fully offline.',
  'lang.label': 'Language',

  'nav.create': 'Create',
  'nav.library': 'Library',
  'nav.models': 'Models',

  'engine.fallback': 'Pixtorm Engine',
  'engine.tip': 'View engine status',

  'create.title': 'Create',
  'create.subtitle': 'Describe an object, then generate a sprite and motion.',
  'create.mode.label': 'Create mode',
  'create.mode.sprite': 'Sprite',
  'create.mode.packs': 'Packs',
  'pack.subtitle': 'Describe a game world, then plan and generate a full static pixel-art pack in parallel.',
  'pack.staticNote': 'Packs generate static 32x32 sprites only for now (no motion yet). Saved assets can still generate motion later from the Library.',
  'pack.step.world': 'Describe the world',
  'pack.step.plan': 'Plan pack',
  'pack.step.generate': 'Generate & choose',
  'pack.worldPlaceholder': 'e.g. A snowbound frontier village of timber lodges, frozen lakes and hardy rangers, with frost magic and old ruins under the northern lights.',
  'pack.worldHint': 'English works best. Local Qwen3 plans 12-16 assets; it falls back to deterministic rules when the local model is missing.',
  'pack.randomWorld': 'Random world',
  'pack.planButton': 'Plan pack',
  'pack.planning': 'Planning…',
  'pack.planEmpty': 'Enter a world description, then click "Plan pack" to get an asset list from the local planner.',
  'pack.source.llm': 'Local Qwen3 plan',
  'pack.source.rules': 'Rule-based plan',
  'pack.assetsCount': '{n} assets',
  'pack.generateAll': 'Generate all assets',
  'pack.replan': 'Plan again',
  'pack.backToWorld': 'Edit world',
  'pack.timing': '{ms} ms',
  'pack.assetPromptLabel': 'Prompt',
  'pack.assetViewLabel': 'View',
  'pack.status.queued': 'Queued',
  'pack.status.generating': 'Generating',
  'pack.status.done': 'Done',
  'pack.status.error': 'Failed',
  'pack.retryFailed': 'Retry failed',
  'pack.retry': 'Retry',
  'pack.regenerate': 'Regenerate',
  'pack.regenerating': 'Regenerating…',
  'pack.assetError': 'Generation failed for this asset',
  'pack.promptRequired': 'Enter a prompt first',
  'pack.include': 'Include',
  'pack.exclude': 'Exclude',
  'pack.selectAll': 'Select all',
  'pack.deselectAll': 'Deselect all',
  'pack.discardAll': 'Discard all',
  'pack.acceptSelected': 'Accept selected',
  'pack.selectedCount': '{selected}/{total} assets selected',
  'pack.acceptEmpty': 'Select at least one generated asset',
  'pack.saving': 'Saving…',
  'pack.savedTitle': 'Saved to Library',
  'pack.savedBody': 'Pack "{name}" saved with {count} assets.',
  'pack.openLibrary': 'Open Library',
  'pack.newPack': 'Create another pack',
  'pack.type.character': 'Character',
  'pack.type.animal': 'Animal',
  'pack.type.monster': 'Monster',
  'pack.type.item': 'Item',
  'pack.type.weapon': 'Weapon',
  'pack.type.armor': 'Armor / Clothing',
  'pack.type.consumable': 'Consumable / Food',
  'pack.type.prop': 'Prop',
  'pack.type.plant': 'Plant',
  'pack.type.building': 'Building',
  'pack.type.background': 'Background / Scene',
  'pack.type.terrain': 'Terrain / Tile',
  'pack.type.effect': 'Effect',
  'pack.type.vehicle': 'Vehicle',
  'pack.type.icon': 'Icon / UI',
  'create.type.label': 'Object type',
  'create.type.character': 'Character',
  'create.type.item': 'Item',
  'create.type.scene': 'Scene',
  'create.view.label': 'View',
  'create.view.front': 'Front',
  'create.view.side': 'Side',
  'create.view.back': 'Back',
  'create.generateMotion': 'Generate motion',
  'create.generateCustom': 'Generate custom motion',
  'create.stage.planning': 'Planning motion',
  'create.suggest.title': 'Suggested motions',
  'create.suggest.planning': 'Finding natural motions for this character…',
  'create.suggest.llm': 'Suggested by local Qwen3',
  'create.suggest.rules': 'Rule-based suggestions',
  'create.suggest.empty': 'No suggestions yet — describe a custom motion or use a basic action below.',
  'create.custom.title': 'Or describe a motion',
  'create.custom.placeholder': 'e.g. pounce forward and bite, or wag tail happily',
  'create.base.title': 'Basic actions',
  'create.copyanim.title': 'Local pilot: CopyAnim model (4.4M)',
  'create.copyanim.action': 'Action',
  'create.copyanim.generate': 'Generate with CopyAnim',
  'create.copyanim.generating': 'Generating with CopyAnim',
  'create.copyanim.hint': 'Local copy_animator pilot (only actions with enough training data: idle/walk/run/slash/thrust/jump/emote). Detailed or non-humanoid sprites outside the training distribution may still deform; spellcast/shoot/hurt are hidden for now.',
  'create.accept': 'Accept',
  'create.reject': 'Reject',
  'create.accepted': 'Added to Library',
  'create.openLibrary': 'Open Library',
  'create.stage.animating': 'Generating motion',
  'create.advShow': 'Advanced',
  'create.advHide': 'Hide advanced',
  'create.step.describe': 'Describe',
  'create.step.choose': 'Choose sprite',
  'create.step.motion': 'Motion',
  'create.promptHint': 'English prompts work best',
  'create.randomPrompt': 'Random prompt',
  'create.candDeselect': 'Deselect sprite',
  'create.promptPlaceholder': 'a knight in red armor holding a small sword',
  'create.generate': 'Generate',
  'create.generating': 'Generating…',
  'create.candidatesEmpty': 'Eight sprites will appear here after you generate candidates.',
  'create.buildStatic': 'Build static preview',
  'create.motionEmpty': 'Pick a sprite first, then generate motion for it.',
  'create.cancel': 'Cancel',
  'create.cancelled': 'Cancelled',
  'create.restart': 'Start over',
  'create.stage.working': 'Working',
  'motion.walk': 'Walk',
  'motion.hop': 'Hop',
  'motion.idle': 'Idle',
  'motion.static': 'Static',
  'motion.idleAuto': 'Idle effect: {mode}',
  'motion.walkAuto': 'Auto-detects biped / quadruped from the prompt',
  'motion.hopAuto': 'Best for slimes and round blobs',
  'motion.run': 'Run',
  'motion.jump': 'Jump',
  'motion.hurt': 'Hurt',
  'motion.emote': 'Emote',
  'motion.slash': 'Slash',
  'motion.cast': 'Cast',
  'motion.shoot': 'Shoot',
  'motion.block': 'Block',
  'motion.turnaround': 'Turnaround',
  'motion.expression': 'Expressions',
  'motion.runAuto': 'Reference-guided left/right stride poses alternating at a fast cadence',
  'motion.jumpAuto': 'Reference-guided crouch and tucked airborne poses with a vertical arc',
  'motion.hurtAuto': 'Recoil shift/tilt with a palette-locked flash (optional expression)',
  'motion.emoteAuto': 'Reference-guided emotional pose (cheer, slump, fists, hands up) with a small bob',
  'motion.slashAuto': 'Side view: reference-guided windup, downward strike and follow-through poses',
  'motion.castAuto': 'Front/side view: reference-guided raised-hand and spell-release poses',
  'motion.shootAuto': 'Side view: reference-guided aim and arrow-release poses',
  'motion.blockAuto': 'Front/side view: reference-guided shield-up guard pose with a breathing bob',
  'motion.turnaroundAuto': 'Uses the selected sprite as front anchor to draw front / left / right / back / three-quarter views',
  'motion.expressionAuto': 'Draws happy / sad / angry / surprised expression frames; body and palette preserved; experimental',
  'expr.happy': 'Happy',
  'expr.sad': 'Sad',
  'expr.angry': 'Angry',
  'expr.surprised': 'Surprised',
  'expr.sleepy': 'Sleepy',
  'expr.laughing': 'Laughing',
  'expr.scared': 'Scared',
  'idle.mode.body': 'Breathing',
  'idle.mode.float': 'Float',
  'idle.mode.flame': 'Flame flicker',
  'idle.mode.liquid': 'Liquid bubbles',
  'idle.mode.sway': 'Sway',
  'create.opt.frames': 'Frames',
  'create.opt.facing': 'Facing',
  'create.opt.facing.right': 'Right',
  'create.opt.facing.left': 'Left',
  'create.opt.method': 'Method',
  'create.opt.method.shear': 'Shear (identity-safe)',
  'create.opt.method.redraw': 'Leg redraw (livelier)',
  'create.opt.kind': 'Body',
  'create.opt.kind.auto': 'Auto',
  'create.opt.kind.biped': 'Biped',
  'create.opt.kind.quadruped': 'Quadruped',
  'create.opt.idleMode': 'Idle effect',
  'create.opt.idleMode.auto': 'Auto',
  'create.opt.paletteLock': 'Palette lock',
  'create.opt.expression': 'Expression',
  'create.opt.expression.none': 'None',
  'create.stage.loading': 'Loading model',
  'create.stage.sampling': 'Generating',
  'create.stage.saving': 'Saving',

  'preview.prev': 'Previous frame',
  'preview.next': 'Next frame',
  'preview.play': 'Play',
  'preview.pause': 'Pause',
  'preview.onion': 'Onion skin',
  'result.meta': '{frames} frames · {duration} ms · {frameMs} ms/frame · {unique} unique',
  'result.customNote': 'Custom action',

  'action.static': 'Static',
  'action.walk': 'Walk',
  'action.hop': 'Hop',
  'action.idle': 'Idle',
  'action.run': 'Run',
  'action.jump': 'Jump',
  'action.hurt': 'Hurt',
  'action.emote': 'Emote',
  'action.slash': 'Slash',
  'action.thrust': 'Thrust',
  'action.spellcast': 'Spellcast',
  'action.cast': 'Cast',
  'action.shoot': 'Shoot',
  'action.block': 'Block',
  'action.turnaround': 'Turnaround',
  'action.expression': 'Expressions',

  'object.sprite': 'Sprite',
  'object.character': 'Character',
  'object.item': 'Item',
  'object.scene': 'Scene',

  'library.title': 'Library',
  'library.subtitle': 'Local assets grouped by object. Each object holds all exported actions.',
  'library.loading': 'Loading…',
  'library.empty': 'No assets yet.',
  'library.goCreate': 'Create one',
  'library.actions': '{n} actions',
  'library.updated': 'Updated {date}',
  'library.actionMeta': '{frames} frames · {duration} ms',
  'library.open': 'Open',
  'library.openAction': 'Open action folder',
  'library.promptEmpty': 'No prompt',
  'library.preview': 'Preview',
  'library.rename': 'Rename',
  'library.previewClose': 'Close',
  'library.previewLoading': 'Loading preview…',
  'library.previewNone': 'No preview image for this action yet.',
  'library.previewOpenAction': 'Open action folder',
  'library.previewOpenObject': 'Open object folder',
  'library.generateMotion': 'Generate motion',
  'library.clear': 'Clear',
  'library.clearConfirmTitle': 'Clear object asset?',
  'library.clearConfirmBody': 'This deletes {name}, all its actions, exported files, and previews. This cannot be undone.',
  'library.clearCancel': 'Cancel',
  'library.clearConfirm': 'Clear',
  'library.clearAction': 'Clear action',
  'library.clearActionConfirm': 'Clear this action?',
  'library.filter.label': 'Filter library',
  'library.filter.all': 'All',
  'library.filter.packs': 'Packs',
  'library.filter.singles': 'Singles',
  'library.packsTitle': 'Packs',
  'library.singlesTitle': 'Singles',
  'library.packsEmpty': 'No packs yet.',
  'library.singlesEmpty': 'No single assets yet.',
  'library.pack.assets': '{n} assets',
  'library.pack.open': 'Show assets',
  'library.pack.close': 'Hide assets',
  'library.pack.openFolder': 'Open pack folder',
  'library.pack.world': 'World',
  'library.refine': 'Regenerate',
  'library.refineTitle': 'Regenerate asset',
  'library.refineHint': 'Edit the prompt or view, generate 4 new candidates and replace this asset\'s source; pack membership, id and name stay intact.',
  'library.refinePrompt': 'Prompt',
  'library.refineView': 'View',
  'library.refineRegenerate': 'Generate 4 candidates',
  'library.refineRegenerating': 'Generating…',
  'library.refineApply': 'Apply selected',
  'library.refineCancel': 'Cancel',
  'library.refineCurrent': 'Current asset',
  'library.refineCandidates': 'New candidates',
  'library.refineEmpty': 'Click "Generate 4 candidates" and pick one here.',
  'library.refineError': 'Regeneration failed',

  'models.title': 'Models',
  'models.subtitle': 'Local models grouped by role. One active model per category.',
  'models.empty': 'No models to show.',
  'models.desktopOnly': 'Model management is only available in the desktop app.',
  'models.download': 'Download',
  'models.downloading': 'Downloading…',
  'models.use': 'Use',
  'models.active': 'Active',
  'models.delete': 'Delete',
  'models.deleteConfirmTitle': 'Delete model?',
  'models.deleteConfirmBody': 'This removes the downloaded model files for {name}. You can download it again later.',
  'models.deleteCancel': 'Cancel',
  'models.deleteConfirm': 'Delete',
  'models.cat.sprite': 'Static sprite generation',
  'models.cat.spriteDesc': 'Text → sprites',
  'models.cat.planner': 'Planning (motion / packs)',
  'models.cat.plannerDesc': 'Local model that derives character actions/pose choreography and plans pack asset lists (rule fallback when missing)',
  'models.model.solstice.desc': 'Native 32x32 sprite generation, used as the local pose/repaint backend for motion',
  'models.model.v3.desc': 'Text to sprites',
  'models.model.planner.desc': 'Local Qwen3 4B (MLX 4-bit) that derives character actions, labels and pose choreography, and also plans pack asset lists',

  'models.details': 'Details',
  'models.repo': 'Repo',
  'models.license': 'License',
  'models.dep': 'Includes the MiniLM text encoder (~470 MB) in the download.',
  'models.dep.solstice': 'Also installs the Solstice Prism 60M text encoder (~276 MB, under Gemma Terms).',
  'models.loading': 'Loading…',
  'models.refresh': 'Refresh',
  'models.engine': 'Engine',
  'models.storage': 'Storage',
  'models.open': 'Open',
  'models.status.ready': 'Ready',
  'models.status.not_installed': 'Not installed',
  'models.status.missing': 'Not installed',
  'models.slot.sprite': 'Static sprite',
  'models.notes.worker': 'Pixtorm generates sprites, motion recipes, turnarounds and expression sheets locally; no cloud services or VFX emitters.',
};

function initialLocale(): Locale {
  try {
    const stored = localStorage.getItem('pixtorm.locale') ?? localStorage.getItem('autorig.locale');
    if (stored === 'zh' || stored === 'en') return stored;
  } catch {
    // storage unavailable
  }
  const lang = typeof navigator !== 'undefined' ? navigator.language : 'en';
  return lang.toLowerCase().startsWith('zh') ? 'zh' : 'en';
}

export const i18n = $state<{ locale: Locale }>({ locale: initialLocale() });

export function t(key: MessageKey, vars?: Record<string, string | number>): string {
  const dict = i18n.locale === 'zh' ? zh : en;
  let text = dict[key] ?? key;
  if (vars) {
    for (const [name, value] of Object.entries(vars)) {
      text = text.replaceAll(`{${name}}`, String(value));
    }
  }
  return text;
}

function applyDocumentLocale(): void {
  if (typeof document === 'undefined') return;
  const title = t('app.title');
  document.documentElement.lang = i18n.locale === 'zh' ? 'zh-CN' : 'en';
  document.title = title;
  if (isTauriRuntime()) {
    void import('@tauri-apps/api/core')
      .then(({ invoke }) => invoke('set_window_title', { title }))
      .catch(() => {});
  }
}

export function setLocale(locale: Locale): void {
  i18n.locale = locale;
  try {
    localStorage.setItem('pixtorm.locale', locale);
    localStorage.removeItem('autorig.locale');
  } catch {
    // storage unavailable
  }
  applyDocumentLocale();
}

applyDocumentLocale();

function looksLikeNetworkError(detail: string): boolean {
  return /ConnectTimeout|ReadTimeout|timed out|timeout|ConnectionError|Connection error|NameResolution|Failed to resolve|Max retries|unreachable|Network is unreachable|EOF occurred|SSLError|ProxyError|Temporary failure in name resolution|failed to establish/i.test(detail);
}

const ZH_ERROR_PATTERNS: [RegExp, string][] = [
  [/^Download finished, but model files are incomplete[\s\S]*$/, '下载完成，但模型文件不完整（缺少模型权重或文本编码器）。'],
  [/^This model is not downloaded yet and cannot be enabled\.$/, '模型尚未下载，无法启用'],
  [/^Unknown model:\s*(.+)$/, '未知模型: $1'],
  [/^No Python interpreter with huggingface_hub was found\.$/, '找不到带 huggingface_hub 的 Python 解释器'],
  [/^Missing model download script:\s*(.+)$/, '缺少模型下载脚本: $1'],
  [/^Failed to start model downloader:\s*(.+)$/, '无法启动模型下载器: $1'],
  [/^Model downloader (stdout|stderr) is unavailable\.$/, '模型下载器 $1 不可用'],
  [/^Failed while waiting for model downloader:\s*(.+)$/, '等待模型下载器失败: $1'],
  [/^Model task failed:\s*(.+)$/, '模型任务失败: $1'],
  [/^Engine task failed:\s*(.+)$/, '引擎任务失败: $1'],
  [/^Failed to create models directory:\s*(.+)$/, '无法创建模型目录: $1'],
  [/^Failed to write active\.json:\s*(.+)$/, '写入 active.json 失败: $1'],
  [/^Failed to update active\.json:\s*(.+)$/, '更新 active.json 失败: $1'],
  [/^Failed to resolve models directory:\s*(.+)$/, '无法解析模型目录: $1'],
  [/^Only models under ~\/\.pixtorm\/models\/ can be deleted\.$/, '只能删除 ~/.pixtorm/models/ 下的模型'],
  [/^Failed to delete model (.+):\s*(.+)$/, '无法删除模型 $1: $2'],
  [/^Failed to copy model file (.+)$/, '复制模型文件失败 $1'],
  [/^Failed to read legacy projects directory (.+?):\s*(.+)$/, '无法读取旧项目目录 $1: $2'],
  [/^Failed to read preview file:\s*(.+)$/, '无法读取预览文件: $1'],
  [/^Failed to create action directory (.+?):\s*(.+)$/, '无法创建动作目录 $1: $2'],
  [/^Failed to create characters directory (.+?):\s*(.+)$/, '无法创建角色目录 $1: $2'],
  [/^Failed to create directory (.+?):\s*(.+)$/, '无法创建目录 $1: $2'],
  [/^Failed to create (.+?):\s*(.+)$/, '无法创建 $1: $2'],
  [/^Failed to read (.+?):\s*(.+)$/, '无法读取 $1: $2'],
  [/^Failed to write (.+?):\s*(.+)$/, '无法写入 $1: $2'],
  [/^Failed to update (.+?):\s*(.+)$/, '无法更新 $1: $2'],
  [/^Failed to serialize (.+?):\s*(.+)$/, '序列化 $1 失败: $2'],
  [/^Failed to migrate action directory:\s*(.+)$/, '迁移动作目录失败: $1'],
  [/^Failed to migrate (.+?):\s*(.+)$/, '迁移 $1 失败: $2'],
  [/^Failed to clear object (.+?):\s*(.+)$/, '无法删除对象 $1: $2'],
  [/^Failed to clear action (.+?):\s*(.+)$/, '无法删除动作 $1: $2'],
  [/^Failed to remove empty object (.+?):\s*(.+)$/, '无法删除空对象 $1: $2'],
  [/^Failed to delete (.+)$/, '无法删除 $1'],
  [/^Action does not exist:\s*(.+)$/, '动作不存在: $1'],
  [/^Object does not exist:\s*(.+)$/, '对象不存在: $1'],
  [/^Object not found:\s*(.+)$/, '未找到对象: $1'],
  [/^Preview file does not exist:\s*(.+)$/, '预览文件不存在: $1'],
  [/^Failed to resolve objects directory:\s*(.+)$/, '无法解析对象目录: $1'],
  [/^Failed to resolve storage root:\s*(.+)$/, '无法解析存储根目录: $1'],
  [/^Path does not exist:\s*(.+)$/, '路径不存在: $1'],
  [/^Failed to open file manager:\s*(.+)$/, '无法打开文件管理器: $1'],
  [/^Invalid object name\.$/, '非法对象名'],
  [/^Invalid action name\.$/, '非法动作名'],
  [/^Invalid pack name\.$/, '非法素材包名'],
  [/^Invalid pack type:\s*(.+)$/, '非法素材类型: $1'],
  [/^Invalid view\.$/, '非法视角'],
  [/^Pack name cannot be empty\.$/, '素材包名称不能为空'],
  [/^Pack name must be at most 100 characters\.$/, '素材包名称最多 100 个字符'],
  [/^Pack needs at least one asset\.$/, '素材包至少需要一个素材'],
  [/^Asset name cannot be empty\.$/, '素材名称不能为空'],
  [/^source_png_b64 is required\.$/, '缺少源图数据'],
  [/^object_id is required\.$/, '缺少素材 ID'],
  [/^(?:ValueError: )?world description is required$/, '需要世界观描述'],
  [/^(?:ValueError: )?assets required$/, '需要至少一个素材'],
  [/^Name cannot be empty\.$/, '名称不能为空'],
  [/^Name must be at most 80 characters\.$/, '名称最多 80 个字符'],
  [/^Unsupported preview file type\.$/, '不支持的预览文件类型'],
  [/^(.+?) is not valid base64:\s*(.+)$/, '$1 不是合法 base64: $2'],
  [/^Only folders under ~\/\.pixtorm\/ can be opened\.$/, '只能打开 ~/.pixtorm/ 下的目录'],
  [/^Only files under ~\/\.pixtorm\/assets\/objects\/ can be read\.$/, '只能读取 ~/.pixtorm/assets/objects/ 下的文件'],
  [/^Only objects under ~\/\.pixtorm\/assets\/objects\/ can be cleared\.$/, '只能删除 ~/.pixtorm/assets/objects/ 下的对象'],
  [/^Only objects under ~\/\.pixtorm\/assets\/objects\/ can be modified\.$/, '只能修改 ~/.pixtorm/assets/objects/ 下的对象'],
  [/^Solstice 62M is not installed\. Download it from the Models page\.$/, 'Solstice 62M 未安装：请到 Models 页面下载'],
  [/^Solstice Prism 60M text encoder is not installed\.$/, 'Solstice Prism 60M 文本编码器未安装'],
  [/^sprite not found:\s*(.+)$/, '未找到精灵: $1'],
  [/^(?:ValueError: )?unsupported motion:\s*(.+)$/, '不支持的动作: $1'],
  [/^(?:ValueError: )?motion '(.+?)' is disabled$/, "动作 '$1' 已停用"],
  [/^(?:ValueError: )?motion '(.+?)' is not available for category '(.+?)' \(supported: (.+)\)$/, "动作 '$1' 不适用于对象类型 '$2'（支持：$3）"],
  [/^(?:ValueError: )?motion '(.+?)' requires a side view \(got '(.+?)'\)$/, "动作 '$1' 需要侧面视角（当前：$2）"],
  [/^(?:ValueError: )?motion '(.+?)' supports views:\s*(.+?) \(got '(.+?)'\)$/, "动作 '$1' 支持的视角：$2（当前：$3）"],
  [/^(?:ValueError: )?prompt is required for motion '(.+?)'$/, "动作 '$1' 需要提示词"],
  [/^(?:ValueError: )?prompt is required for turnaround$/, '生成多视角需要提示词'],
  [/^(?:ValueError: )?prompt is required for expression$/, '生成表情表需要提示词'],
  [/^(?:ValueError: )?prompt (?:is )?required$/, '需要提示词'],
  [/^(?:ValueError: )?emote could not detect a face on this sprite$/, '表情动作未能在这张精灵上识别到面部'],
  [/^(?:ValueError: )?emote expression must be one of\s*(.+)$/, '表情动作的表情必须是以下之一: $1'],
  [/^(?:ValueError: )?hurt expression must be one of\s*(.+)$/, '受击表情必须是以下之一: $1'],
  [/^(?:ValueError: )?unknown expression '(.+?)'; use\s*(.+)$/, "未知表情 '$1'；可用: $2"],
  [/^(?:ValueError: )?expression sheet draws non-neutral expressions; the source sprite is the neutral frame$/, '表情表只绘制非中性表情；源精灵即中性帧'],
  [/^(?:ValueError: )?expressions needs at least one expression$/, '至少需要一个表情'],
  [/^(?:ValueError: )?expression method must be one of\s*(.+)$/, '表情绘制方式必须是以下之一: $1'],
  [/^(?:ValueError: )?mask_path not found:\s*(.+)$/, '未找到遮罩文件: $1'],
];

/** Translates backend error strings at the display layer according to the current UI locale. */
export function localizeError(message: string): string {
  const raw = (message || '').trim();
  if (!raw) return raw;
  const isEn = i18n.locale === 'en';
  const download = raw.match(/^Failed to download (.+?):\s*([\s\S]*)$/);
  if (download) {
    const repo = download[1];
    const detail = download[2].trim();
    if (looksLikeNetworkError(detail)) {
      return isEn
        ? `Failed to download ${repo}: could not connect to Hugging Face or hf-mirror. Check your network and try again.`
        : `下载 ${repo} 失败：无法连接 Hugging Face 或 hf-mirror，请检查网络后重试。`;
    }
    return isEn ? `Failed to download ${repo}: ${detail}` : `下载 ${repo} 失败：${detail}`;
  }
  if (!isEn) {
    for (const [pattern, replacement] of ZH_ERROR_PATTERNS) {
      if (pattern.test(raw)) return raw.replace(pattern, replacement);
    }
  }
  return raw;
}

export function errorText(e: unknown): string {
  return localizeError(e instanceof Error ? e.message : String(e));
}

const OBJECT_KEYS: Record<string, MessageKey> = {
  sprite: 'object.sprite',
  character: 'object.character',
  item: 'object.item',
  scene: 'object.scene',
};

export function objectName(id: string): string {
  const key = OBJECT_KEYS[id];
  return key ? t(key) : id;
}

const ACTION_KEYS: Record<string, MessageKey> = {
  static: 'action.static',
  walk: 'action.walk',
  hop: 'action.hop',
  idle: 'action.idle',
  run: 'action.run',
  jump: 'action.jump',
  hurt: 'action.hurt',
  emote: 'action.emote',
  slash: 'action.slash',
  thrust: 'action.thrust',
  spellcast: 'action.spellcast',
  cast: 'action.cast',
  shoot: 'action.shoot',
  block: 'action.block',
  turnaround: 'action.turnaround',
  expression: 'action.expression',
};

export function actionName(key: string): string {
  const msg = ACTION_KEYS[key];
  return msg ? t(msg) : key;
}

const PACK_TYPE_KEYS: Record<string, MessageKey> = {
  character: 'pack.type.character',
  animal: 'pack.type.animal',
  monster: 'pack.type.monster',
  item: 'pack.type.item',
  weapon: 'pack.type.weapon',
  armor: 'pack.type.armor',
  consumable: 'pack.type.consumable',
  prop: 'pack.type.prop',
  plant: 'pack.type.plant',
  building: 'pack.type.building',
  background: 'pack.type.background',
  terrain: 'pack.type.terrain',
  effect: 'pack.type.effect',
  vehicle: 'pack.type.vehicle',
  icon: 'pack.type.icon',
};

export function packTypeLabel(packType: string): string {
  const key = PACK_TYPE_KEYS[packType];
  return key ? t(key) : packType;
}

export function stageLabel(stage: string): string {
  if (i18n.locale === 'en') return stage;
  if (stage.includes('Loading planner') || stage.includes('加载规划')) return '加载规划模型';
  if (stage.includes('Planning pack') || stage.includes('规划素材包')) return '规划素材包中';
  if (stage.includes('Validating pack') || stage.includes('校验素材包')) return '校验素材包';
  if (stage.includes('Planned pack') || stage.includes('素材包规划完成')) return '素材包规划完成';
  if (stage.includes('Generating pack') || stage.includes('生成素材包')) return '生成素材包中';
  if (stage.includes('Planning motion') || stage.includes('规划动作')) return '规划动作中';
  if (stage.includes('Validating plan') || stage.includes('校验动作')) return '校验动作方案';
  if (stage.includes('Planned motion') || stage.includes('动作规划')) return '动作规划完成';
  if (stage.includes('Loading model') || stage.includes('加载')) return '加载模型中';
  if (stage.includes('Generating candidates') || stage.includes('生成候选')) return '生成候选中';
  if (stage.includes('Generating motion') || stage.includes('生成动作') || stage.includes('生成动画')) return '生成动作中';
  if (stage.includes('Generating views') || stage.includes('生成多视角')) return '生成多视角中';
  if (stage.includes('Generating expressions') || stage.includes('生成表情')) return '生成表情中';
  if (stage.includes('Saving motion') || stage.includes('保存动作') || stage.includes('保存动画')) return '保存动作中';
  if (stage.includes('Expression ')) return stage.replace('Expression ', '表情 ');
  if (stage.includes('Leg redraw')) return stage.replace('Leg redraw', '腿部重绘');
  if (stage.includes('腿部重绘')) return stage;
  if (stage.includes('Saving') || stage.includes('保存')) return '保存中';
  return stage;
}

function translateNote(note: string): string {
  const workerEn = en['models.notes.worker'];
  const legacyZh = zh['models.notes.worker'];
  const legacyEn = 'Pixtorm generates sprites and motion locally; VFX emitters are not wired yet.';
  if (note === workerEn || note === legacyZh || note === legacyEn) return t('models.notes.worker');
  if (i18n.locale === 'zh' && note === 'Open the desktop app to start the real Rust + Python engine worker.') {
    return '请打开桌面应用以启动真实的 Rust + Python 引擎 Worker。';
  }
  return note;
}

export function localizeEngineStatus(status: EngineStatus): EngineStatus {
  const enMode = i18n.locale === 'en';
  let label = status.label;
  if (!enMode && label === 'Pixtorm Engine · offline') label = 'Pixtorm Engine · 离线';
  else if (!enMode && label === 'Pixtorm Engine · desktop only') label = 'Pixtorm Engine · 仅桌面端';
  let transport = status.transport;
  if (enMode && transport === 'Rust Worker + Python 模型适配') transport = 'Rust worker + Python model sidecars';
  else if (!enMode && transport === 'Rust worker + Python model sidecars') transport = 'Rust Worker + Python 模型适配';
  return {
    ...status,
    label,
    transport,
    notes: translateNote(status.notes),
    models: status.models.map((m) => ({ ...m, slot: modelSlotLabel(m.slot) })),
  };
}

export function modelSlotLabel(slot: string): string {
  if (slot.toLowerCase().includes('static sprite') || slot.includes('静态精灵')) return t('models.slot.sprite');
  return slot;
}

export function modelStatusLabel(status: string): string {
  const lower = status.toLowerCase();
  if (lower === 'ready') return t('models.status.ready');
  if (lower === 'not_installed' || lower === 'missing') return t('models.status.not_installed');
  return status;
}

export function modelStatusTone(status: string): 'ok' | 'warn' | 'neutral' {
  const lower = status.toLowerCase();
  if (lower === 'ready') return 'ok';
  if (lower === 'not_installed' || lower === 'missing') return 'warn';
  return 'neutral';
}
