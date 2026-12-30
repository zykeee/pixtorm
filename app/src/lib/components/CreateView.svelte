<script lang="ts">
  import { tick, untrack } from 'svelte';
  import { FRAME_SIZE, FRAME_STRIDE } from '../demoData';
  import { PROMPT_PRESETS } from '../promptPresets';
  import { EngineCancelledError, engine } from '../engine';
  import type { AnimateRequest, MotionActionPlan, MotionType } from '../engine/types';
  import { actionName, errorText, objectName, stageLabel, t } from '../i18n.svelte';
  import { storage } from '../storage';
  import type { Candidate, EngineEvent, ObjectRecord, RenderResult } from '../types';
  import PacksView from './PacksView.svelte';

  type ObjectType = 'character' | 'item' | 'scene';
  type ViewType = 'front' | 'side' | 'back';
  type IdleModeOpt = 'auto' | 'body' | 'float' | 'flame' | 'liquid' | 'sway';
  type IdleMode = Exclude<IdleModeOpt, 'auto'>;
  type AttachRequest = { object: ObjectRecord; nonce: number };

  let {
    onExported,
    onOpenLibrary,
    focusTick = 0,
    active = true,
    attachRequest = null,
  }: {
    onExported?: () => void;
    onOpenLibrary?: () => void;
    focusTick?: number;
    active?: boolean;
    attachRequest?: AttachRequest | null;
  } = $props();

  const objectTypes: ObjectType[] = ['character', 'item', 'scene'];
  const viewTypes: ViewType[] = ['front', 'side', 'back'];
  const isMac = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);
  const generateShortcut = isMac ? '⌘↵' : 'Ctrl+↵';

  let prompt = $state('');
  let mode = $state<'sprite' | 'packs'>('sprite');
  let objectType = $state<ObjectType>('character');
  let view = $state<ViewType>('side');
  let candidates = $state<Candidate[]>([]);
  let selectedId = $state<string | null>(null);
  let generating = $state(false);
  let motion = $state<MotionType>('walk');
  let advOpen = $state(false);
  let walkFrames = $state(6);
  let hopFrames = $state(4);
  let idleFrames = $state(4);
  let facing = $state<'right' | 'left'>('right');
  let method = $state<'shear' | 'redraw'>('shear');
  let kind = $state<'auto' | 'biped' | 'quadruped'>('auto');
  let idleModeOverride = $state<IdleModeOpt>('auto');
  let paletteLock = $state(true);
  let hurtExpression = $state('');
  let acting = $state(false);
  let stage = $state('');
  let percent = $state(0);
  let cancelled = $state(false);
  let genStage = $state('');
  let genPercent = $state(0);
  let error = $state('');
  let result = $state<RenderResult | null>(null);
  let attached = $state<ObjectRecord | null>(null);
  let saving = $state(false);
  let accepted = $state(false);
  let lastAttachNonce = 0;
  let motionSuggestions = $state<MotionActionPlan[]>([]);
  let planSource = $state<'llm' | 'rules' | ''>('');
  let planning = $state(false);
  let planStage = $state('');
  let planPercent = $state(0);
  let planError = $state('');
  let selectedPlanId = $state<string | null>(null);
  let customMotion = $state('');
  const COPYANIM_ACTIONS = ['idle', 'walk', 'run', 'slash', 'thrust', 'jump', 'emote'] as const;
  type CopyAnimAction = (typeof COPYANIM_ACTIONS)[number];
  let copyAnimAction = $state<CopyAnimAction>('walk');
  let copyAnimFacing = $state<'left' | 'right'>('left');
  let planKeyAttempted = '';
  let planSeq = 0;

  let playerFrame = $state(0);
  let playing = $state(true);
  let onion = $state(false);
  let canvasEl = $state<HTMLCanvasElement | null>(null);
  let stripImg = $state<HTMLImageElement | null>(null);
  let promptEl = $state<HTMLTextAreaElement | null>(null);
  let candListEl = $state<HTMLDivElement | null>(null);
  let animateBtnEl = $state<HTMLButtonElement | null>(null);
  let acceptBtnEl = $state<HTMLButtonElement | null>(null);
  let jobSeq = 0;

  const skeletons = Array.from({ length: 8 }, (_, i) => i);

  const selected = $derived(candidates.find((c) => c.id === selectedId) ?? null);
  const spriteActive = $derived(active && mode === 'sprite');
  const currentStep = $derived(selected ? 3 : candidates.length > 0 || generating ? 2 : 1);
  const step1Locked = $derived(!!selected || generating || acting || !!result);
  const step2Locked = $derived(!!result || acting);
  const detectedIdleMode = $derived(detectIdleMode(prompt));
  const effectiveIdleMode = $derived<IdleMode>(idleModeOverride === 'auto' ? detectedIdleMode : idleModeOverride);
  const EXPRESSION_OPTIONS = ['happy', 'sad', 'angry', 'surprised', 'laughing', 'sleepy', 'scared'] as const;
  const EXPRESSION_SHEET_DEFAULT = ['happy', 'sad', 'angry', 'surprised'];
  const TURNAROUND_VIEWS = ['front', 'left', 'right', 'back', 'three-quarter'];
  const motionOptions = $derived<MotionType[]>(
    objectType === 'character'
      ? view === 'back'
        ? ['walk', 'hop', 'idle', 'hurt', 'turnaround']
        : ['walk', 'hop', 'idle', 'hurt', 'turnaround', 'expression']
      : objectType === 'item'
        ? ['idle', 'static']
        : detectedIdleMode !== 'body'
          ? ['static', 'idle']
          : ['static'],
  );
  const selectedPlan = $derived(motionSuggestions.find((p) => p.id === selectedPlanId) ?? null);
  const usingCustomInput = $derived(customMotion.trim().length > 0);
  const usingPlan = $derived(!!selectedPlan || usingCustomInput);
  const hasAdvanced = $derived(
    (motion !== 'static' && motion !== 'turnaround') || usingPlan,
  );
  const planKey = $derived(
    selected && objectType === 'character'
      ? `${selected.id}|${stripViewSuffix(prompt)}|${view}`
      : '',
  );

  function detectIdleMode(text: string): IdleMode {
    const p = text.toLowerCase();
    const words = (re: RegExp) => re.test(p);
    if (words(/\b(torch|candle|campfire|bonfire|fire|flame|flames|brazier|lantern|fireplace|burning)\b/)) return 'flame';
    if (words(/\b(potion|bottle|flask|vial|cauldron|beaker|jar of)\b/)) return 'liquid';
    if (words(/\b(plant|tree|flower|flowers|grass|fern|bush|cactus|sapling|vine|vines|reeds?|sunflower)\b/)) return 'sway';
    if (words(/\b(ghost|fairy|bat|floating|flying|hovering|wisp|spirit|jellyfish|balloon)\b/)) return 'float';
    return 'body';
  }

  function typeLabel(o: ObjectType): string {
    if (o === 'character') return t('create.type.character');
    if (o === 'item') return t('create.type.item');
    return t('create.type.scene');
  }
  function viewLabel(v: ViewType): string {
    if (v === 'front') return t('create.view.front');
    if (v === 'side') return t('create.view.side');
    return t('create.view.back');
  }
  function motionLabel(m: MotionType): string {
    switch (m) {
      case 'walk': return t('motion.walk');
      case 'hop': return t('motion.hop');
      case 'idle': return t('motion.idle');
      case 'static': return t('motion.static');
      case 'run': return t('motion.run');
      case 'jump': return t('motion.jump');
      case 'hurt': return t('motion.hurt');
      case 'emote': return t('motion.emote');
      case 'slash': return t('motion.slash');
      case 'cast': return t('motion.cast');
      case 'shoot': return t('motion.shoot');
      case 'block': return t('motion.block');
      case 'turnaround': return t('motion.turnaround');
      case 'expression': return t('motion.expression');
      default: return m;
    }
  }
  function motionNote(m: MotionType): string {
    switch (m) {
      case 'idle': return t('motion.idleAuto', { mode: idleModeLabel(effectiveIdleMode) });
      case 'walk': return t('motion.walkAuto');
      case 'hop': return t('motion.hopAuto');
      case 'run': return t('motion.runAuto');
      case 'jump': return t('motion.jumpAuto');
      case 'hurt': return t('motion.hurtAuto');
      case 'emote': return t('motion.emoteAuto');
      case 'slash': return t('motion.slashAuto');
      case 'cast': return t('motion.castAuto');
      case 'shoot': return t('motion.shootAuto');
      case 'block': return t('motion.blockAuto');
      case 'turnaround': return t('motion.turnaroundAuto');
      case 'expression': return t('motion.expressionAuto');
      default: return '';
    }
  }
  function exprLabel(name: string): string {
    switch (name) {
      case 'happy': return t('expr.happy');
      case 'sad': return t('expr.sad');
      case 'angry': return t('expr.angry');
      case 'surprised': return t('expr.surprised');
      case 'sleepy': return t('expr.sleepy');
      case 'laughing': return t('expr.laughing');
      case 'scared': return t('expr.scared');
      default: return name;
    }
  }
  function idleModeLabel(m: IdleMode): string {
    if (m === 'float') return t('idle.mode.float');
    if (m === 'flame') return t('idle.mode.flame');
    if (m === 'liquid') return t('idle.mode.liquid');
    if (m === 'sway') return t('idle.mode.sway');
    return t('idle.mode.body');
  }

  function defaultMotion(type: ObjectType): MotionType {
    if (type === 'character') return 'walk';
    if (type === 'item') return 'idle';
    return 'static';
  }

  function stripViewSuffix(text: string): string {
    return text
      .trim()
      .replace(/\s*,?\s*(front|side|back)\s+view\b/gi, '')
      .replace(/\s{2,}/g, ' ')
      .replace(/\s*,\s*,+/g, ',')
      .replace(/^[,\s]+|[,\s]+$/g, '');
  }

  function captionText(): string {
    const base = stripViewSuffix(prompt);
    return base ? `${base}, ${view} view` : `${view} view`;
  }

  function viewFromObject(obj: ObjectRecord): ViewType {
    if (obj.view === 'front' || obj.view === 'side' || obj.view === 'back') return obj.view;
    const m = obj.prompt.match(/\b(front|side|back)\s+view\b/i);
    const v = m?.[1]?.toLowerCase();
    return v === 'front' || v === 'back' ? v : 'side';
  }

  function categoryFromObject(obj: ObjectRecord): ObjectType {
    if (obj.category === 'character' || obj.category === 'item' || obj.category === 'scene') return obj.category;
    const p = stripViewSuffix(obj.prompt).toLowerCase();
    if (/\b(knight|elf|archer|dwarf|blacksmith|mage|wizard|goblin|rogue|skeleton|warrior|rabbit|wolf|slime|fox|pirate|captain|ninja|girl|boy|villager|robot|druid|guard|cat|nomad|dragon|vampire|man|woman|person|hero|heroine|monk|witch|king|queen|soldier|orc|thief|assassin|paladin|cleric|bard|ranger|demon|angel|creature|monster|animal|dog|bird|fairy|ghost|imp)\b/.test(p)) return 'character';
    if (/\b(cottage|campfire|forest|clearing|cave|beach|well|market|stall|castle|tower|moon|mushroom house|lava|fountain|bridge|river|field|sunflower|graveyard|tombstones?|landscape|background|scene|village|room|house|garden|mountain|lake|desert|island|ruins|shrine|temple|dungeon|street|town|harbor|cliff|valley)\b/.test(p)) return 'scene';
    if (/\b(potion|bottle|flask|torch|chest|sword|shield|key|crystal|book|books|lantern|backpack|compass|crown|berries|vine|plant|flower|flowers|gem|coin|staff|wand|bow|arrow|ring|amulet|helmet|armor|bag|box|crate|barrel|lamp|rock|stone|fruit|orb|skull|bone|clover|bell|boot|glove|cloak|table|chair|door|fence|sign|lever|button|scroll|relic|idol|statue)\b/.test(p)) return 'item';
    return 'character';
  }

  function loadAttachedObject(obj: ObjectRecord): void {
    mode = 'sprite';
    const cat = categoryFromObject(obj);
    const v = viewFromObject(obj);
    const base = stripViewSuffix(obj.prompt) || obj.prompt.trim();
    objectType = cat;
    view = v;
    prompt = base;
    motion = defaultMotion(cat);
    advOpen = false;
    idleModeOverride = 'auto';
    paletteLock = true;
    hurtExpression = '';
    error = ''; cancelled = false; genPercent = 0; percent = 0; stage = ''; genStage = '';
    result = null; accepted = false;
    resetPlanState();
    const id = obj.spriteId || `library-${obj.id}`;
    candidates = [{
      id,
      index: 0,
      objectId: cat,
      seed: 0,
      label: obj.name,
      caption: obj.prompt,
      src: obj.thumbSrc ?? '',
    }];
    selectedId = id;
    attached = obj;
    playing = true;
    playerFrame = 0;
  }

  $effect(() => {
    const req = attachRequest;
    if (!req || req.nonce === lastAttachNonce) return;
    lastAttachNonce = req.nonce;
    untrack(() => loadAttachedObject(req.object));
  });

  function nextJob(prefix: string): string {
    jobSeq += 1;
    return `${prefix}-${Date.now()}-${jobSeq}`;
  }
  function errText(e: unknown): string {
    return errorText(e);
  }

  function clearOutputs(): void {
    candidates = []; selectedId = null; result = null; accepted = false; attached = null;
    error = ''; cancelled = false; genPercent = 0; percent = 0; stage = '';
    resetPlanState();
  }

  function resetPlanState(): void {
    planSeq += 1;
    motionSuggestions = [];
    planSource = '';
    planning = false;
    planStage = '';
    planPercent = 0;
    planError = '';
    selectedPlanId = null;
    customMotion = '';
    planKeyAttempted = '';
  }

  function onPlanEvent(ev: EngineEvent): void {
    if (ev.event === 'job.progress') {
      planStage = ev.stage ? stageLabel(ev.stage) : '';
      planPercent = ev.percent;
    }
  }

  async function requestPlan(): Promise<void> {
    const seq = ++planSeq;
    planning = true; planError = ''; planStage = ''; planPercent = 0; planSource = '';
    motionSuggestions = [];
    selectedPlanId = null;
    try {
      const res = await engine.planMotion(
        { prompt: stripViewSuffix(prompt), category: objectType, view, jobId: nextJob('plan') },
        onPlanEvent,
      );
      if (seq !== planSeq) return;
      motionSuggestions = res.actions ?? [];
      planSource = res.source;
    } catch (e) {
      if (seq !== planSeq) return;
      planError = errText(e);
    } finally {
      if (seq === planSeq) { planning = false; planStage = ''; planPercent = 0; }
    }
  }

  $effect(() => {
    const key = planKey;
    if (!key || !spriteActive) return;
    if (planKeyAttempted === key) return;
    if (result || acting) return;
    planKeyAttempted = key;
    void requestPlan();
  });

  function selectPlan(plan: MotionActionPlan): void {
    if (acting || !selected || result) return;
    selectedPlanId = selectedPlanId === plan.id ? null : plan.id;
    customMotion = '';
    accepted = false; error = ''; stage = ''; percent = 0;
  }

  function onCustomMotionInput(): void {
    if (selectedPlanId) selectedPlanId = null;
    accepted = false; error = '';
  }

  function setObjectType(next: ObjectType): void {
    if (step1Locked || objectType === next) return;
    objectType = next;
    motion = defaultMotion(next);
    clearOutputs();
  }

  function setView(next: ViewType): void {
    if (step1Locked || view === next) return;
    view = next;
    clearOutputs();
  }

  function randomPrompt(): void {
    if (step1Locked) return;
    const pool = PROMPT_PRESETS.filter((p) => p.type === objectType);
    const current = prompt.trim();
    const fresh = pool.filter((p) => p.prompt !== current);
    const choices = fresh.length > 0 ? fresh : pool;
    const pick = choices[Math.floor(Math.random() * choices.length)];
    if (!pick) return;
    prompt = pick.prompt;
    void tick().then(() => {
      promptEl?.focus();
      promptEl?.setSelectionRange(prompt.length, prompt.length);
    });
  }

  function setMotion(next: MotionType): void {
    if (acting || !selected || result) return;
    if (motion === next && !selectedPlanId && !customMotion.trim()) return;
    motion = next;
    selectedPlanId = null;
    customMotion = '';
    accepted = false; error = ''; stage = ''; percent = 0;
  }

  function handleGenerateShortcut(e: KeyboardEvent): void {
    if (!spriteActive) return;
    if (e.key !== 'Enter' || e.altKey || e.shiftKey || !(e.metaKey || e.ctrlKey)) return;
    if (currentStep <= 2) {
      if (step1Locked || !prompt.trim()) return;
      e.preventDefault();
      void handleGenerate();
      return;
    }
    if (currentStep === 3 && !result && !acting) {
      e.preventDefault();
      void handleAnimate();
    }
  }

  function onGenerateEvent(ev: EngineEvent): void {
    if (ev.event === 'job.progress') {
      genStage = ev.stage ? stageLabel(ev.stage) : t('create.stage.working');
      genPercent = ev.percent;
    }
  }

  async function handleGenerate(): Promise<void> {
    if (step1Locked || !prompt.trim()) return;
    generating = true; error = ''; cancelled = false; candidates = []; selectedId = null; result = null; accepted = false; attached = null;
    resetPlanState();
    genStage = t('create.stage.loading'); genPercent = 0;
    try {
      candidates = await engine.generateSprites({
        prompt: captionText(), n: 8, jobId: nextJob('sprite'), category: objectType, view,
      }, onGenerateEvent);
    } catch (e) { error = errText(e); } finally { generating = false; genStage = ''; }
  }

  function handleSelect(c: Candidate): void {
    if (generating || acting || result) return;
    result = null; accepted = false; error = ''; cancelled = false;
    if (selectedId === c.id) {
      selectedId = null;
      resetPlanState();
      if (attached) {
        attached = null;
        candidates = [];
      }
      return;
    }
    attached = null;
    resetPlanState();
    selectedId = c.id;
  }

  function onActionEvent(ev: EngineEvent): void {
    if (ev.event === 'job.progress') {
      stage = ev.stage ? stageLabel(ev.stage) : t('create.stage.working');
      percent = ev.percent;
    }
  }

  async function handleAnimate(): Promise<void> {
    if (acting || !selected || result) return;
    acting = true; error = ''; cancelled = false; accepted = false;
    percent = 0; stage = t('create.stage.animating');
    const jobId = nextJob('motion');
    const options: NonNullable<AnimateRequest['options']> = { paletteLock };
    if (motion === 'walk') {
      options.frames = walkFrames; options.facing = facing; options.method = method; options.kind = kind;
    } else if (motion === 'hop') {
      options.frames = hopFrames; options.facing = facing; options.method = method;
    } else if (motion === 'idle') {
      options.frames = idleFrames; options.idleMode = idleModeOverride;
    } else if (motion === 'hurt') {
      options.facing = facing;
      if (hurtExpression) options.expression = hurtExpression;
    }
    const onCustomPlanEvent = (ev: EngineEvent): void => {
      if (ev.event !== 'job.progress') return;
      stage = ev.stage ? stageLabel(ev.stage) : t('create.stage.planning');
      percent = Math.round((ev.percent ?? 0) * 0.12);
    };
    try {
      const base = {
        spriteId: selected.id,
        seed: selected.seed,
        spritePath: attached ? `${attached.dir}/source.png` : undefined,
        prompt: captionText(), category: objectType, view,
      };
      let chosenPlan: MotionActionPlan | null = null;
      if (objectType === 'character') {
        const instruction = customMotion.trim();
        if (instruction) {
          stage = t('create.stage.planning'); percent = 1;
          const planned = await engine.planMotion(
            {
              prompt: stripViewSuffix(prompt), category: objectType, view,
              instruction, jobId: nextJob('plan'),
            },
            onCustomPlanEvent,
          );
          chosenPlan = planned.actions[0] ?? null;
          if (!chosenPlan) throw new Error('Motion planning returned no action');
          stage = t('create.stage.animating'); percent = 12;
        } else if (selectedPlan) {
          chosenPlan = selectedPlan;
        }
      }
      let r: RenderResult;
      if (chosenPlan) {
        r = await engine.animate(
          { ...base, motion: 'custom', options: { paletteLock, plan: chosenPlan }, jobId },
          onActionEvent,
        );
      } else if (motion === 'turnaround') {
        r = await engine.turnaround({ ...base, views: [...TURNAROUND_VIEWS], jobId }, onActionEvent);
      } else if (motion === 'expression') {
        r = await engine.expression({ ...base, expressions: [...EXPRESSION_SHEET_DEFAULT], paletteSnap: paletteLock, jobId }, onActionEvent);
      } else {
        r = await engine.animate({ ...base, motion, options, jobId }, onActionEvent);
      }
      percent = 100; result = r; playerFrame = 0; playing = true;
    } catch (e) {
      if (e instanceof EngineCancelledError) cancelled = true; else error = errText(e);
    } finally { acting = false; stage = ''; }
  }

  async function handleCopyAnim(): Promise<void> {
    if (acting || !selected || result) return;
    acting = true; error = ''; cancelled = false; accepted = false;
    percent = 0; stage = t('create.copyanim.generating');
    const jobId = nextJob('copyanim');
    const direction = view === 'front' ? 'down' : view === 'back' ? 'up' : copyAnimFacing;
    try {
      const r = await engine.copyAnim({
        spriteId: selected.id,
        spritePath: attached ? `${attached.dir}/source.png` : undefined,
        prompt: captionText(), category: objectType, view,
        action: copyAnimAction, direction, paletteLock, jobId,
      }, onActionEvent);
      percent = 100; result = r; playerFrame = 0; playing = true;
    } catch (e) {
      if (e instanceof EngineCancelledError) cancelled = true; else error = errText(e);
    } finally { acting = false; stage = ''; }
  }

  function resetFlow(): void {
    if (acting || saving) return;
    prompt = '';
    candidates = []; selectedId = null; result = null; accepted = false; attached = null;
    error = ''; cancelled = false; genPercent = 0; percent = 0; stage = ''; genStage = '';
    advOpen = false; idleModeOverride = 'auto';
    motion = defaultMotion(objectType);
    resetPlanState();
  }

  function resultTitle(r: RenderResult): string {
    return `${objectName(r.objectId)} · ${r.custom ? r.action : actionName(r.actionKey)}`;
  }

  function handleReject(): void {
    if (saving || acting) return;
    result = null; accepted = false; error = ''; cancelled = false; percent = 0; stage = '';
  }

  async function handleAccept(): Promise<void> {
    if (saving || acting || !result) return;
    const r = result;
    saving = true; error = '';
    try {
      await storage.saveToLibrary({
        createdAt: new Date().toISOString(), spriteId: r.spriteId,
        title: resultTitle(r),
        prompt: captionText(), action: r.action, actionKey: r.actionKey,
        objectId: attached?.id ?? r.objectId,
        category: objectType, view,
        frames: r.qa.frames, durationMs: r.qa.durationMs, frameMs: r.qa.frameMs, custom: r.custom,
        sourceSrc: r.sourceSrc, stripSrc: r.stripSrc, gifSrc: r.gifSrc, planBundle: r.planBundle, qa: r.qa,
      });
      result = null; accepted = true;
      onExported?.();
    } catch (e) { error = errText(e); } finally { saving = false; }
  }

  async function focusActionable(): Promise<void> {
    await tick();
    if (!selected) {
      if (generating || acting) return;
      if (candidates.length > 0) {
        const first = candListEl?.querySelector<HTMLButtonElement>('button.cand:not(:disabled)');
        if (first) { first.focus(); return; }
      }
      if (promptEl && !promptEl.disabled) promptEl.focus();
      return;
    }
    if (result) {
      if (!acceptBtnEl?.disabled) acceptBtnEl?.focus();
      return;
    }
    if (!acting && animateBtnEl && !animateBtnEl.disabled) animateBtnEl.focus();
  }

  $effect(() => {
    if (focusTick > 0 && spriteActive) void focusActionable();
  });

  function step(delta: number): void {
    if (!result) return;
    playing = false;
    const n = Math.max(1, result.qa.frames);
    playerFrame = (playerFrame + delta + n) % n;
  }

  $effect(() => {
    const src = result?.stripSrc;
    stripImg = null;
    if (!src) return;
    const im = new Image();
    let alive = true;
    im.onload = () => { if (alive) stripImg = im; };
    im.src = src;
    return () => { alive = false; im.onload = null; };
  });

  $effect(() => {
    const r = result; const play = playing;
    if (!r || !play || !spriteActive) return;
    const n = Math.max(1, r.qa.frames);
    const id = window.setInterval(() => { playerFrame = (playerFrame + 1) % n; }, Math.max(40, r.qa.frameMs));
    return () => window.clearInterval(id);
  });

  $effect(() => {
    const img = stripImg; const cv = canvasEl; const r = result; const fr = playerFrame; const on = onion;
    if (!img || !cv || !r) return;
    const ctx = cv.getContext('2d'); if (!ctx) return;
    ctx.imageSmoothingEnabled = false;
    ctx.clearRect(0, 0, 256, 256);
    const n = Math.max(1, r.qa.frames);
    if (on && n > 1) {
      ctx.globalAlpha = 0.28;
      ctx.drawImage(img, ((fr - 1 + n) % n) * FRAME_STRIDE, 0, FRAME_SIZE, FRAME_SIZE, 0, 0, 256, 256);
      ctx.globalAlpha = 1;
    }
    ctx.drawImage(img, (fr % n) * FRAME_STRIDE, 0, FRAME_SIZE, FRAME_SIZE, 0, 0, 256, 256);
  });
