<script lang="ts">
  import { tick } from 'svelte';
  import ObjectPreview from './ObjectPreview.svelte';
  import { actionName, errorText, i18n, t } from '../i18n.svelte';
  import { storage } from '../storage';
  import type { ObjectAction, ObjectRecord, StoragePaths } from '../types';

  let { refreshKey = 0, onGoCreate, onGenerateMotion }: {
    refreshKey?: number;
    onGoCreate?: () => void;
    onGenerateMotion?: (object: ObjectRecord) => void;
  } = $props();
  let list = $state<ObjectRecord[]>([]);
  let paths = $state<StoragePaths | null>(null);
  let loading = $state(true);
  let preview = $state<ObjectRecord | null>(null);
  let pendingClear = $state<ObjectRecord | null>(null);
  let clearing = $state(false);
  let error = $state('');
  let editingId = $state<string | null>(null);
  let editName = $state('');
  let renaming = $state(false);
  let nameInputEl = $state<HTMLInputElement | null>(null);

  async function load(): Promise<void> {
    loading = true;
    try { [list, paths] = await Promise.all([storage.listObjects(), storage.paths()]); }
    catch { list = []; }
    finally { loading = false; }
  }
  $effect(() => { refreshKey; void load(); });

  function displayAction(a: ObjectAction): string {
    return a.actionKey === 'custom' ? a.action.split(' (')[0] : actionName(a.actionKey);
  }
  function formatDate(iso: string): string {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    return d.toLocaleString(i18n.locale === 'zh' ? 'zh-CN' : 'en-US', {
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  }
  function actionDir(o: ObjectRecord, a: ObjectAction): string {
    return `${o.dir}/actions/${a.id}`;
  }

  function handlePreviewChanged(rows: ObjectRecord[]): void {
    list = rows;
    if (preview) preview = rows.find((o) => o.id === preview!.id) ?? null;
  }

  async function startRename(c: ObjectRecord): Promise<void> {
    if (renaming) return;
    editingId = c.id;
    editName = c.name;
    error = '';
    await tick();
    nameInputEl?.focus();
    nameInputEl?.select();
  }

  function cancelRename(): void {
    if (renaming) return;
    editingId = null;
    editName = '';
  }

  async function commitRename(c: ObjectRecord): Promise<void> {
    if (editingId !== c.id || renaming) return;
    const next = editName.trim();
    if (!next || next === c.name) {
      editingId = null;
      editName = '';
      return;
    }
    renaming = true;
    error = '';
    try {
      list = await storage.renameObject(c.id, next);
      editingId = null;
      editName = '';
    } catch (e) {
      error = errorText(e);
    } finally {
      renaming = false;
    }
  }

  async function confirmClear(): Promise<void> {
    if (!pendingClear || clearing) return;
    const target = pendingClear;
    clearing = true;
    error = '';
    try {
      const rows = await storage.deleteObject(target.id);
      list = rows;
      if (preview?.id === target.id) preview = null;
      pendingClear = null;
    } catch (e) {
      error = errorText(e);
    } finally {
      clearing = false;
    }
  }
</script>

<svelte:window onkeydown={(e) => { if (e.key === 'Escape' && pendingClear && !clearing) pendingClear = null; }} />

<div class="studio">
  <header class="page-head">
    <div><h1>{t('library.title')}</h1><p>{t('library.subtitle')}</p></div>
  </header>

  {#if error}<div class="alert" role="alert">{error}</div>{/if}

  {#if loading}
    <div class="empty-line">{t('library.loading')}</div>
  {:else if list.length === 0}
    <div class="empty">
      <p>{t('library.empty')}</p>
      <button class="primary" onclick={onGoCreate}>{t('library.goCreate')}</button>
    </div>
  {:else}
    <ul class="objects">
      {#each list as c (c.id)}
        <li class="object">
          <div class="object-head">
            <div class="thumb">
              {#if c.thumbSrc}<img src={c.thumbSrc} alt="" />{/if}
            </div>
            <div class="info">
              {#if editingId === c.id}
                <input
                  class="rename-input"
                  bind:this={nameInputEl}
                  bind:value={editName}
                  onkeydown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault();
                      void commitRename(c);
                    } else if (e.key === 'Escape') {
                      e.preventDefault();
                      e.stopPropagation();
                      cancelRename();
                    }
                  }}
                  onblur={() => void commitRename(c)}
                  disabled={renaming}
                  aria-label={t('library.rename')}
                  maxlength="80"
                />
              {:else}
                <div class="name-row">
                  <b>{c.name}</b>
                  <button
                    class="name-edit"
                    onclick={() => void startRename(c)}
                    aria-label={`${t('library.rename')} ${c.name}`}
                    title={t('library.rename')}
                  >
                    <svg viewBox="0 0 24 24" aria-hidden="true">
                      <path d="M4 20h4L18.5 9.5a2.1 2.1 0 0 0-3-3L5 17v3Z" />
                      <path d="M13.5 6.5l3 3" />
                    </svg>
                  </button>
                </div>
              {/if}
              <small>{c.prompt || t('library.promptEmpty')}</small>
            </div>
            {#if storage.mode === 'tauri'}
              <div class="head-actions">
                <button
                  class="icon-btn"
                  onclick={() => (preview = c)}
                  aria-label={`${t('library.preview')} ${c.name}`}
                  title={t('library.preview')}
                >
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <path d="M2.5 12s3.5-6 9.5-6 9.5 6 9.5 6-3.5 6-9.5 6-9.5-6-9.5-6Z" />
                    <circle cx="12" cy="12" r="2.6" />
                  </svg>
                </button>
                <button
                  class="icon-btn"
                  onclick={() => storage.reveal(c.dir)}
                  aria-label={`${t('library.open')} ${c.name}`}
                  title={t('library.open')}
                >
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Z" />
                  </svg>
                </button>
                <button
                  class="icon-btn danger"
                  onclick={() => (pendingClear = c)}
                  aria-label={`${t('library.clear')} ${c.name}`}
                  title={t('library.clear')}
                >
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v6M14 11v6" />
                  </svg>
                </button>
              </div>
            {/if}
          </div>
          <div class="actions">
            {#each c.actions as a (a.id)}
              {#if storage.mode === 'tauri'}
                <button class="action-chip" onclick={() => storage.reveal(actionDir(c, a))} title={t('library.openAction')}>
                  <b>{displayAction(a)}</b>
                  <small class="mono">{t('library.actionMeta', { frames: a.frames, duration: a.durationMs })}</small>
                </button>
              {:else}
                <div class="action-chip static">
                  <b>{displayAction(a)}</b>
                  <small class="mono">{t('library.actionMeta', { frames: a.frames, duration: a.durationMs })}</small>
                </div>
              {/if}
            {/each}
            {#if storage.mode === 'tauri'}
              <button class="action-chip add-action" onclick={() => onGenerateMotion?.(c)}>
                <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 3v10M3 8h10" /></svg>
                <b>{t('library.generateMotion')}</b>
              </button>
            {/if}
          </div>
          <div class="object-meta">
            <span>{t('library.actions', { n: c.actions.length })}</span>
            <span>·</span>
            <span>{t('library.updated', { date: formatDate(c.updatedAt) })}</span>
          </div>
        </li>
      {/each}
    </ul>
  {/if}
  {#if paths}<div class="path mono">{paths.objects}</div>{/if}
</div>

{#if preview}
  <ObjectPreview object={preview} onClose={() => (preview = null)} onChanged={handlePreviewChanged} />
{/if}

{#if pendingClear}
  <div class="overlay" role="presentation" onclick={(e) => { if (e.target === e.currentTarget && !clearing) pendingClear = null; }}>
    <div class="confirm" role="dialog" aria-modal="true" aria-label={t('library.clearConfirmTitle')}>
      <h2>{t('library.clearConfirmTitle')}</h2>
      <p>{t('library.clearConfirmBody', { name: pendingClear.name })}</p>
      <div class="confirm-actions">
        <button class="ghost" onclick={() => (pendingClear = null)} disabled={clearing}>{t('library.clearCancel')}</button>
        <button class="danger-btn" onclick={confirmClear} disabled={clearing}>{t('library.clearConfirm')}</button>
      </div>
    </div>
  </div>
{/if}

<style>
  .empty {
    background: var(--panel);
    border-radius: 14px;
    padding: 30px 20px;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 12px;
    color: var(--muted);
    font-size: 13px;
  }
  .empty p { margin: 0; }
  .objects { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 10px; }
  .object {
    display: flex;
    flex-direction: column;
    gap: 10px;
    padding: 11px 12px;
    border-radius: 14px;
    background: var(--panel);
  }
  .object-head { display: flex; align-items: center; gap: 11px; }
  .thumb {
    width: 44px;
    height: 44px;
    flex: 0 0 auto;
    border-radius: 10px;
    background: var(--surface);
    display: flex;
    align-items: center;
    justify-content: center;
    overflow: hidden;
  }
  .thumb img { width: 36px; height: 36px; object-fit: contain; }
  .info { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 1px; }
  .name-row { display: flex; align-items: center; gap: 4px; min-width: 0; }
  .name-row b { min-width: 0; }
  .name-edit {
    flex: 0 0 auto;
    width: 22px;
    height: 22px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    border: 0;
    border-radius: 6px;
    background: transparent;
    color: var(--muted);
    padding: 0;
    transition: background 0.14s ease, color 0.14s ease;
  }
  .name-edit:hover { background: var(--panel-2); color: var(--ink); }
  .name-edit svg { width: 14px; height: 14px; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; }
  .info b { font-size: 13.5px; font-weight: 650; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .rename-input {
    width: min(100%, 260px);
    height: 24px;
    font: inherit;
    font-size: 13.5px;
    font-weight: 650;
    color: var(--ink);
    background: var(--surface);
    border: 1px solid var(--line-strong);
    border-radius: 6px;
    padding: 0 6px;
    outline: none;
    box-shadow: 0 0 0 2px var(--accent-soft);
  }
  .info small { color: var(--muted); font-size: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .head-actions { display: flex; gap: 6px; flex: 0 0 auto; }
  .actions { display: flex; flex-wrap: wrap; gap: 6px; }
  .action-chip {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    border: 0;
    background: var(--surface);
    border-radius: 9px;
    padding: 6px 9px;
    font-size: 12px;
    color: var(--ink-2);
    transition: background 0.14s ease, box-shadow 0.14s ease;
  }
  .action-chip.static { cursor: default; }
  button.action-chip:hover { background: var(--surface); box-shadow: inset 0 0 0 1px var(--line-strong); }
  .action-chip b { font-weight: 650; color: var(--ink); }
  .action-chip small { font-size: 10.5px; color: var(--muted); }
  .action-chip.add-action {
    background: transparent;
    border: 1px dashed var(--line-strong);
    padding: 5px 8px;
    color: var(--ink-2);
  }
  .action-chip.add-action:hover { background: var(--surface); border-color: var(--accent); color: var(--ink); }
  .action-chip.add-action b { font-weight: 600; color: inherit; }
  .action-chip.add-action svg { width: 12px; height: 12px; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round; }
  .object-meta { display: flex; gap: 5px; color: var(--muted); font-size: 11.5px; }
  .path { color: var(--faint); font-size: 11px; }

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
