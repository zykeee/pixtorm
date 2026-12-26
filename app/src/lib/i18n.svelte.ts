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
  'create.type.label': '对象类型',
  'create.type.character': '角色',
  'create.type.item': '物品',
  'create.type.scene': '场景',
  'create.view.label': '视角',
  'create.view.front': '正面',
  'create.view.side': '侧面',
  'create.view.back': '背面',
  'create.generateMotion': '生成动作',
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
  'models.model.solstice.desc': '原生 32×32 像素生成，支持 walk / hop / idle 动作',
  'models.model.v3.desc': '文字生成像素精灵',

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
  'models.notes.worker': 'Pixtorm 本地生成精灵与动作；VFX 尚未接入。',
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
  'create.type.label': 'Object type',
  'create.type.character': 'Character',
  'create.type.item': 'Item',
  'create.type.scene': 'Scene',
  'create.view.label': 'View',
  'create.view.front': 'Front',
  'create.view.side': 'Side',
  'create.view.back': 'Back',
  'create.generateMotion': 'Generate motion',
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
  'models.model.solstice.desc': 'Native 32x32 sprite generation with walk / hop / idle motion',
  'models.model.v3.desc': 'Text to sprites',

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
  'models.notes.worker': 'Pixtorm generates sprites and motion locally; VFX emitters are not wired yet.',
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
};

export function actionName(key: string): string {
  const msg = ACTION_KEYS[key];
  return msg ? t(msg) : key;
}

export function stageLabel(stage: string): string {
  if (i18n.locale === 'en') return stage;
  if (stage.includes('Loading model') || stage.includes('加载')) return '加载模型中';
  if (stage.includes('Generating candidates') || stage.includes('生成候选')) return '生成候选中';
  if (stage.includes('Generating motion') || stage.includes('生成动作') || stage.includes('生成动画')) return '生成动作中';
  if (stage.includes('Saving motion') || stage.includes('保存动作') || stage.includes('保存动画')) return '保存动作中';
  if (stage.includes('Leg redraw')) return stage.replace('Leg redraw', '腿部重绘');
  if (stage.includes('腿部重绘')) return stage;
  if (stage.includes('Saving') || stage.includes('保存')) return '保存中';
  return stage;
}

function translateNote(note: string): string {
  const workerEn = en['models.notes.worker'];
  const legacyZh = zh['models.notes.worker'];
  if (note === workerEn || note === legacyZh) return t('models.notes.worker');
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
