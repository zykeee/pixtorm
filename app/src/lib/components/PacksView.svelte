<script lang="ts">
  import { tick } from 'svelte';
  import { engine } from '../engine';
  import { errorText, packTypeLabel, stageLabel, t } from '../i18n.svelte';
  import { WORLD_PRESETS } from '../promptPresets';
  import { storage } from '../storage';
  import type {
    Candidate,
    EngineEvent,
    PackAssetGeneration,
    PackAssetPlan,
    PackPlanResponse,
    PackType,
  } from '../types';
  import { PACK_TYPES } from '../types';

  type AssetStatus = 'queued' | 'generating' | 'done' | 'error';

  interface AssetState {
    id: string;
    name: string;
    type: PackType;
    category: string;
    prompt: string;
    view: 'front' | 'side' | 'back';
    status: AssetStatus;
    error: string;
    candidates: Candidate[];
    selectedIndex: number;
    included: boolean;
    regenerating: boolean;
    regenError: string;
  }

  let {
    active = true,
    onExported,
    onOpenLibrary,
  }: {
    active?: boolean;
    onExported?: () => void;
    onOpenLibrary?: () => void;
  } = $props();

  const isMac = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);

  let world = $state('');
  let worldEl = $state<HTMLTextAreaElement | null>(null);
  let plan = $state<PackPlanResponse | null>(null);
  let planning = $state(false);
  let planStage = $state('');
  let planPercent = $state(0);
  let planError = $state('');

  let assets = $state<AssetState[]>([]);
  let generating = $state(false);
  let genStage = $state('');
  let genPercent = $state(0);
  let genError = $state('');

  let regenActive = $state(false);
  let regenStage = $state('');
  let regenPercent = $state(0);

  let saving = $state(false);
  let saveError = $state('');
  let saved = $state<{ packId: string; name: string; count: number } | null>(null);

  let planSeq = 0;
  let jobSeq = 0;

  const currentStep = $derived(saved ? 0 : assets.length > 0 || generating ? 3 : plan ? 2 : 1);
  const busy = $derived(planning || generating || regenActive || saving);
  const worldLocked = $derived(currentStep > 1 || busy);
  const selectedCount = $derived(
    assets.filter((a) => a.included && a.candidates.length > 0).length,
  );
  const failedCount = $derived(assets.filter((a) => a.status === 'error').length);
  const grouped = $derived.by(() =>
    PACK_TYPES.map((type) => ({ type, items: assets.filter((a) => a.type === type) })).filter(
      (group) => group.items.length > 0,
    ),
  );

  function nextJob(prefix: string): string {
    jobSeq += 1;
    return `${prefix}-${Date.now()}-${jobSeq}`;
  }

  function stripViewSuffix(text: string): string {
    return text
      .trim()
      .replace(/\s*,?\s*(front|side|back)\s+view\b/gi, '')
      .replace(/\s{2,}/g, ' ')
      .replace(/\s*,\s*,+/g, ',')
      .replace(/^[,\s]+|[,\s]+$/g, '');
  }

  function randomWorld(): void {
    if (worldLocked) return;
    const current = world.trim();
    const fresh = WORLD_PRESETS.filter((p) => p !== current);
    const choices = fresh.length > 0 ? fresh : WORLD_PRESETS;
    const pick = choices[Math.floor(Math.random() * choices.length)];
    if (!pick) return;
    world = pick;
    void tick().then(() => {
      worldEl?.focus();
      worldEl?.setSelectionRange(world.length, world.length);
    });
  }

  function withView(text: string, view: string): string {
    const base = stripViewSuffix(text);
    return base ? `${base}, ${view} view` : '';
  }

  function statusLabel(status: AssetStatus): string {
    if (status === 'queued') return t('pack.status.queued');
    if (status === 'generating') return t('pack.status.generating');
    if (status === 'error') return t('pack.status.error');
    return t('pack.status.done');
  }

  function onPlanEvent(ev: EngineEvent): void {
    if (ev.event !== 'job.progress') return;
    planStage = ev.stage ? stageLabel(ev.stage) : t('pack.planning');
    planPercent = ev.percent;
  }

  async function planPack(): Promise<void> {
    if (busy || !world.trim()) return;
    planning = true;
    planError = '';
    planStage = '';
    planPercent = 0;
    saved = null;
    saveError = '';
    const seq = ++planSeq;
    try {
      const res = await engine.planPack(
        { world: world.trim(), jobId: nextJob('pack-plan') },
        onPlanEvent,
      );
      if (seq !== planSeq) return;
      plan = res;
      assets = [];
      genError = '';
    } catch (e) {
      if (seq !== planSeq) return;
      planError = errorText(e);
    } finally {
      if (seq === planSeq) {
        planning = false;
        planStage = '';
        planPercent = 0;
      }
    }
  }

  function replan(): void {
    if (busy) return;
    plan = null;
    assets = [];
    genError = '';
    void planPack();
  }

  function backToWorld(): void {
    if (busy) return;
    plan = null;
    assets = [];
    genError = '';
    genPercent = 0;
    genStage = '';
  }

  function toEngineAssets(targets: AssetState[]) {
    return targets.map((a) => ({
      id: a.id,
      prompt: withView(a.prompt, a.view),
      category: a.category,
      view: a.view,
    }));
  }

  function applyResults(results: PackAssetGeneration[]): void {
    const byId = new Map(results.map((r) => [r.id, r]));
    for (const asset of assets) {
      const res = byId.get(asset.id);
      if (!res) continue;
      if (res.status === 'done' && res.candidates.length > 0) {
        asset.candidates = res.candidates;
        asset.status = 'done';
        asset.error = '';
        if (asset.selectedIndex < 0 || asset.selectedIndex >= res.candidates.length) {
          asset.selectedIndex = 0;
        }
      } else {
        asset.status = 'error';
        asset.error = res.error || t('pack.assetError');
        if (asset.candidates.length === 0) asset.selectedIndex = 0;
      }
    }
  }

  function onGenerateEvent(ev: EngineEvent): void {
    if (ev.event !== 'job.progress') return;
    genStage = ev.stage ? stageLabel(ev.stage) : t('pack.status.generating');
    genPercent = ev.percent;
    if (!ev.asset_id || !ev.status) return;
    const asset = assets.find((a) => a.id === ev.asset_id);
    if (!asset) return;
    if (ev.status === 'queued') asset.status = 'queued';
    else if (ev.status === 'generating') asset.status = 'generating';
    else if (ev.status === 'done') asset.status = 'done';
    else if (ev.status === 'error') {
      asset.status = 'error';
      asset.error = asset.error || t('pack.assetError');
    }
  }

  function onRegenEvent(ev: EngineEvent): void {
    if (ev.event !== 'job.progress') return;
    regenStage = ev.stage ? stageLabel(ev.stage) : t('pack.status.generating');
    regenPercent = ev.percent;
  }

  async function fillAssets(targets: AssetState[]): Promise<void> {
    if (generating || regenActive || saving || targets.length === 0) return;
    const invalid = targets.filter((a) => !withView(a.prompt, a.view));
    for (const asset of invalid) {
      asset.status = 'error';
      asset.error = t('pack.promptRequired');
    }
    const runnable = targets.filter((a) => withView(a.prompt, a.view));
    if (runnable.length === 0) return;
    for (const asset of runnable) {
      asset.status = 'queued';
      asset.error = '';
    }
    generating = true;
    genError = '';
    genStage = t('pack.status.generating');
    genPercent = 0;
    try {
      const res = await engine.generatePack(
        { assets: toEngineAssets(runnable), n: 4, jobId: nextJob('pack-gen') },
        onGenerateEvent,
      );
      applyResults(res.assets ?? []);
      const returned = new Set((res.assets ?? []).map((r) => r.id));
      for (const asset of runnable) {
        if (!returned.has(asset.id)) {
          asset.status = 'error';
          asset.error = t('pack.assetError');
        }
      }
    } catch (e) {
      const msg = errorText(e);
      for (const asset of runnable) {
        if (asset.candidates.length === 0) {
          asset.status = 'error';
          asset.error = msg;
        } else {
          asset.regenError = msg;
        }
      }
      if (assets.every((a) => a.status === 'error')) genError = msg;
    } finally {
      generating = false;
      genStage = '';
      genPercent = 0;
    }
  }

  function generateAll(): void {
    if (!plan || busy) return;
    assets = plan.assets.map((a: PackAssetPlan) => ({
      id: a.id,
      name: a.name,
      type: a.type,
      category: a.category,
      prompt: a.prompt,
      view: a.view,
      status: 'queued' as AssetStatus,
      error: '',
      candidates: [],
      selectedIndex: 0,
      included: true,
      regenerating: false,
      regenError: '',
    }));
    void fillAssets([...assets]);
  }

  function retryFailed(): void {
    if (busy) return;
    const failed = assets.filter((a) => a.status === 'error');
    if (failed.length === 0) return;
    void fillAssets(failed);
  }

  async function regenerateAsset(asset: AssetState): Promise<void> {
    if (busy) return;
    if (!withView(asset.prompt, asset.view)) {
      asset.regenError = t('pack.promptRequired');
      return;
    }
    regenActive = true;
    asset.regenerating = true;
    asset.regenError = '';
    regenStage = t('pack.regenerating');
    regenPercent = 0;
    try {
      const res = await engine.generatePack(
        { assets: toEngineAssets([asset]), n: 4, jobId: nextJob('pack-regen') },
        onRegenEvent,
      );
      const found = res.assets?.find((r) => r.id === asset.id) ?? res.assets?.[0];
      if (found && found.status === 'done' && found.candidates.length > 0) {
        asset.candidates = found.candidates;
        asset.selectedIndex = 0;
        asset.status = 'done';
        asset.error = '';
      } else {
        asset.regenError = found?.error || t('pack.assetError');
      }
    } catch (e) {
      asset.regenError = errorText(e);
    } finally {
      asset.regenerating = false;
      regenActive = false;
      regenStage = '';
      regenPercent = 0;
    }
  }

  function selectAll(): void {
    if (busy) return;
    for (const asset of assets) asset.included = true;
  }

  function deselectAll(): void {
    if (busy) return;
    for (const asset of assets) asset.included = false;
  }

  function discardAll(): void {
    if (busy) return;
    assets = [];
    plan = null;
    genError = '';
    saveError = '';
    saved = null;
    genPercent = 0;
    genStage = '';
  }

  async function acceptSelected(): Promise<void> {
    if (!plan || busy) return;
    const chosen = assets.filter(
      (a) => a.included && a.candidates.length > 0 && a.status !== 'generating',
    );
    if (chosen.length === 0) {
      genError = t('pack.acceptEmpty');
      return;
    }
    saving = true;
    saveError = '';
    genError = '';
    try {
      const res = await storage.savePack({
        name: plan.name,
        description: plan.description,
        world: plan.world || world.trim(),
        createdAt: new Date().toISOString(),
        assets: chosen.map((a) => {
          const cand = a.candidates[Math.max(0, Math.min(a.selectedIndex, a.candidates.length - 1))];
          return {
            id: a.id,
            name: a.name,
            packType: a.type,
            category: a.category,
            view: a.view,
            prompt: withView(a.prompt, a.view),
            spriteId: cand.id,
            sourceSrc: cand.src,
          };
        }),
      });
      saved = { packId: res.packId, name: plan.name, count: res.count };
      assets = [];
      plan = null;
      onExported?.();
    } catch (e) {
      saveError = errorText(e);
    } finally {
      saving = false;
    }
  }

  function startNew(): void {
    if (busy) return;
    saved = null;
    world = '';
    plan = null;
    assets = [];
    planError = '';
    genError = '';
    saveError = '';
    planStage = '';
    planPercent = 0;
    genStage = '';
    genPercent = 0;
  }

  function handleShortcut(e: KeyboardEvent): void {
    if (!active) return;
    if (e.key !== 'Enter' || e.altKey || e.shiftKey || !(e.metaKey || e.ctrlKey)) return;
    if (currentStep === 1 && world.trim() && !busy) {
      e.preventDefault();
      void planPack();
    } else if (currentStep === 2 && plan && !busy) {
      e.preventDefault();
      generateAll();
    }
  }
