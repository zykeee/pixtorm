<script lang="ts">
  import { isTauriRuntime } from '../engine/tauriEngine';
  import { errorText, t } from '../i18n.svelte';
  import { activateModel, deleteModel, downloadModel, listModels } from '../models';
  import type { ModelCategory } from '../types';

  let categories = $state<ModelCategory[]>([]);
  let loading = $state(true);
  let error = $state('');
  let progress = $state<Record<string, number>>({});
  let downloading = $state<Record<string, boolean>>({});
  let activating = $state<Record<string, boolean>>({});
  let pendingDelete = $state<{ category: string; id: string; name: string } | null>(null);
  let detailOpen = $state<string | null>(null);
  let deleting = $state(false);
  const desktop = isTauriRuntime();

  function errText(e: unknown): string {
    return errorText(e);
  }

  async function load(): Promise<void> {
    loading = true;
    try { categories = await listModels(); }
    catch (e) { error = errText(e); categories = []; }
    finally { loading = false; }
  }
  $effect(() => { void load(); });

  $effect(() => {
    if (!desktop) return;
    let disposed = false;
    let unlisten: (() => void) | undefined;
    void import('@tauri-apps/api/event')
      .then(({ listen }) =>
        listen<{ category: string; id: string; percent: number }>('model://progress', (event) => {
          const pct = Math.max(0, Math.min(100, Math.round(event.payload.percent)));
          const k = keyOf(event.payload.category, event.payload.id);
          progress = { ...progress, [k]: pct };
        }),
      )
      .then((fn) => { if (disposed) fn(); else unlisten = fn; })
      .catch(() => {});
    return () => { disposed = true; unlisten?.(); };
  });

  function keyOf(category: string, id: string): string {
    return `${category}/${id}`;
  }
  function pctOf(category: string, id: string): number {
    return progress[keyOf(category, id)] ?? 0;
  }
  function isDownloading(category: string, id: string): boolean {
    return !!downloading[keyOf(category, id)];
  }
  function isActivating(category: string, id: string): boolean {
    return !!activating[keyOf(category, id)];
  }
  function without(map: Record<string, boolean>, k: string): Record<string, boolean> {
    const next = { ...map };
    delete next[k];
    return next;
  }

  async function activate(category: string, id: string): Promise<void> {
    const k = keyOf(category, id);
    if (activating[k]) return;
    activating = { ...activating, [k]: true };
    error = '';
    try { categories = await activateModel(category, id); }
    catch (e) { error = errText(e); }
    finally { activating = without(activating, k); }
  }

  async function download(category: string, id: string): Promise<void> {
    const k = keyOf(category, id);
    if (downloading[k]) return;
    downloading = { ...downloading, [k]: true };
    progress = { ...progress, [k]: 0 };
    error = '';
    try {
      categories = await downloadModel(category, id);
      progress = { ...progress, [k]: 100 };
    } catch (e) {
      error = errText(e);
      try { categories = await listModels(); } catch { /* ignore */ }
    } finally {
      downloading = without(downloading, k);
    }
  }

  function askDelete(category: string, model: ModelCategory['models'][number]): void {
    pendingDelete = { category, id: model.id, name: model.name };
  }

  async function confirmDelete(): Promise<void> {
    if (!pendingDelete || deleting) return;
    const target = pendingDelete;
    deleting = true;
    error = '';
    try {
      categories = await deleteModel(target.category, target.id);
      pendingDelete = null;
      detailOpen = null;
    } catch (e) {
      error = errText(e);
    } finally {
      deleting = false;
    }
  }

  function categoryTitle(id: string): string {
    if (id === 'sprite') return t('models.cat.sprite');
    if (id === 'planner') return t('models.cat.planner');
    return id;
  }
  function categoryDesc(id: string): string {
    if (id === 'sprite') return t('models.cat.spriteDesc');
    if (id === 'planner') return t('models.cat.plannerDesc');
    return '';
  }
  function modelDesc(id: string): string {
    if (id === 'solstice-62m-pixel-art') return t('models.model.solstice.desc');
    if (id === 'pixelsprite-canvas-v3') return t('models.model.v3.desc');
    if (id === 'qwen3-4b-instruct-2507-4bit') return t('models.model.planner.desc');
    return '';
  }
  function toggleDetail(key: string): void {
    detailOpen = detailOpen === key ? null : key;
  }
