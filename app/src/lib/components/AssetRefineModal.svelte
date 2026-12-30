<script lang="ts">
  import { engine } from '../engine';
  import { errorText, stageLabel, t } from '../i18n.svelte';
  import { storage } from '../storage';
  import type { Candidate, EngineEvent, ObjectRecord } from '../types';

  type ViewType = 'front' | 'side' | 'back';
  type ObjectCategory = 'character' | 'item' | 'scene';

  let {
    object,
    onClose,
    onChanged,
  }: {
    object: ObjectRecord;
    onClose: () => void;
    onChanged: (rows: ObjectRecord[]) => void;
  } = $props();

  let basePrompt = $state('');
  let view = $state<ViewType>('front');
  let candidates = $state<Candidate[]>([]);
  let selectedIndex = $state(0);
  let generating = $state(false);
  let applying = $state(false);
  let stage = $state('');
  let percent = $state(0);
  let error = $state('');
  let applyError = $state('');
  let jobSeq = 0;
  let initId = '';

  $effect(() => {
    if (initId === object.id) return;
    initId = object.id;
    basePrompt = stripViewSuffix(object.prompt) || object.name;
    view = viewFromObject(object);
    candidates = [];
    selectedIndex = 0;
    error = '';
    applyError = '';
  });

  const category = $derived<ObjectCategory>(categoryFromObject(object));
  const busy = $derived(generating || applying);

  function stripViewSuffix(text: string): string {
    return text
      .trim()
      .replace(/\s*,?\s*(front|side|back)\s+view\b/gi, '')
      .replace(/\s{2,}/g, ' ')
      .replace(/\s*,\s*,+/g, ',')
      .replace(/^[,\s]+|[,\s]+$/g, '');
  }

  function captionText(): string {
    const base = stripViewSuffix(basePrompt);
    return base ? `${base}, ${view} view` : '';
  }

  function viewFromObject(obj: ObjectRecord): ViewType {
    if (obj.view === 'front' || obj.view === 'side' || obj.view === 'back') return obj.view;
    const m = obj.prompt.match(/\b(front|side|back)\s+view\b/i);
    const v = m?.[1]?.toLowerCase();
    return v === 'front' || v === 'back' ? v : 'side';
  }

  function categoryFromObject(obj: ObjectRecord): ObjectCategory {
    if (obj.category === 'character' || obj.category === 'item' || obj.category === 'scene') {
      return obj.category;
    }
    const p = stripViewSuffix(obj.prompt).toLowerCase();
    if (/\b(cottage|forest|clearing|cave|beach|castle|tower|bridge|village|house|harbor|dungeon|town|ruins|shrine)\b/.test(p)) {
      return 'scene';
    }
    if (/\b(potion|bottle|chest|sword|shield|key|crystal|book|lantern|compass|crown|berries|flower|gem|staff|bow|ring|helmet|armor|bag|crate|barrel|rock|stone|bone|table|chair|fence|sign|scroll|statue|tool|hammer|axe|pie|stew)\b/.test(p)) {
      return 'item';
    }
    return 'character';
  }

  function nextJob(prefix: string): string {
    jobSeq += 1;
    return `${prefix}-${Date.now()}-${jobSeq}`;
  }

  function onEvent(ev: EngineEvent): void {
    if (ev.event !== 'job.progress') return;
    stage = ev.stage ? stageLabel(ev.stage) : t('library.refineRegenerating');
    percent = ev.percent;
  }

  async function regenerate(): Promise<void> {
    if (busy) return;
    const caption = captionText();
    if (!caption) {
      error = t('pack.promptRequired');
      return;
    }
    generating = true;
    error = '';
    applyError = '';
    candidates = [];
    selectedIndex = 0;
    stage = t('library.refineRegenerating');
    percent = 0;
    try {
      const result = await engine.generateSprites(
        { prompt: caption, n: 4, category, view, jobId: nextJob('refine') },
        onEvent,
      );
      candidates = result ?? [];
      selectedIndex = 0;
    } catch (e) {
      error = errorText(e);
    } finally {
      generating = false;
      stage = '';
      percent = 0;
    }
  }

  async function apply(): Promise<void> {
    if (busy || candidates.length === 0) return;
    const cand = candidates[Math.max(0, Math.min(selectedIndex, candidates.length - 1))];
    if (!cand) return;
    applying = true;
    applyError = '';
    try {
      const rows = await storage.updateObjectSource({
        objectId: object.id,
        prompt: captionText(),
        view,
        spriteId: cand.id,
        sourceSrc: cand.src,
      });
      onChanged(rows);
      onClose();
    } catch (e) {
      applyError = errorText(e);
    } finally {
      applying = false;
    }
  }

  function requestClose(): void {
    if (busy) return;
    onClose();
  }