</script>

<svelte:window onkeydown={handleShortcut} />

<div class="packs">
  {#if currentStep === 0 && saved}
    <section class="step">
      <div class="saved-card" role="status">
        <div class="saved-badge" aria-hidden="true">
          <svg viewBox="0 0 12 12"><path d="M2.2 6.3 4.8 8.9 9.8 3.4" /></svg>
        </div>
        <div class="saved-body">
          <h2>{t('pack.savedTitle')}</h2>
          <p>{t('pack.savedBody', { name: saved.name, count: saved.count })}</p>
          <div class="saved-actions">
            {#if onOpenLibrary}
              <button class="primary" onclick={onOpenLibrary}>{t('pack.openLibrary')}</button>
            {/if}
            <button class="ghost" onclick={startNew}>{t('pack.newPack')}</button>
          </div>
        </div>
      </div>
    </section>
  {:else}
    <div class="note-bar">{t('pack.staticNote')}</div>

    <section class={`step${currentStep > 1 || planning ? ' locked' : ''}`}>
      <div class="step-label">
        <span class="idx">01</span><span>{t('pack.step.world')}</span>
        <button
          class="dice-btn"
          onclick={randomWorld}
          disabled={worldLocked}
          aria-label={t('pack.randomWorld')}
          title={t('pack.randomWorld')}
        >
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
          bind:this={worldEl}
          rows="5"
          bind:value={world}
          placeholder={t('pack.worldPlaceholder')}
          disabled={worldLocked}
          aria-label={t('pack.step.world')}
        ></textarea>
        <div class="prompt-foot">
          <span class="hint">{t('pack.worldHint')}</span>
          <button
            class="primary generate-btn"
            onclick={() => void planPack()}
            disabled={worldLocked || !world.trim()}
            aria-keyshortcuts="Meta+Enter Control+Enter"
          >
            <span>{planning ? t('pack.planning') : t('pack.planButton')}</span>
            {#if !planning}
              <kbd class="btn-kbd" aria-hidden="true">
                <span class="mod">{isMac ? '⌘' : 'Ctrl'}</span><span class="key">↵</span>
              </kbd>
            {/if}
          </button>
        </div>
      </div>
      {#if planning}
        <div class="progress" role="status">
          <div class="bar"><i style={`width:${planPercent}%`}></i></div>
          <span class="pct">{planStage || t('pack.planning')} {planPercent}%</span>
        </div>
      {/if}
      {#if planError}
        <div class="alert" role="alert">{planError}</div>
      {/if}
    </section>

    {#if currentStep === 2 && plan}
      <section class="step">
        <div class="step-label"><span class="idx">02</span><span>{t('pack.step.plan')}</span></div>
        <div class="plan-card">
          <div class="plan-head">
            <div class="plan-title">
              <h2>{plan.name}</h2>
              <p>{plan.description}</p>
            </div>
            <span class={`source-chip${plan.source === 'llm' ? ' llm' : ''}`}>
              {plan.source === 'llm' ? t('pack.source.llm') : t('pack.source.rules')}
            </span>
          </div>
          <div class="plan-meta mono">
            <span>{t('pack.assetsCount', { n: plan.assets.length })}</span>
            {#if plan.timingMs != null}
              <span>{t('pack.timing', { ms: Math.round(plan.timingMs) })}</span>
            {/if}
          </div>
          <div class="plan-list">
            {#each plan.assets as asset (asset.id)}
              <div class="plan-row">
                <span class={`type-tag t-${asset.type}`}>{packTypeLabel(asset.type)}</span>
                <span class="plan-name">{asset.name}</span>
                <span class="plan-view mono">{asset.view}</span>
                <span class="plan-prompt" title={asset.prompt}>{asset.prompt}</span>
              </div>
            {/each}
          </div>
          <div class="plan-actions">
            <button class="ghost" onclick={backToWorld} disabled={busy}>{t('pack.backToWorld')}</button>
            <button class="ghost" onclick={replan} disabled={busy}>{t('pack.replan')}</button>
            <button class="primary generate-btn" onclick={generateAll} disabled={busy}>
              <span>{t('pack.generateAll')}</span>
              <kbd class="btn-kbd" aria-hidden="true">
                <span class="mod">{isMac ? '⌘' : 'Ctrl'}</span><span class="key">↵</span>
              </kbd>
            </button>
          </div>
        </div>
      </section>
    {/if}

    {#if currentStep === 3 && assets.length > 0}
      <section class="step">
        <div class="step-label"><span class="idx">03</span><span>{t('pack.step.generate')}</span></div>

        {#if generating || regenActive}
          <div class="progress" role="status">
            <div class="bar">
              <i style={`width:${regenActive && !generating ? regenPercent : genPercent}%`}></i>
            </div>
            <span class="pct">
              {(regenActive && !generating ? regenStage : genStage) || t('pack.status.generating')}
              {' '}{regenActive && !generating ? regenPercent : genPercent}%
            </span>
          </div>
        {/if}

        {#if genError}
          <div class="alert" role="alert">{genError}</div>
        {/if}
        {#if saveError}
          <div class="alert" role="alert">{saveError}</div>
        {/if}

        <div class="toolbar">
          <span class="selected-count">{t('pack.selectedCount', { selected: selectedCount, total: assets.length })}</span>
          <div class="toolbar-actions">
            {#if failedCount > 0}
              <button class="ghost retry-failed" onclick={retryFailed} disabled={busy}>
                {t('pack.retryFailed')} ({failedCount})
              </button>
            {/if}
            <button class="ghost" onclick={selectAll} disabled={busy}>{t('pack.selectAll')}</button>
            <button class="ghost" onclick={deselectAll} disabled={busy}>{t('pack.deselectAll')}</button>
            <button class="ghost" onclick={discardAll} disabled={busy}>{t('pack.discardAll')}</button>
            <button
              class="primary"
              onclick={() => void acceptSelected()}
              disabled={busy || selectedCount === 0}
            >
              {saving ? t('pack.saving') : `${t('pack.acceptSelected')} (${selectedCount})`}
            </button>
          </div>
        </div>

        {#each grouped as group (group.type)}
          <section class="asset-group">
            <header class="group-head">
              <h3>{packTypeLabel(group.type)}</h3>
              <span>{t('pack.assetsCount', { n: group.items.length })}</span>
            </header>
            <div class="asset-grid">
              {#each group.items as asset (asset.id)}
                <article class={`asset-card${asset.included ? '' : ' excluded'}${asset.regenerating ? ' busy' : ''}`}>
                  <div class="asset-head">
                    <div class="asset-title">
                      <b>{asset.name}</b>
                      <span class="view-tag mono">{asset.view}</span>
                    </div>
                    <label class="include-toggle">
                      <input type="checkbox" bind:checked={asset.included} disabled={saving} />
                      <span>{asset.included ? t('pack.include') : t('pack.exclude')}</span>
                    </label>
                  </div>

                  <textarea
                    class="asset-prompt"
                    rows="2"
                    bind:value={asset.prompt}
                    disabled={generating || saving || asset.regenerating}
                    aria-label={t('pack.assetPromptLabel')}
                  ></textarea>

                  <div class="cand-row">
                    {#if asset.candidates.length > 0}
                      {#each asset.candidates as cand, ci (cand.id)}
                        <button
                          class={`mini-cand${asset.selectedIndex === ci ? ' on' : ''}`}
                          onclick={() => (asset.selectedIndex = ci)}
                          disabled={saving || asset.regenerating}
                          aria-pressed={asset.selectedIndex === ci}
                          aria-label={`${asset.name} ${ci + 1}`}
                        >
                          <img src={cand.src} alt={`${asset.name} ${ci + 1}`} />
                          {#if asset.selectedIndex === ci}
                            <span class="pick" aria-hidden="true">
                              <svg viewBox="0 0 12 12"><path d="M2.2 6.3 4.8 8.9 9.8 3.4" /></svg>
                            </span>
                          {/if}
                        </button>
                      {/each}
                    {:else if asset.status === 'error'}
                      <div class="asset-error">{asset.error || t('pack.assetError')}</div>
                    {:else}
                      {#each [1, 2, 3, 4] as _}
                        <div class="mini-cand skeleton" aria-hidden="true"></div>
                      {/each}
                    {/if}
                  </div>

                  {#if asset.regenerating}
                    <div class="regen-note">{regenStage || t('pack.regenerating')}{#if regenPercent > 0} {regenPercent}%{/if}</div>
                  {/if}
                  {#if asset.regenError}
                    <div class="asset-error">{asset.regenError}</div>
                  {/if}

                  <div class="asset-foot">
                    <span class={`status-chip st-${asset.status}`}>{statusLabel(asset.status)}</span>
                    <div class="asset-actions">
                      {#if asset.status === 'error' && !asset.regenerating}
                        <button class="mini-btn" onclick={() => void fillAssets([asset])} disabled={busy}>
                          {t('pack.retry')}
                        </button>
                      {/if}
                      <button
                        class="mini-btn"
                        onclick={() => void regenerateAsset(asset)}
                        disabled={busy}
                      >
                        {asset.regenerating ? t('pack.regenerating') : t('pack.regenerate')}
                      </button>
                    </div>
                  </div>
                </article>
              {/each}
            </div>
          </section>
        {/each}
      </section>
    {/if}
  {/if}
</div>

<style>
  .packs { display: flex; flex-direction: column; gap: 18px; }
  .note-bar {
    background: var(--panel);
    border-radius: 10px;
    padding: 8px 12px;
    color: var(--muted);
    font-size: 11.5px;
    line-height: 1.5;
  }
  .hint { font-weight: 400; color: var(--muted); font-size: 12px; }
  .step.locked { opacity: 0.62; }
  .step.locked .step-label { opacity: 0.9; }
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
    resize: vertical;
    border: 0;
    background: transparent;
    padding: 2px 0;
    line-height: 1.5;
    font-size: 13.5px;
    outline: none;
  }
  textarea::placeholder { color: var(--faint); }
  textarea:disabled { opacity: 0.6; }
  .prompt-foot { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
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

  .progress { display: flex; align-items: center; gap: 10px; font-size: 12px; color: var(--muted); padding: 2px 2px 0; }
  .bar { flex: 1; height: 4px; background: var(--panel); border-radius: 99px; overflow: hidden; }
  .bar i { display: block; height: 100%; background: var(--accent); border-radius: 99px; transition: width 0.2s ease; }
  .pct { font-variant-numeric: tabular-nums; }

  .plan-card {
    background: var(--surface);
    border: 1px solid var(--line);
    border-radius: 14px;
    padding: 14px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  .plan-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; }
  .plan-title h2 { margin: 0 0 3px; font-size: 16px; line-height: 1.25; font-weight: 700; }
  .plan-title p { margin: 0; color: var(--muted); font-size: 12.5px; line-height: 1.5; }
  .source-chip {
    flex: 0 0 auto;
    font-size: 11px;
    border-radius: 999px;
    padding: 3px 9px;
    background: var(--panel);
    color: var(--ink-2);
    white-space: nowrap;
  }
  .source-chip.llm { background: var(--accent-soft); color: var(--accent-text); font-weight: 600; }
  .plan-meta { display: flex; gap: 12px; color: var(--muted); font-size: 11px; }
  .plan-list { display: flex; flex-direction: column; border: 1px solid var(--line); border-radius: 10px; overflow: hidden; }
  .plan-row {
    display: grid;
    grid-template-columns: 92px minmax(90px, 140px) 44px minmax(0, 1fr);
    gap: 8px;
    align-items: center;
    padding: 7px 10px;
    font-size: 11.5px;
    border-bottom: 1px solid var(--line);
  }
  .plan-row:last-child { border-bottom: 0; }
  .plan-name { font-weight: 600; color: var(--ink); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .plan-view { color: var(--muted); font-size: 10.5px; }
  .plan-prompt { color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .type-tag {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    height: 20px;
    padding: 0 7px;
    border-radius: 6px;
    font-size: 10.5px;
    font-weight: 600;
    background: var(--panel);
    color: var(--ink-2);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .t-character, .t-animal, .t-monster { background: #eaf4dc; color: #3f6a25; }
  .t-building, .t-background, .t-terrain { background: #e6f0f6; color: #2f5b72; }
  .t-weapon, .t-armor { background: #f6ece1; color: #7a4e2d; }
  .t-effect, .t-icon { background: #f0e9f8; color: #5a3f7c; }
  .plan-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; justify-content: flex-end; }

  .toolbar { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; justify-content: space-between; }
  .selected-count { font-size: 12px; color: var(--muted); font-variant-numeric: tabular-nums; }
  .toolbar-actions { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
  .toolbar-actions .primary { height: 30px; padding: 0 12px; font-size: 12px; border-radius: 8px; }

  .asset-group { display: flex; flex-direction: column; gap: 8px; }
  .group-head { display: flex; align-items: baseline; gap: 8px; padding: 0 2px; }
  .group-head h3 { margin: 0; font-size: 13px; font-weight: 700; color: var(--ink); }
  .group-head span { font-size: 11px; color: var(--muted); }
  .asset-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
  .asset-card {
    background: var(--surface);
    border: 1px solid var(--line);
    border-radius: 14px;
    padding: 11px;
    display: flex;
    flex-direction: column;
    gap: 8px;
    min-width: 0;
    transition: border-color 0.14s ease, box-shadow 0.14s ease, opacity 0.14s ease;
  }
  .asset-card.excluded { opacity: 0.5; }
  .asset-card.busy { border-color: var(--line-strong); box-shadow: var(--shadow); }
  .asset-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 8px; }
  .asset-title { display: flex; align-items: center; gap: 6px; min-width: 0; }
  .asset-title b { font-size: 13px; font-weight: 650; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .view-tag { font-size: 10px; color: var(--muted); background: var(--panel); border-radius: 5px; padding: 1px 5px; }
  .include-toggle { display: inline-flex; align-items: center; gap: 4px; font-size: 11px; color: var(--muted); white-space: nowrap; cursor: pointer; }
  .include-toggle input { accent-color: var(--accent-text); width: 14px; height: 14px; margin: 0; }
  .asset-prompt {
    width: 100%;
    border: 1px solid var(--line);
    border-radius: 8px;
    background: var(--panel);
    padding: 6px 8px;
    font-size: 11.5px;
    line-height: 1.45;
    resize: vertical;
    min-height: 46px;
  }
  .asset-prompt:focus { border-color: var(--line-strong); box-shadow: var(--shadow); background: var(--surface); }
  .cand-row { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 6px; }
  .mini-cand {
    position: relative;
    background: var(--panel);
    border: 0;
    border-radius: 9px;
    padding: 4px;
    aspect-ratio: 1;
    display: flex;
    align-items: center;
    justify-content: center;
    transition: background 0.14s ease, box-shadow 0.14s ease;
  }
  .mini-cand img { width: 100%; height: 100%; object-fit: contain; }
  .mini-cand:hover:not(.skeleton):not(:disabled) { background: var(--panel-2); }
  .mini-cand.on { background: var(--surface); box-shadow: 0 0 0 2px var(--accent); }
  .pick {
    position: absolute;
    top: 2px;
    right: 2px;
    width: 15px;
    height: 15px;
    border-radius: 50%;
    background: var(--accent);
    display: flex;
    align-items: center;
    justify-content: center;
  }
  .pick svg { width: 9px; height: 9px; fill: none; stroke: var(--accent-ink); stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
  .skeleton { background: linear-gradient(90deg, var(--panel) 25%, #e8ece6 37%, var(--panel) 63%); background-size: 400% 100%; animation: shimmer 1.2s ease infinite; }
  @keyframes shimmer { 0% { background-position: 100% 0; } 100% { background-position: 0 0; } }
  .cand-row:has(.asset-error) { grid-template-columns: 1fr; }
  .asset-error { color: var(--danger); font-size: 11.5px; line-height: 1.45; background: var(--danger-soft); border-radius: 8px; padding: 7px 9px; }
  .regen-note { color: var(--muted); font-size: 11px; }
  .asset-foot { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-top: auto; }
  .status-chip { font-size: 10.5px; border-radius: 999px; padding: 2px 8px; background: var(--panel); color: var(--muted); white-space: nowrap; }
  .st-generating { background: var(--warn-soft); color: var(--warn); }
  .st-done { background: var(--accent-soft); color: var(--accent-text); }
  .st-error { background: var(--danger-soft); color: var(--danger); }
  .asset-actions { display: flex; align-items: center; gap: 5px; flex-wrap: wrap; justify-content: flex-end; }
  .mini-btn {
    border: 1px solid var(--line);
    background: var(--surface);
    border-radius: 7px;
    height: 25px;
    padding: 0 8px;
    font-size: 10.5px;
    color: var(--ink-2);
    white-space: nowrap;
    transition: background 0.14s ease, border-color 0.14s ease;
  }
  .mini-btn:hover:not(:disabled) { background: var(--panel); border-color: var(--line-strong); }
  .mini-btn:disabled { opacity: 0.5; }

  .saved-card {
    background: var(--surface);
    border: 1px solid var(--line);
    border-radius: 16px;
    padding: 22px;
    display: flex;
    align-items: flex-start;
    gap: 14px;
    box-shadow: var(--shadow);
  }
  .saved-badge {
    width: 34px;
    height: 34px;
    border-radius: 50%;
    background: var(--accent);
    display: flex;
    align-items: center;
    justify-content: center;
    flex: 0 0 auto;
  }
  .saved-badge svg { width: 18px; height: 18px; fill: none; stroke: var(--accent-ink); stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
  .saved-body { display: flex; flex-direction: column; gap: 6px; }
  .saved-body h2 { margin: 0; font-size: 17px; font-weight: 700; }
  .saved-body p { margin: 0; color: var(--muted); font-size: 13px; }
  .saved-actions { display: flex; align-items: center; gap: 8px; margin-top: 6px; flex-wrap: wrap; }
  .saved-actions .primary, .saved-actions .ghost { height: 34px; padding: 0 14px; border-radius: 9px; font-size: 12.5px; }

  @media (prefers-reduced-motion: reduce) { .skeleton { animation: none; } }
  @media (max-width: 760px) {
    .asset-grid { grid-template-columns: minmax(0, 1fr); }
    .plan-row { grid-template-columns: 80px minmax(0, 1fr) 40px; }
    .plan-prompt { display: none; }
  }
</style>
