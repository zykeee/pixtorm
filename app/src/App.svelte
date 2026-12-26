<script lang="ts">
  import CreateView from './lib/components/CreateView.svelte';
  import LibraryView from './lib/components/LibraryView.svelte';
  import ModelsView from './lib/components/ModelsView.svelte';
  import { engine } from './lib/engine';
  import { i18n, setLocale, t } from './lib/i18n.svelte';
  import type { EngineStatus, ObjectRecord, ViewId } from './lib/types';

  let view = $state<ViewId>('create');
  let libraryTick = $state(0);
  let createFocusTick = $state(0);
  let attachRequest = $state<{ object: ObjectRecord; nonce: number } | null>(null);
  let attachSeq = 0;
  let status = $state<EngineStatus | null>(null);

  const nav: { id: ViewId; key: 'nav.create' | 'nav.library' | 'nav.models' }[] = [
    { id: 'create', key: 'nav.create' },
    { id: 'library', key: 'nav.library' },
    { id: 'models', key: 'nav.models' },
  ];

  const engineLabel = 'Pixtorm Engine';
  const isWorker = $derived(status?.connected === true && status?.kind === 'worker');
  const isMac = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);


  function go(next: ViewId): void {
    if (next === 'create') createFocusTick += 1;
    view = next;
  }

  function generateMotionFor(object: ObjectRecord): void {
    attachSeq += 1;
    attachRequest = { object, nonce: attachSeq };
    go('create');
  }

  function handleShortcut(e: KeyboardEvent): void {
    if (e.isComposing || e.altKey || e.shiftKey || !(e.metaKey || e.ctrlKey)) return;
    const map: Record<string, ViewId> = { '1': 'create', '2': 'library', '3': 'models' };
    const next = map[e.key];
    if (!next) return;
    e.preventDefault();
    go(next);
  }

  $effect(() => {
    engine.status().then((s) => (status = s)).catch(() => (status = null));
  });
</script>

<svelte:window onkeydown={handleShortcut} />

