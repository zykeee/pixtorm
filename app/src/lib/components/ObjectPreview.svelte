<script lang="ts">
  import { FRAME_SIZE, FRAME_STRIDE } from '../demoData';
  import { actionName, errorText, t } from '../i18n.svelte';
  import { storage } from '../storage';
  import type { ObjectAction, ObjectRecord } from '../types';

  let { object, onClose, onChanged }: { object: ObjectRecord; onClose: () => void; onChanged: (rows: ObjectRecord[]) => void } = $props();

  let selectedId = $state('');
  let gifSrc = $state<string | null>(null);
  let stripSrc = $state<string | null>(null);
  let loading = $state(false);
  let playing = $state(true);
  let frame = $state(0);
  let canvasEl = $state<HTMLCanvasElement | null>(null);
  let stripImg = $state<HTMLImageElement | null>(null);
  let loadSeq = 0;
  let confirmingClear = $state(false);
  let deleting = $state(false);
  let deleteError = $state('');

  async function removeSelectedAction(): Promise<void> {
    if (!selectedAction || deleting) return;
    deleting = true;
    deleteError = '';
    try {
      const rows = await storage.deleteAction(object.id, selectedAction.id);
      confirmingClear = false;
      onChanged(rows);
    } catch (e) {
      deleteError = errorText(e);
    } finally {
      deleting = false;
    }
  }

  const selectedAction = $derived(object.actions.find((a) => a.id === selectedId) ?? null);

  function displayAction(a: ObjectAction): string {
    return a.actionKey === 'custom' ? a.action.split(' (')[0] : actionName(a.actionKey);
  }
  function actionDir(a: ObjectAction): string {
    return `${object.dir}/actions/${a.id}`;
  }

  async function loadPreview(actionId: string): Promise<void> {
    const seq = ++loadSeq;
    gifSrc = null;
    stripSrc = null;
    stripImg = null;
    loading = true;
    const action = object.actions.find((a) => a.id === actionId);
    if (!action) {
      loading = false;
      return;
    }
    let found: string | null = null;
    if (action.files.includes('preview.gif')) {
      found = await storage.getActionAsset(object.id, actionId, 'preview.gif');
      if (seq === loadSeq && found) {
        gifSrc = found;
        loading = false;
        return;
      }
    }
    if (action.files.includes('strip.png')) {
      found = await storage.getActionAsset(object.id, actionId, 'strip.png');
      if (seq === loadSeq && found) {
        stripSrc = found;
        frame = 0;
        playing = true;
        loading = false;
        return;
      }
    }
    if (seq === loadSeq) loading = false;
  }

  $effect(() => {
    if (!object.actions.some((a) => a.id === selectedId)) {
      selectedId = object.actions[0]?.id ?? '';
    }
  });

  $effect(() => {
    const id = selectedId;
    if (id) void loadPreview(id);
  });

  $effect(() => {
    const src = stripSrc;
    stripImg = null;
    if (!src) return;
    const img = new Image();
    let alive = true;
    img.onload = () => { if (alive) stripImg = img; };
    img.src = src;
    return () => { alive = false; img.onload = null; };
  });

  $effect(() => {
    const img = stripImg; const cv = canvasEl; const action = selectedAction; const fr = frame;
    if (!img || !cv || !action) return;
    const ctx = cv.getContext('2d');
    if (!ctx) return;
    const n = Math.max(1, action.frames || 1);
    ctx.imageSmoothingEnabled = false;
    ctx.clearRect(0, 0, 256, 256);
    ctx.drawImage(img, (fr % n) * FRAME_STRIDE, 0, FRAME_SIZE, FRAME_SIZE, 0, 0, 256, 256);
  });

  $effect(() => {
    const action = selectedAction; const play = playing;
    if (!stripSrc || !action || !play) return;
    const n = Math.max(1, action.frames || 1);
    const id = window.setInterval(() => { frame = (frame + 1) % n; }, Math.max(40, action.frameMs || 70));
    return () => window.clearInterval(id);
  });

  function step(delta: number): void {
    if (!selectedAction) return;
    playing = false;
    const n = Math.max(1, selectedAction.frames || 1);
    frame = (frame + delta + n) % n;
  }
</script>

<svelte:window onkeydown={(e) => { if (e.key === 'Escape') onClose(); }} />