</script>

<svelte:window
  onclick={(e) => { if (!(e.target as Element | null)?.closest('.detail-wrap')) detailOpen = null; }}
  onkeydown={(e) => {
    if (e.key === 'Escape') {
      if (pendingDelete && !deleting) pendingDelete = null;
      detailOpen = null;
    }
  }}
/>

<div class="studio">
  <header class="page-head">
    <div><h1>{t('models.title')}</h1><p>{t('models.subtitle')}</p></div>
    {#if desktop}
      <button class="ghost" onclick={load} disabled={loading}>{loading ? t('models.loading') : t('models.refresh')}</button>
    {/if}
  </header>

  {#if error}<div class="alert" role="alert">{error}</div>{/if}

  {#if !desktop}
    <div class="empty-line">{t('models.desktopOnly')}</div>
  {:else if loading}
    <div class="empty-line">{t('models.loading')}</div>
  {:else if categories.length === 0}
    <div class="empty-line">{t('models.empty')}</div>
  {:else}
    <div class="cats">
      {#each categories as cat (cat.id)}
        <section class="cat">
          <div class="cat-head">
            <h2>{categoryTitle(cat.id)}</h2>
            <p>{categoryDesc(cat.id)}</p>
          </div>
          <div class="mlist">
            {#each cat.models as m (m.id)}
              <div class={`mrow${m.active ? ' on' : ''}`}>
                <button
                  class={`radio${m.active ? ' on' : ''}`}
                  onclick={() => activate(cat.id, m.id)}
                  disabled={!m.installed || m.active || isActivating(cat.id, m.id)}
                  aria-pressed={m.active}
                  aria-label={m.name}
                  title={m.active ? t('models.active') : t('models.use')}
                >
                  {#if m.active}<svg viewBox="0 0 12 12"><path d="M2.2 6.3 4.8 8.9 9.8 3.4" /></svg>{/if}
                </button>
                <div class="minfo">
                  <div class="mline">
                    <b>{m.name}</b>
                    {#if m.active}<span class="pill ok">{t('models.active')}</span>{/if}
                    <span class="size">{m.sizeLabel}</span>
                  </div>
                  <p>{modelDesc(m.id)}</p>
                </div>
                <div class="mact">
                  <div class="detail-wrap">
                    <button
                      class="icon-btn"
                      onclick={() => toggleDetail(keyOf(cat.id, m.id))}
                      aria-label={`${t('models.details')} ${m.name}`}
                      aria-expanded={detailOpen === keyOf(cat.id, m.id)}
                      title={t('models.details')}
                    >
                      <svg viewBox="0 0 24 24" aria-hidden="true">
                        <circle cx="12" cy="12" r="9" />
                        <path d="M12 11v6M12 7.5h.01" />
                      </svg>
                    </button>
                    {#if detailOpen === keyOf(cat.id, m.id)}
                      <div class="detail-pop" role="tooltip">
                        <div><span>{t('models.repo')}</span><code>{m.repo}</code></div>
                        <div><span>{t('models.license')}</span><b>{m.license}</b></div>
                        {#if cat.id === 'sprite'}<p>{m.id === 'solstice-62m-pixel-art' ? t('models.dep.solstice') : t('models.dep')}</p>{/if}
                      </div>
                    {/if}
                  </div>
                  {#if isDownloading(cat.id, m.id)}
                    <span class="downloading" role="status" aria-label={`${t('models.downloading')} ${pctOf(cat.id, m.id)}%`}>
                      <span class="ring-wrap" aria-hidden="true">
                        <svg class="ring" viewBox="0 0 28 28">
                          <circle class="ring-track" cx="14" cy="14" r="11" />
                          <circle class="ring-arc" cx="14" cy="14" r="11" style={`stroke-dashoffset:${69.115 * (1 - pctOf(cat.id, m.id) / 100)}`} />
                        </svg>
                        <span class="ring-pct">{pctOf(cat.id, m.id)}%</span>
                      </span>
                      <span>{t('models.downloading')}</span>
                    </span>
                  {:else if m.installed}
                    <button class="icon-btn danger" onclick={() => askDelete(cat.id, m)} aria-label={`${t('models.delete')} ${m.name}`} title={t('models.delete')}>
                      <svg viewBox="0 0 24 24" aria-hidden="true">
                        <path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v6M14 11v6" />
                      </svg>
                    </button>
                  {:else}
                    <button class="icon-btn" onclick={() => download(cat.id, m.id)} aria-label={`${t('models.download')} ${m.name}`} title={t('models.download')}>
                      <svg viewBox="0 0 24 24" aria-hidden="true">
                        <path d="M12 4v10m-4-4 4 4 4-4M5 19h14" />
                      </svg>
                    </button>
                  {/if}
                </div>
              </div>
            {/each}
          </div>
        </section>
      {/each}
    </div>
  {/if}
</div>

{#if pendingDelete}
  <div class="overlay" role="presentation" onclick={(e) => { if (e.target === e.currentTarget && !deleting) pendingDelete = null; }}>
    <div class="confirm" role="dialog" aria-modal="true" aria-label={t('models.deleteConfirmTitle')}>
      <h2>{t('models.deleteConfirmTitle')}</h2>
      <p>{t('models.deleteConfirmBody', { name: pendingDelete.name })}</p>
      <div class="confirm-actions">
        <button class="ghost" onclick={() => (pendingDelete = null)} disabled={deleting}>{t('models.deleteCancel')}</button>
        <button class="danger-btn" onclick={confirmDelete} disabled={deleting}>{t('models.deleteConfirm')}</button>
      </div>
    </div>
  </div>
{/if}

<style>
  .cats { display: flex; flex-direction: column; gap: 14px; }
  .cat {
    border: 1px solid var(--line);
    border-radius: 16px;
    padding: 14px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  .cat-head { padding: 0 2px; display: flex; flex-direction: column; gap: 2px; }
  .cat-head h2 { margin: 0; font-size: 13px; font-weight: 700; letter-spacing: 0.01em; }
  .cat-head p { margin: 0; color: var(--muted); font-size: 12px; }
  .mlist { display: flex; flex-direction: column; gap: 7px; }
  .mrow {
    display: flex;
    align-items: flex-start;
    gap: 11px;
    padding: 11px 12px;
    border-radius: 12px;
    background: var(--panel);
    transition: box-shadow 0.14s ease, background 0.14s ease;
  }
  .mrow.on { background: var(--accent-soft); box-shadow: inset 0 0 0 1px #bfe36f; }
  .radio {
    width: 19px;
    height: 19px;
    margin-top: 1px;
    flex: 0 0 auto;
    border-radius: 50%;
    border: 1.5px solid var(--line-strong);
    background: var(--surface);
    padding: 0;
    display: flex;
    align-items: center;
    justify-content: center;
    transition: background 0.14s ease, border-color 0.14s ease;
  }
  .radio:hover:not(:disabled) { border-color: var(--accent-text); }
  .radio.on { background: var(--accent); border-color: var(--accent); }
  .radio:disabled { opacity: 0.65; }
  .radio.on:disabled { opacity: 1; }
  .radio svg { width: 12px; height: 12px; fill: none; stroke: var(--accent-ink); stroke-width: 2.2; stroke-linecap: round; stroke-linejoin: round; }
  .minfo { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 3px; }
  .mline { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; }
  .mline b { font-size: 13px; font-weight: 650; }
  .pill { border-radius: 999px; padding: 2px 8px; font-size: 10.5px; font-weight: 650; line-height: 1.3; white-space: nowrap; }
  .pill.ok { background: var(--accent); color: var(--accent-ink); }
  .size { margin-left: auto; color: var(--muted); font-size: 11px; white-space: nowrap; font-variant-numeric: tabular-nums; }
  .minfo p { margin: 0; color: var(--muted); font-size: 12px; line-height: 1.5; text-wrap: pretty; }
  .detail-wrap { position: relative; flex: 0 0 auto; }
  .detail-pop {
    position: absolute;
    top: calc(100% + 7px);
    right: -4px;
    z-index: 20;
    width: min(330px, 72vw);
    background: var(--surface);
    border: 1px solid var(--line);
    border-radius: 10px;
    box-shadow: 0 10px 28px rgba(15, 22, 14, 0.14);
    padding: 10px 12px;
    display: flex;
    flex-direction: column;
    gap: 6px;
    font-size: 11.5px;
    line-height: 1.45;
  }
  .detail-pop div { display: flex; gap: 8px; align-items: baseline; }
  .detail-pop span { color: var(--muted); flex: 0 0 auto; }
  .detail-pop code { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 10.5px; color: var(--ink-2); word-break: break-all; }
  .detail-pop b { font-weight: 600; color: var(--ink-2); }
  .detail-pop p { margin: 0; color: var(--muted); font-size: 11px; }
  .mact { flex: 0 0 auto; display: flex; align-items: center; justify-content: flex-end; gap: 6px; min-height: 30px; }
  .downloading {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    height: 32px;
    padding: 0 11px 0 3px;
    border-radius: 999px;
    border: 1px solid var(--line);
    background: var(--surface);
    color: var(--muted);
    font-size: 11.5px;
    white-space: nowrap;
  }
  .ring-wrap { position: relative; width: 26px; height: 26px; flex: 0 0 auto; display: flex; align-items: center; justify-content: center; }
  .ring { position: absolute; inset: 0; width: 26px; height: 26px; transform: rotate(-90deg); }
  .ring-track { fill: none; stroke: var(--line-strong); stroke-width: 2.2; }
  .ring-arc {
    fill: none;
    stroke: var(--accent-text);
    stroke-width: 2.2;
    stroke-linecap: round;
    stroke-dasharray: 69.115;
    transition: stroke-dashoffset 0.3s linear;
  }
  .ring-pct {
    position: relative;
    font-size: 8px;
    font-weight: 750;
    font-variant-numeric: tabular-nums;
    color: var(--ink-2);
    letter-spacing: -0.02em;
    line-height: 1;
  }
  .overlay {
    position: fixed;
    inset: 0;
    z-index: 120;
    background: rgba(18, 24, 17, 0.34);
    backdrop-filter: blur(2px);
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 16px;
  }
  .confirm {
    width: min(400px, calc(100vw - 32px));
    background: var(--surface);
    border-radius: 16px;
    box-shadow: 0 20px 60px rgba(15, 22, 14, 0.24);
    padding: 18px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  .confirm h2 { margin: 0; font-size: 15px; font-weight: 700; }
  .confirm p { margin: 0; color: var(--muted); font-size: 12.5px; line-height: 1.55; text-wrap: pretty; }
  .confirm-actions { display: flex; justify-content: flex-end; gap: 7px; margin-top: 4px; }
  .danger-btn {
    border: 0;
    background: var(--danger);
    color: #fff;
    border-radius: 8px;
    height: 30px;
    padding: 0 12px;
    font-size: 12px;
    font-weight: 650;
  }
  .danger-btn:hover:not(:disabled) { filter: brightness(0.95); }
  .danger-btn:disabled { opacity: 0.55; }
</style>