<div class="shell">
  <aside class="side">
    <div class="brand">
      <span class="mark" aria-hidden="true"><i></i><i></i><i></i><i></i></span>
      <b>Pixtorm</b>
    </div>

    <nav>
      {#each nav as item, i (item.id)}
        <button
          class={`nav${view === item.id ? ' on' : ''}`}
          onclick={() => go(item.id)}
          aria-current={view === item.id ? 'page' : undefined}
        >
          <span class="ico" aria-hidden="true">
            {#if item.id === 'create'}
              <svg viewBox="0 0 16 16"><rect x="7" y="2" width="2" height="12" /><rect x="2" y="7" width="12" height="2" /></svg>
            {:else if item.id === 'library'}
              <svg viewBox="0 0 16 16"><rect x="2" y="2" width="5" height="5" /><rect x="9" y="2" width="5" height="5" /><rect x="2" y="9" width="5" height="5" /><rect x="9" y="9" width="5" height="5" /></svg>
            {:else}
              <svg viewBox="0 0 16 16"><rect x="2" y="2" width="12" height="2" /><rect x="2" y="12" width="12" height="2" /><rect x="2" y="4" width="2" height="8" /><rect x="12" y="4" width="2" height="8" /><rect x="6" y="6" width="4" height="4" /></svg>
            {/if}
          </span>
          <span class="label">{t(item.key)}</span>
          <span class="shortcut" aria-hidden="true">
            <span class="mod">{isMac ? '⌘' : 'Ctrl'}</span><span class="key">{i + 1}</span>
          </span>
        </button>
      {/each}
    </nav>

    <div class="side-foot">
      <div class="lang" role="group" aria-label={t('lang.label')}>
        <button class={i18n.locale === 'zh' ? 'on' : ''} aria-pressed={i18n.locale === 'zh'} onclick={() => setLocale('zh')}>中文</button>
        <button class={i18n.locale === 'en' ? 'on' : ''} aria-pressed={i18n.locale === 'en'} onclick={() => setLocale('en')}>EN</button>
      </div>
      <button class="engine" onclick={() => (view = 'models')} title={t('engine.tip')}>
        <span class={`dot${isWorker ? ' ok' : ''}`}></span>
        <span class="engine-name">{engineLabel}</span>
      </button>
    </div>
  </aside>

  <main>
    <div class="view" hidden={view !== 'create'}>
      <CreateView
        active={view === 'create'}
        focusTick={createFocusTick}
        attachRequest={attachRequest}
        onExported={() => (libraryTick += 1)}
        onOpenLibrary={() => (view = 'library')}
      />
    </div>
    <div class="view" hidden={view !== 'library'}>
      <LibraryView
        refreshKey={libraryTick}
        onGoCreate={() => go('create')}
        onGenerateMotion={generateMotionFor}
      />
    </div>
    <div class="view" hidden={view !== 'models'}>
      <ModelsView />
    </div>
  </main>
</div>

<style>
  .shell { display: grid; grid-template-columns: 208px minmax(0, 1fr); height: 100vh; overflow: hidden; }
  .side {
    background: var(--side);
    border-right: 1px solid var(--line);
    padding: 16px 10px 10px;
    display: flex;
    flex-direction: column;
    gap: 18px;
    min-width: 0;
  }
  .brand { display: flex; align-items: center; gap: 9px; padding: 2px 8px; font-size: 18px; letter-spacing: -0.02em; }
  .brand b { font-weight: 750; }
  .mark { width: 22px; height: 22px; display: grid; grid-template-columns: 1fr 1fr; gap: 2px; flex: 0 0 auto; }
  .mark i { display: block; border-radius: 1.5px; background: var(--accent); }
  .mark i:nth-child(2) { background: #f0b23c; }
  .mark i:nth-child(3) { background: var(--ink); }
  .mark i:nth-child(4) { background: var(--accent); }

  nav { display: flex; flex-direction: column; gap: 3px; }
  .nav {
    display: flex;
    align-items: center;
    gap: 10px;
    width: 100%;
    height: 38px;
    padding: 0 11px;
    border: 0;
    border-radius: 10px;
    background: transparent;
    color: var(--ink-2);
    font-size: 14px;
    text-align: left;
    transition: background 0.14s ease, color 0.14s ease;
  }
  .nav:hover { background: var(--panel-2); color: var(--ink); }
  .nav.on { background: var(--accent); color: var(--accent-ink); font-weight: 650; }
  .ico { width: 18px; height: 18px; display: inline-flex; align-items: center; justify-content: center; flex: 0 0 auto; }
  .ico svg { width: 16px; height: 16px; fill: currentColor; shape-rendering: crispEdges; }
  .shortcut {
    margin-left: auto;
    width: 34px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 3px;
    font-family: ui-monospace, SFMono-Regular, Menlo, "SF Mono", monospace;
    font-size: 10px;
    font-weight: 500;
    color: var(--muted);
  }
  .shortcut .mod, .shortcut .key { display: inline-block; line-height: 1; }
  .nav.on .shortcut { color: var(--accent-ink); opacity: 0.65; }

  .side-foot { margin-top: auto; display: flex; flex-direction: column; gap: 6px; }
  .lang { display: inline-flex; align-self: flex-start; background: var(--panel-2); border-radius: 9px; padding: 2px; gap: 2px; }
  .lang button { border: 0; background: transparent; height: 26px; padding: 0 10px; border-radius: 7px; font-size: 12px; color: var(--muted); }
  .lang button:hover { color: var(--ink); }
  .lang button.on { background: var(--surface); color: var(--ink); font-weight: 650; box-shadow: 0 1px 2px rgba(20, 30, 15, 0.08); }
  .engine {
    display: flex;
    align-items: center;
    gap: 7px;
    width: 100%;
    border: 0;
    background: transparent;
    padding: 7px 8px;
    border-radius: 9px;
    color: var(--ink-2);
    font-size: 12px;
    text-align: left;
  }
  .engine:hover { background: var(--panel-2); color: var(--ink); }
  .dot { width: 7px; height: 7px; border-radius: 50%; background: #d6a338; flex: 0 0 auto; }
  .dot.ok { background: #4f9a3d; }
  .engine-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

  main { overflow-y: auto; min-width: 0; background: var(--surface); }
  .view[hidden] { display: none; }

  @media (max-width: 860px) {
    .shell { grid-template-columns: 1fr; grid-template-rows: auto minmax(0, 1fr); }
    .side {
      flex-direction: row;
      align-items: center;
      gap: 10px;
      padding: 9px 12px;
      border-right: 0;
      border-bottom: 1px solid var(--line);
    }
    .brand { padding: 0 2px; font-size: 16px; }
    nav { flex-direction: row; }
    .nav { width: auto; padding: 0 10px; height: 34px; }
    .shortcut { display: none; }
    .side-foot { margin-top: 0; margin-left: auto; flex-direction: row; align-items: center; }
    .engine { width: auto; max-width: 150px; }
  }
  @media (max-width: 620px) {
    .brand b, .nav .label { display: none; }
    .shortcut { display: none; }
    .nav { padding: 0 9px; }
    .engine { display: none; }
  }
</style>