</script>

<svelte:window onkeydown={handleGenerateShortcut} />

<div class="studio">
  <header class="page-head">
    <div>
      <h1>{t('create.title')}</h1>
      <p>{mode === 'packs' ? t('pack.subtitle') : t('create.subtitle')}</p>
    </div>
    <div class="head-tools">
      <div class="seg mode-seg" role="group" aria-label={t('create.mode.label')}>
        <button class={`seg-btn${mode === 'sprite' ? ' on' : ''}`} onclick={() => (mode = 'sprite')} aria-pressed={mode === 'sprite'}>{t('create.mode.sprite')}</button>
        <button class={`seg-btn${mode === 'packs' ? ' on' : ''}`} onclick={() => (mode = 'packs')} aria-pressed={mode === 'packs'}>{t('create.mode.packs')}</button>
      </div>
      {#if mode === 'sprite' && currentStep > 1}
        <button class="ghost" onclick={resetFlow} disabled={acting || saving}>{t('create.restart')}</button>
      {/if}
    </div>
  </header>

  <div class="sprite-flow" hidden={mode !== 'sprite'}>
  {#if error}<div class="alert" role="alert">{error}</div>{/if}
  {#if cancelled}<div class="alert quiet">{t('create.cancelled')}</div>{/if}

  <section class={`step${step1Locked ? ' locked' : ''}`}>
    <div class="step-label"><span class="idx">01</span><span>{t('create.step.describe')}</span></div>
    <div class="selectors">
      <div class="sel">
        <span class="seg-label">{t('create.type.label')}</span>
        <div class="seg" role="group" aria-label={t('create.type.label')}>
          {#each objectTypes as o (o)}
            <button class={`seg-btn${objectType === o ? ' on' : ''}`} onclick={() => setObjectType(o)} aria-pressed={objectType === o} disabled={step1Locked}>{typeLabel(o)}</button>
          {/each}
        </div>
      </div>
      <div class="sel">
        <span class="seg-label">{t('create.view.label')}</span>
        <div class="seg" role="group" aria-label={t('create.view.label')}>
          {#each viewTypes as v (v)}
            <button class={`seg-btn${view === v ? ' on' : ''}`} onclick={() => setView(v)} aria-pressed={view === v} disabled={step1Locked}>{viewLabel(v)}</button>
          {/each}
        </div>
      </div>
      <button class="dice-btn" onclick={randomPrompt} disabled={step1Locked} aria-label={t('create.randomPrompt')} title={t('create.randomPrompt')}>
        <svg viewBox="0 0 16 16" aria-hidden="true">
          <rect x="2" y="2" width="12" height="12" rx="2.5" fill="none" stroke="currentColor" stroke-width="1.5" />
          <circle cx="5.5" cy="5.5" r="1" fill="currentColor" />
          <circle cx="10.5" cy="5.5" r="1" fill="currentColor" />
          <circle cx="8" cy="8" r="1" fill="currentColor" />
          <circle cx="5.5" cy="10.5" r="1" fill="currentColor" />
          <circle cx="10.5" cy="10.5" r="1" fill="currentColor" />
        </svg>
      </button>
    </div>
    <div class="prompt-card">
      <textarea
        bind:this={promptEl}
        rows="2"
        bind:value={prompt}
        placeholder={t('create.promptPlaceholder')}
        disabled={step1Locked}
        aria-label={t('create.step.describe')}
      ></textarea>
      <div class="prompt-foot">
        <span class="hint">{t('create.promptHint')}</span>
        <button class="primary generate-btn" onclick={handleGenerate} disabled={step1Locked || !prompt.trim()} aria-keyshortcuts="Meta+Enter Control+Enter" title={generateShortcut}>
          <span>{generating ? t('create.generating') : t('create.generate')}</span>
          {#if !generating}
            <kbd class="btn-kbd" aria-hidden="true">
              <span class="mod">{isMac ? '⌘' : 'Ctrl'}</span><span class="key">↵</span>
            </kbd>
          {/if}
        </button>
      </div>
    </div>
  </section>

  <section class={`step${step2Locked ? ' locked' : ''}`}>
    <div class="step-label"><span class="idx">02</span><span>{t('create.step.choose')}</span></div>
    {#if generating}
      <div class="progress" role="status">
        <div class="bar"><i style={`width:${genPercent}%`}></i></div>
        <span class="pct">{genStage || t('create.stage.working')} {genPercent}%</span>
      </div>
      <div class="cands">
        {#each skeletons as i (i)}<div class="cand skeleton" aria-hidden="true"></div>{/each}
      </div>
    {:else if candidates.length > 0}
      <div class="cands" bind:this={candListEl}>
        {#each candidates as c (c.id)}
          <button
            class={`cand${selectedId === c.id ? ' on' : ''}`}
            onclick={() => handleSelect(c)}
            disabled={step2Locked}
            title={selectedId === c.id ? t('create.candDeselect') : typeLabel(objectType)}
            aria-label={selectedId === c.id ? t('create.candDeselect') : typeLabel(objectType)}
            aria-pressed={selectedId === c.id}
          >
            <img src={c.src} alt={typeLabel(objectType)} />
            {#if selectedId === c.id}
              <span class="pick" aria-hidden="true"><svg viewBox="0 0 12 12"><path d="M2.2 6.3 4.8 8.9 9.8 3.4" /></svg></span>
            {/if}
          </button>
        {/each}
      </div>
    {:else}
      <div class="empty-line">{t('create.candidatesEmpty')}</div>
    {/if}
  </section>

  <section class="step">
    <div class="step-label"><span class="idx">03</span><span>{t('create.step.motion')}</span></div>
    {#if selected}
      {#if result}
        <div class="action-card">
          <div class="result">
            <div class="preview">
              <div class="stage"><canvas bind:this={canvasEl} width="256" height="256"></canvas></div>
              <div class="pcontrols">
                <button class="icon" onclick={() => step(-1)} aria-label={t('preview.prev')} title={t('preview.prev')}>‹</button>
                <button class="icon wide" onclick={() => (playing = !playing)}>{playing ? t('preview.pause') : t('preview.play')}</button>
                <button class="icon" onclick={() => step(1)} aria-label={t('preview.next')} title={t('preview.next')}>›</button>
                <label class="onion"><input type="checkbox" bind:checked={onion} /><span>{t('preview.onion')}</span></label>
              </div>
            </div>
            <div class="meta">
              <div class="title">{resultTitle(result)}</div>
              <div class="stats mono">{t('result.meta', {
                frames: result.qa.frames,
                duration: result.qa.durationMs,
                frameMs: result.qa.frameMs,
                unique: result.qa.uniqueFrames,
              })}</div>
              {#if result.custom}<div class="note">{t('result.customNote')}</div>{/if}
              <div class="decision">
                <button class="ghost reject-btn" onclick={handleReject} disabled={saving}>{t('create.reject')}</button>
                <button class="primary accept-btn" bind:this={acceptBtnEl} onclick={handleAccept} disabled={saving}>
                  {saving ? t('create.stage.saving') : t('create.accept')}
                </button>
              </div>
            </div>
          </div>
        </div>
      {:else}
        {#if accepted}
          <div class="accepted-note" role="status">
            <span>{t('create.accepted')}</span>
            {#if onOpenLibrary}
              <button class="link" onclick={onOpenLibrary}>{t('create.openLibrary')}</button>
            {/if}
          </div>
        {/if}
        <div class="action-card">
          {#if objectType === 'character'}
            <div class="suggest-block">
              <div class="suggest-head">
                <span>{t('create.suggest.title')}</span>
                {#if planning}
                  <span class="suggest-status">{planStage || t('create.suggest.planning')}{#if planPercent > 0} {planPercent}%{/if}</span>
                {:else if planSource && motionSuggestions.length > 0}
                  <span class="suggest-status">{planSource === 'llm' ? t('create.suggest.llm') : t('create.suggest.rules')}</span>
                {/if}
              </div>
              {#if planning}
                <div class="actions" aria-live="polite">
                  {#each [1, 2, 3, 4] as _}<span class="chip skeleton-chip"></span>{/each}
                </div>
              {:else if motionSuggestions.length > 0}
                <div class="actions">
                  {#each motionSuggestions as plan (plan.id)}
                    <button class={`chip${selectedPlan?.id === plan.id ? ' on' : ''}`} onclick={() => selectPlan(plan)} aria-pressed={selectedPlan?.id === plan.id} disabled={acting} title={plan.description}>{plan.label}</button>
                  {/each}
                </div>
              {:else if planError}
                <p class="plan-error">{planError}</p>
              {:else}
                <p class="auto-note">{t('create.suggest.empty')}</p>
              {/if}
              {#if selectedPlan && !usingCustomInput}
                <p class="auto-note">{selectedPlan.description}</p>
              {/if}
            </div>
            <div class="custom-motion">
              <label for="custom-motion-input">{t('create.custom.title')}</label>
              <input id="custom-motion-input" type="text" bind:value={customMotion} oninput={onCustomMotionInput} placeholder={t('create.custom.placeholder')} disabled={acting} />
            </div>
            <div class="base-motions">
              <span class="base-label">{t('create.base.title')}</span>
              <div class="actions">
                {#each motionOptions as m (m)}
                  <button class={`chip${!usingPlan && motion === m ? ' on' : ''}`} onclick={() => setMotion(m)} aria-pressed={!usingPlan && motion === m} disabled={acting}>{motionLabel(m)}</button>
                {/each}
              </div>
              {#if !usingPlan && motionNote(motion)}
                <p class="auto-note">{motionNote(motion)}</p>
              {/if}
            </div>
            <div class="copyanim-trial">
              <span class="base-label">{t('create.copyanim.title')}</span>
              <div class="actions copyanim-row">
                <select bind:value={copyAnimAction} disabled={acting} aria-label={t('create.copyanim.action')}>
                  {#each COPYANIM_ACTIONS as a (a)}<option value={a}>{actionName(a)}</option>{/each}
                </select>
                {#if view === 'side'}
                  <select bind:value={copyAnimFacing} disabled={acting} aria-label={t('create.opt.facing')}>
                    <option value="left">{t('create.opt.facing.left')}</option>
                    <option value="right">{t('create.opt.facing.right')}</option>
                  </select>
                {/if}
                <button class="chip" onclick={handleCopyAnim} disabled={acting}>{t('create.copyanim.generate')}</button>
              </div>
              <p class="auto-note">{t('create.copyanim.hint')}</p>
            </div>
          {:else}
            <div class="actions">
              {#each motionOptions as m (m)}
                <button class={`chip${motion === m ? ' on' : ''}`} onclick={() => setMotion(m)} aria-pressed={motion === m} disabled={acting}>{motionLabel(m)}</button>
              {/each}
            </div>
            {#if motionNote(motion)}
              <p class="auto-note">{motionNote(motion)}</p>
            {/if}
          {/if}
          <div class="custom">
            {#if hasAdvanced}
              <button class="link adv-toggle" onclick={() => (advOpen = !advOpen)} aria-expanded={advOpen} disabled={acting}>
                {advOpen ? t('create.advHide') : t('create.advShow')}
              </button>
            {/if}
            <button class="primary generate-btn" bind:this={animateBtnEl} onclick={handleAnimate} disabled={acting} aria-keyshortcuts="Meta+Enter Control+Enter" title={generateShortcut}>
              <span>{acting ? t('create.generating') : (usingCustomInput ? t('create.generateCustom') : ((!usingPlan && motion === 'static') ? t('create.buildStatic') : t('create.generateMotion')))}</span>
              {#if !acting}
                <kbd class="btn-kbd" aria-hidden="true">
                  <span class="mod">{isMac ? '⌘' : 'Ctrl'}</span><span class="key">↵</span>
                </kbd>
              {/if}
            </button>
          </div>
          {#if advOpen && hasAdvanced}
            <div class="advanced">
              {#if !usingPlan}
                {#if motion === 'walk'}
                <label><span>{t('create.opt.frames')}</span>
                  <select bind:value={walkFrames} disabled={acting}><option value={4}>4</option><option value={6}>6</option><option value={8}>8</option></select>
                </label>
                <label><span>{t('create.opt.facing')}</span>
                  <select bind:value={facing} disabled={acting}><option value="right">{t('create.opt.facing.right')}</option><option value="left">{t('create.opt.facing.left')}</option></select>
                </label>
                <label><span>{t('create.opt.kind')}</span>
                  <select bind:value={kind} disabled={acting}>
                    <option value="auto">{t('create.opt.kind.auto')}</option>
                    <option value="biped">{t('create.opt.kind.biped')}</option>
                    <option value="quadruped">{t('create.opt.kind.quadruped')}</option>
                  </select>
                </label>
                <label><span>{t('create.opt.method')}</span>
                  <select bind:value={method} disabled={acting}>
                    <option value="shear">{t('create.opt.method.shear')}</option>
                    <option value="redraw">{t('create.opt.method.redraw')}</option>
                  </select>
                </label>
              {:else if motion === 'hop'}
                <label><span>{t('create.opt.frames')}</span>
                  <select bind:value={hopFrames} disabled={acting}><option value={4}>4</option><option value={6}>6</option><option value={8}>8</option></select>
                </label>
              {:else if motion === 'idle'}
                <label><span>{t('create.opt.idleMode')}</span>
                  <select bind:value={idleModeOverride} disabled={acting}>
                    <option value="auto">{t('create.opt.idleMode.auto')}</option>
                    <option value="body">{t('idle.mode.body')}</option>
                    <option value="float">{t('idle.mode.float')}</option>
                    <option value="flame">{t('idle.mode.flame')}</option>
                    <option value="liquid">{t('idle.mode.liquid')}</option>
                    <option value="sway">{t('idle.mode.sway')}</option>
                  </select>
                </label>
                <label><span>{t('create.opt.frames')}</span>
                  <select bind:value={idleFrames} disabled={acting}><option value={2}>2</option><option value={3}>3</option><option value={4}>4</option></select>
                </label>
              {:else if motion === 'hurt'}
                <label><span>{t('create.opt.expression')}</span>
                  <select bind:value={hurtExpression} disabled={acting}>
                    <option value="">{t('create.opt.expression.none')}</option>
                    {#each EXPRESSION_OPTIONS as ex (ex)}<option value={ex}>{exprLabel(ex)}</option>{/each}
                  </select>
                </label>
                <label><span>{t('create.opt.facing')}</span>
                  <select bind:value={facing} disabled={acting}><option value="right">{t('create.opt.facing.right')}</option><option value="left">{t('create.opt.facing.left')}</option></select>
                </label>
                {/if}
              {/if}
              <label><input type="checkbox" bind:checked={paletteLock} disabled={acting} /><span>{t('create.opt.paletteLock')}</span></label>
            </div>
          {/if}
        </div>
        {#if acting}
          <div class="progress" role="status">
            <div class="bar"><i style={`width:${percent}%`}></i></div>
            <span class="pct">{stage || t('create.stage.working')} {percent}%</span>
          </div>
        {/if}
      {/if}
    {:else}
      <div class="empty-line">{t('create.motionEmpty')}</div>
    {/if}
  </section>
  </div>

  <div class="packs-flow" hidden={mode !== 'packs'}>
    <PacksView active={active && mode === 'packs'} {onExported} {onOpenLibrary} />
  </div>
</div>

<style>
  .head-tools { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; justify-content: flex-end; }
  .mode-seg { border: 1px solid var(--line); }
  .sprite-flow, .packs-flow { display: flex; flex-direction: column; gap: 18px; }
  .sprite-flow[hidden], .packs-flow[hidden] { display: none; }
  .hint { font-weight: 400; color: var(--muted); font-size: 12px; }
  .step.locked { opacity: 0.62; }
  .step.locked .step-label { opacity: 0.9; }
  .selectors { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 18px; }
  .sel { display: flex; align-items: center; gap: 7px; }
  .seg-label { font-size: 11.5px; color: var(--muted); }
  .seg { display: inline-flex; background: var(--panel); border-radius: 9px; padding: 2px; gap: 2px; }
  .seg-btn { border: 0; background: transparent; height: 28px; padding: 0 11px; border-radius: 7px; font-size: 12px; color: var(--muted); }
  .seg-btn:hover:not(:disabled) { color: var(--ink); }
  .seg-btn.on { background: var(--surface); color: var(--ink); font-weight: 650; box-shadow: 0 1px 2px rgba(20, 30, 15, 0.08); }
  .seg-btn:disabled { opacity: 0.55; }
  .dice-btn {
    margin-left: auto;
    width: 32px;
    height: 32px;
    display: grid;
    place-items: center;
    border: 1px solid var(--line);
    background: var(--surface);
    border-radius: 9px;
    color: var(--muted);
    transition: background 0.14s ease, border-color 0.14s ease, color 0.14s ease;
  }
  .dice-btn:hover:not(:disabled) { background: var(--panel); border-color: var(--line-strong); color: var(--ink); }
  .dice-btn:disabled { opacity: 0.45; }
  .dice-btn svg { width: 16px; height: 16px; display: block; }

  .prompt-card {
    background: var(--surface);
    border: 1px solid var(--line);
    border-radius: 14px;
    padding: 11px 12px 10px 14px;
    display: flex;
    flex-direction: column;
    align-items: stretch;
    gap: 8px;
    transition: border-color 0.14s ease, box-shadow 0.14s ease;
  }
  .prompt-card:focus-within { border-color: var(--line-strong); box-shadow: var(--shadow); }
  textarea {
    flex: 1;
    min-width: 0;
    resize: none;
    border: 0;
    background: transparent;
    padding: 2px 0;
    line-height: 1.5;
    font-size: 13.5px;
    outline: none;
  }
  textarea::placeholder, input::placeholder { color: var(--faint); }
  textarea:disabled, input:disabled { opacity: 0.6; }
  .prompt-foot { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
  .generate-btn { display: inline-flex; align-items: center; gap: 8px; }
  .btn-kbd {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 3px;
    font-family: ui-monospace, SFMono-Regular, Menlo, "SF Mono", monospace;
    font-size: 10px;
    font-weight: 600;
    line-height: 1;
    padding: 3px 6px;
    border-radius: 5px;
    background: rgba(23, 33, 14, 0.12);
    color: var(--accent-ink);
    opacity: 0.75;
  }
  .btn-kbd .mod, .btn-kbd .key { display: inline-block; line-height: 1; }

  .cands { display: grid; grid-template-columns: repeat(8, minmax(0, 1fr)); gap: 8px; }
  .cand {
    position: relative;
    background: var(--panel);
    border: 0;
    border-radius: 12px;
    padding: 7px;
    aspect-ratio: 1;
    display: flex;
    align-items: center;
    justify-content: center;
    transition: background 0.14s ease, box-shadow 0.14s ease, transform 0.14s ease;
  }
  .cand img { width: 100%; height: 100%; object-fit: contain; }
  .cand:hover:not(.skeleton):not(:disabled) { background: var(--panel-2); transform: translateY(-1px); }
  .cand:disabled { cursor: default; }
  .cand.on { background: var(--surface); box-shadow: 0 0 0 2px var(--accent); }
  .cand.on:hover { background: var(--surface); transform: none; }
  .pick {
    position: absolute;
    top: 4px;
    right: 4px;
    width: 18px;
    height: 18px;
    border-radius: 50%;
    background: var(--accent);
    display: flex;
    align-items: center;
    justify-content: center;
  }
  .pick svg { width: 11px; height: 11px; fill: none; stroke: var(--accent-ink); stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
  .skeleton { background: linear-gradient(90deg, var(--panel) 25%, #e8ece6 37%, var(--panel) 63%); background-size: 400% 100%; animation: shimmer 1.2s ease infinite; }

  .auto-note { margin: 0; color: var(--muted); font-size: 11.5px; line-height: 1.45; }
  .suggest-block { display: flex; flex-direction: column; gap: 7px; }
  .suggest-head { display: flex; align-items: center; gap: 8px; font-size: 11.5px; color: var(--ink); font-weight: 650; }
  .suggest-status { font-weight: 400; color: var(--muted); font-size: 11px; }
  .skeleton-chip { width: 68px; height: 30px; border-color: transparent; pointer-events: none; background: linear-gradient(90deg, var(--panel) 25%, var(--panel-2) 50%, var(--panel) 75%); background-size: 200% 100%; animation: shimmer 1.2s infinite linear; }
  @keyframes shimmer { to { background-position: -200% 0; } }
  .plan-error { margin: 0; color: #b4523a; font-size: 11.5px; }
  .custom-motion { display: flex; flex-direction: column; gap: 5px; padding-top: 2px; }
  .custom-motion label, .base-label { font-size: 11.5px; color: var(--muted); }
  .custom-motion input { height: 34px; border: 1px solid var(--line); border-radius: 9px; background: var(--surface); padding: 0 10px; font: inherit; font-size: 12px; color: var(--ink); outline: none; }
  .custom-motion input:focus { border-color: var(--line-strong); box-shadow: var(--shadow); }
  .custom-motion input::placeholder { color: var(--muted); opacity: 0.8; }
  .base-motions { display: flex; flex-direction: column; gap: 7px; border-top: 1px solid var(--line); padding-top: 10px; }
  .copyanim-trial { display: flex; flex-direction: column; gap: 6px; border-top: 1px dashed var(--line); padding-top: 10px; }
  .copyanim-row { align-items: center; }
  .copyanim-row select { height: 30px; border: 1px solid var(--line); border-radius: 8px; background: var(--surface); padding: 0 8px; font: inherit; font-size: 11.5px; color: var(--ink); }
  .copyanim-row .chip { height: 30px; }
  .adv-toggle { align-self: center; }
  .action-card {
    background: var(--surface);
    border: 1px solid var(--line);
    border-radius: 14px;
    padding: 12px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  .actions { display: flex; flex-wrap: wrap; gap: 6px; }
  .chip {
    border: 0;
    background: var(--panel);
    color: var(--ink-2);
    border-radius: 999px;
    height: 30px;
    padding: 0 13px;
    font-size: 12.5px;
    transition: background 0.14s ease, color 0.14s ease;
  }
  .chip:hover { background: var(--panel-2); color: var(--ink); }
  .chip.on { background: var(--accent-soft); color: var(--ink); font-weight: 650; box-shadow: inset 0 0 0 1px #bfe36f; }
  .chip.on:hover { background: #e6f3cb; color: var(--ink); }
  .custom { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
  .custom .generate-btn { margin-left: auto; }
  .advanced { display: flex; flex-wrap: wrap; gap: 8px 14px; border-top: 1px solid var(--line); padding-top: 10px; }
  .advanced label { display: flex; align-items: center; gap: 6px; font-size: 11.5px; color: var(--muted); }
  .advanced select {
    height: 28px;
    border: 1px solid var(--line);
    border-radius: 7px;
    background: var(--surface);
    color: var(--ink-2);
    font-size: 11.5px;
    padding: 0 6px;
  }
  input::placeholder { color: var(--faint); }
  input:disabled { opacity: 0.6; }

  .progress { display: flex; align-items: center; gap: 10px; font-size: 12px; color: var(--muted); padding: 2px 2px 0; }
  .bar { flex: 1; height: 4px; background: var(--panel); border-radius: 99px; overflow: hidden; }
  .bar i { display: block; height: 100%; background: var(--accent); border-radius: 99px; transition: width 0.2s ease; }
  .pct { font-variant-numeric: tabular-nums; }

  .result { display: grid; grid-template-columns: 256px minmax(0, 1fr); gap: 22px; align-items: start; }
  .stage {
    width: 256px;
    height: 256px;
    border-radius: 16px;
    overflow: hidden;
    background: repeating-conic-gradient(#eef0ed 0% 25%, #dfe4de 0% 50%) 50% / 24px 24px;
    box-shadow: inset 0 0 0 1px var(--line);
  }
  canvas { width: 256px; height: 256px; display: block; image-rendering: pixelated; }
  .pcontrols { display: flex; align-items: center; gap: 5px; margin-top: 9px; font-size: 12px; }
  .icon {
    border: 1px solid var(--line);
    background: var(--surface);
    border-radius: 8px;
    height: 30px;
    min-width: 30px;
    padding: 0 8px;
    font-size: 13px;
    color: var(--ink-2);
    transition: background 0.14s ease, border-color 0.14s ease;
  }
  .icon:hover { background: var(--panel); border-color: var(--line-strong); }
  .icon.wide { padding: 0 11px; font-size: 12px; }
  .onion { display: inline-flex; align-items: center; gap: 5px; color: var(--muted); font-size: 12px; margin-left: 5px; cursor: pointer; }
  .onion input { flex: 0 0 auto; width: 14px; height: 14px; margin: 0; padding: 0; accent-color: var(--accent-text); }

  .meta { display: flex; flex-direction: column; gap: 10px; padding-top: 4px; min-width: 0; }
  .title { font-size: 15px; font-weight: 650; }
  .stats { color: var(--muted); font-size: 11px; line-height: 1.5; }
  .note { font-size: 12px; color: var(--muted); }
  .decision { display: flex; align-items: center; justify-content: flex-end; gap: 8px; margin-top: auto; padding-top: 8px; }
  .decision .ghost { height: 36px; padding: 0 14px; border-radius: 10px; font-size: 13px; font-weight: 550; }
  .accept-btn { min-width: 88px; }
  .accepted-note {
    display: flex;
    align-items: center;
    gap: 10px;
    background: var(--accent-soft);
    border-radius: 10px;
    padding: 8px 12px;
    font-size: 12px;
    color: var(--ink-2);
  }

  @keyframes shimmer { 0% { background-position: 100% 0; } 100% { background-position: 0 0; } }
  @media (prefers-reduced-motion: reduce) { .skeleton { animation: none; } }
  @media (max-width: 760px) {
    .cands { grid-template-columns: repeat(4, minmax(0, 1fr)); }
    .result { grid-template-columns: minmax(0, 1fr); }
  }
</style>