</script>

<svelte:window onkeydown={(e) => { if (e.key === 'Escape' && !busy) requestClose(); }} />

<div class="overlay" role="presentation" onclick={(e) => { if (e.target === e.currentTarget) requestClose(); }}>
  <div class="modal" role="dialog" aria-modal="true" aria-label={t('library.refineTitle')}>
    <header>
      <div class="mtitle">
        <b>{t('library.refineTitle')}</b>
        <small>{object.name}</small>
      </div>
      <button class="close" onclick={requestClose} disabled={busy} aria-label={t('library.previewClose')}>×</button>
    </header>

    <p class="hint">{t('library.refineHint')}</p>

    <div class="editor">
      <div class="current">
        <span class="label">{t('library.refineCurrent')}</span>
        <div class="thumb">
          {#if object.thumbSrc}<img src={object.thumbSrc} alt={object.name} />{/if}
        </div>
        <span class="view-tag mono">{object.view || view}</span>
      </div>

      <div class="fields">
        <label class="field">
          <span class="label">{t('library.refinePrompt')}</span>
          <textarea
            rows="3"
            bind:value={basePrompt}
            disabled={busy}
            placeholder={t('create.promptPlaceholder')}
          ></textarea>
        </label>
        <div class="field-row">
          <span class="label">{t('library.refineView')}</span>
          <div class="seg" role="group" aria-label={t('library.refineView')}>
            {#each ['front', 'side', 'back'] as v (v)}
              <button
                class={`seg-btn${view === v ? ' on' : ''}`}
                onclick={() => (view = v as ViewType)}
                aria-pressed={view === v}
                disabled={busy}
              >{v}</button>
            {/each}
          </div>
        </div>
      </div>
    </div>

    <div class="regen-row">
      <button class="ghost" onclick={() => void regenerate()} disabled={busy || !basePrompt.trim()}>
        {generating ? t('library.refineRegenerating') : t('library.refineRegenerate')}
      </button>
      {#if generating}
        <div class="progress" role="status">
          <div class="bar"><i style={`width:${percent}%`}></i></div>
          <span class="pct">{stage || t('library.refineRegenerating')} {percent}%</span>
        </div>
      {/if}
    </div>

    {#if error}
      <div class="alert" role="alert">{error}</div>
    {/if}
    {#if applyError}
      <div class="alert" role="alert">{applyError}</div>
    {/if}

    <div class="candidates">
      <span class="label">{t('library.refineCandidates')}</span>
      {#if candidates.length > 0}
        <div class="cand-grid">
          {#each candidates as cand, i (cand.id)}
            <button
              class={`cand${selectedIndex === i ? ' on' : ''}`}
              onclick={() => (selectedIndex = i)}
              disabled={applying}
              aria-pressed={selectedIndex === i}
              aria-label={`${object.name} ${i + 1}`}
            >
              <img src={cand.src} alt={`${object.name} ${i + 1}`} />
              {#if selectedIndex === i}
                <span class="pick" aria-hidden="true">
                  <svg viewBox="0 0 12 12"><path d="M2.2 6.3 4.8 8.9 9.8 3.4" /></svg>
                </span>
              {/if}
            </button>
          {/each}
        </div>
      {:else if generating}
        <div class="cand-grid">
          {#each [1, 2, 3, 4] as _}
            <div class="cand skeleton" aria-hidden="true"></div>
          {/each}
        </div>
      {:else}
        <div class="empty-line">{t('library.refineEmpty')}</div>
      {/if}
    </div>

    <div class="modal-actions">
      <button class="ghost" onclick={requestClose} disabled={busy}>{t('library.refineCancel')}</button>
      <button class="primary" onclick={() => void apply()} disabled={busy || candidates.length === 0}>
        {applying ? t('pack.saving') : t('library.refineApply')}
      </button>
    </div>
  </div>
</div>

<style>
  .overlay {
    position: fixed;
    inset: 0;
    z-index: 140;
    background: rgba(18, 24, 17, 0.34);
    backdrop-filter: blur(2px);
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 16px;
  }
  .modal {
    width: min(620px, calc(100vw - 32px));
    max-height: calc(100vh - 32px);
    overflow: auto;
    background: var(--surface);
    border-radius: 18px;
    box-shadow: 0 20px 60px rgba(15, 22, 14, 0.24);
    padding: 16px;
    display: flex;
    flex-direction: column;
    gap: 12px;
  }
  header { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; }
  .mtitle { min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  .mtitle b { font-size: 15px; font-weight: 700; }
  .mtitle small { color: var(--muted); font-size: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .close {
    flex: 0 0 auto;
    width: 30px;
    height: 30px;
    border-radius: 50%;
    border: 1px solid var(--line);
    background: var(--surface);
    color: var(--muted);
    font-size: 18px;
    line-height: 1;
    display: flex;
    align-items: center;
    justify-content: center;
  }
  .close:hover:not(:disabled) { background: var(--panel); color: var(--ink); border-color: var(--line-strong); }
  .hint { margin: 0; color: var(--muted); font-size: 12px; line-height: 1.5; }
  .label { font-size: 11px; color: var(--muted); font-weight: 550; }
  .editor { display: grid; grid-template-columns: 104px minmax(0, 1fr); gap: 12px; align-items: start; }
  .current { display: flex; flex-direction: column; align-items: flex-start; gap: 5px; }
  .thumb {
    width: 88px;
    height: 88px;
    border-radius: 12px;
    background: var(--panel);
    display: flex;
    align-items: center;
    justify-content: center;
    overflow: hidden;
  }
  .thumb img { width: 72px; height: 72px; object-fit: contain; }
  .view-tag { font-size: 10px; color: var(--muted); background: var(--panel); border-radius: 5px; padding: 1px 6px; }
  .fields { display: flex; flex-direction: column; gap: 8px; min-width: 0; }
  .field { display: flex; flex-direction: column; gap: 4px; }
  textarea {
    width: 100%;
    resize: vertical;
    border: 1px solid var(--line);
    border-radius: 9px;
    background: var(--panel);
    padding: 7px 9px;
    font-size: 12.5px;
    line-height: 1.5;
    outline: none;
  }
  textarea:focus { border-color: var(--line-strong); box-shadow: var(--shadow); background: var(--surface); }
  .field-row { display: flex; align-items: center; gap: 8px; }
  .seg { display: inline-flex; background: var(--panel); border-radius: 9px; padding: 2px; gap: 2px; border: 1px solid var(--line); }
  .seg-btn { border: 0; background: transparent; height: 26px; padding: 0 11px; border-radius: 7px; font-size: 11.5px; color: var(--muted); }
  .seg-btn:hover:not(:disabled) { color: var(--ink); }
  .seg-btn.on { background: var(--surface); color: var(--ink); font-weight: 650; box-shadow: 0 1px 2px rgba(20, 30, 15, 0.08); }
  .seg-btn:disabled { opacity: 0.55; }
  .regen-row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
  .progress { display: flex; align-items: center; gap: 8px; font-size: 11.5px; color: var(--muted); flex: 1; min-width: 160px; }
  .bar { flex: 1; height: 4px; background: var(--panel); border-radius: 99px; overflow: hidden; }
  .bar i { display: block; height: 100%; background: var(--accent); border-radius: 99px; transition: width 0.2s ease; }
  .pct { font-variant-numeric: tabular-nums; }
  .candidates { display: flex; flex-direction: column; gap: 6px; }
  .cand-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; }
  .cand {
    position: relative;
    background: var(--panel);
    border: 0;
    border-radius: 11px;
    padding: 6px;
    aspect-ratio: 1;
    display: flex;
    align-items: center;
    justify-content: center;
    transition: background 0.14s ease, box-shadow 0.14s ease;
  }
  .cand img { width: 100%; height: 100%; object-fit: contain; }
  .cand:hover:not(.skeleton):not(:disabled) { background: var(--panel-2); }
  .cand.on { background: var(--surface); box-shadow: 0 0 0 2px var(--accent); }
  .pick {
    position: absolute;
    top: 4px;
    right: 4px;
    width: 17px;
    height: 17px;
    border-radius: 50%;
    background: var(--accent);
    display: flex;
    align-items: center;
    justify-content: center;
  }
  .pick svg { width: 10px; height: 10px; fill: none; stroke: var(--accent-ink); stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
  .skeleton { background: linear-gradient(90deg, var(--panel) 25%, #e8ece6 37%, var(--panel) 63%); background-size: 400% 100%; animation: shimmer 1.2s ease infinite; }
  @keyframes shimmer { 0% { background-position: 100% 0; } 100% { background-position: 0 0; } }
  .modal-actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 2px; }
  .modal-actions .ghost, .modal-actions .primary { height: 32px; padding: 0 13px; border-radius: 9px; font-size: 12.5px; }
  @media (prefers-reduced-motion: reduce) { .skeleton { animation: none; } }
  @media (max-width: 560px) {
    .editor { grid-template-columns: minmax(0, 1fr); }
    .current { flex-direction: row; align-items: center; }
  }
</style>