<div class="overlay" role="presentation" onclick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
  <div class="modal" role="dialog" aria-modal="true" aria-label={object.name}>
    <header>
      <div class="ptitle">
        <b>{object.name}</b>
        <small>{object.prompt || t('library.promptEmpty')}</small>
      </div>
      <button class="close" onclick={onClose} aria-label={t('library.previewClose')}>×</button>
    </header>

    <div class="pbody">
      <div class="pstage">
        {#if loading}
          <span class="pstate">{t('library.previewLoading')}</span>
        {:else if gifSrc}
          <img class="gif" src={gifSrc} alt={selectedAction ? displayAction(selectedAction) : object.name} />
        {:else if stripSrc}
          <canvas bind:this={canvasEl} width="256" height="256"></canvas>
        {:else if object.actions.length === 0 && object.thumbSrc}
          <img class="gif" src={object.thumbSrc} alt={object.name} />
        {:else}
          <span class="pstate">{t('library.previewNone')}</span>
        {/if}
      </div>

      <div class="pinfo">
        <div class="pactions">
          {#each object.actions as a (a.id)}
            <button
              class={`achip${a.id === selectedId ? ' on' : ''}`}
              onclick={() => (selectedId = a.id)}
              aria-pressed={a.id === selectedId}
            >{displayAction(a)}</button>
          {/each}
        </div>

        {#if stripSrc && !loading}
          <div class="pcontrols">
            <button class="pbtn" onclick={() => step(-1)} aria-label={t('preview.prev')} title={t('preview.prev')}>‹</button>
            <button class="pbtn wide" onclick={() => (playing = !playing)}>{playing ? t('preview.pause') : t('preview.play')}</button>
            <button class="pbtn" onclick={() => step(1)} aria-label={t('preview.next')} title={t('preview.next')}>›</button>
            <span class="pcounter mono">{frame + 1}/{selectedAction?.frames ?? 1}</span>
          </div>
        {/if}

        {#if selectedAction}
          <div class="pmeta">
            <b>{displayAction(selectedAction)}</b>
            <small class="mono">{t('library.actionMeta', { frames: selectedAction.frames, duration: selectedAction.durationMs })}</small>
          </div>
          {#if deleteError}<div class="alert" role="alert">{deleteError}</div>{/if}
          {#if storage.mode === 'tauri'}
            <div class="pbtns">
              <button class="ghost" onclick={() => storage.reveal(actionDir(selectedAction))}>{t('library.previewOpenAction')}</button>
              <button class="ghost" onclick={() => storage.reveal(object.dir)}>{t('library.previewOpenObject')}</button>
            </div>
            <div class="pclear">
              {#if confirmingClear}
                <span class="confirm-txt">{t('library.clearActionConfirm')}</span>
                <button class="ghost danger solid" onclick={removeSelectedAction} disabled={deleting}>{t('library.clearConfirm')}</button>
                <button class="ghost" onclick={() => (confirmingClear = false)} disabled={deleting}>{t('library.clearCancel')}</button>
              {:else}
                <button class="ghost danger" onclick={() => (confirmingClear = true)}>{t('library.clearAction')}</button>
              {/if}
            </div>
          {/if}
        {:else if object.actions.length === 0}
          <div class="pmeta">
            <b>{object.name}</b>
            <small>{object.prompt || t('library.promptEmpty')}</small>
          </div>
          {#if storage.mode === 'tauri'}
            <div class="pbtns">
              <button class="ghost" onclick={() => storage.reveal(object.dir)}>{t('library.previewOpenObject')}</button>
            </div>
          {/if}
        {/if}
      </div>
    </div>
  </div>
</div>

<style>
  .overlay {
    position: fixed;
    inset: 0;
    z-index: 100;
    background: rgba(18, 24, 17, 0.34);
    backdrop-filter: blur(2px);
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 16px;
  }
  .modal {
    width: min(720px, calc(100vw - 32px));
    max-height: calc(100vh - 32px);
    overflow: auto;
    background: var(--surface);
    border-radius: 18px;
    box-shadow: 0 20px 60px rgba(15, 22, 14, 0.24);
    padding: 16px;
    display: flex;
    flex-direction: column;
    gap: 14px;
  }
  header { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; }
  .ptitle { min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  .ptitle b { font-size: 15px; font-weight: 700; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .ptitle small { color: var(--muted); font-size: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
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
  .close:hover { background: var(--panel); color: var(--ink); border-color: var(--line-strong); }

  .pbody { display: grid; grid-template-columns: 256px minmax(0, 1fr); gap: 18px; align-items: start; }
  .pstage {
    width: 256px;
    height: 256px;
    border-radius: 16px;
    overflow: hidden;
    background: repeating-conic-gradient(#eef0ed 0% 25%, #dfe4de 0% 50%) 50% / 24px 24px;
    box-shadow: inset 0 0 0 1px var(--line);
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 0;
  }
  .pstage canvas { width: 256px; height: 256px; display: block; image-rendering: pixelated; }
  .gif { width: 256px; height: 256px; object-fit: contain; image-rendering: pixelated; }
  .pstate { padding: 14px; text-align: center; color: var(--muted); font-size: 12px; line-height: 1.5; }

  .pinfo { min-width: 0; display: flex; flex-direction: column; gap: 10px; padding-top: 2px; }
  .pactions { display: flex; flex-wrap: wrap; gap: 6px; }
  .achip {
    border: 0;
    background: var(--panel);
    color: var(--ink-2);
    border-radius: 999px;
    height: 29px;
    padding: 0 12px;
    font-size: 12.5px;
    transition: background 0.14s ease, box-shadow 0.14s ease;
  }
  .achip:hover { background: var(--panel-2); color: var(--ink); }
  .achip.on { background: var(--accent-soft); color: var(--ink); font-weight: 650; box-shadow: inset 0 0 0 1px #bfe36f; }
  .pcontrols { display: flex; align-items: center; gap: 5px; }
  .pbtn {
    border: 1px solid var(--line);
    background: var(--surface);
    border-radius: 8px;
    height: 30px;
    min-width: 30px;
    padding: 0 8px;
    font-size: 13px;
    color: var(--ink-2);
  }
  .pbtn:hover { background: var(--panel); border-color: var(--line-strong); }
  .pbtn.wide { padding: 0 11px; font-size: 12px; }
  .pcounter { margin-left: auto; color: var(--muted); font-size: 11px; }
  .pmeta { display: flex; flex-direction: column; gap: 2px; }
  .pmeta b { font-size: 13.5px; font-weight: 650; }
  .pmeta small { color: var(--muted); font-size: 11px; }
  .pbtns { display: flex; flex-wrap: wrap; gap: 6px; }
  .pclear { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
  .confirm-txt { font-size: 11.5px; color: var(--muted); }
  :global(.ghost.danger) { color: var(--danger); }
  :global(.ghost.danger:hover:not(:disabled)) { background: var(--danger-soft); border-color: #e6b8ae; }
  :global(.ghost.danger.solid) { background: var(--danger); border-color: var(--danger); color: #fff; }

  @media (max-width: 640px) {
    .pbody { grid-template-columns: minmax(0, 1fr); justify-items: center; }
    .pinfo { width: 100%; }
  }
</style>
