<script lang="ts">
  import { tick } from 'svelte';
  import AssetRefineModal from './AssetRefineModal.svelte';
  import ObjectPreview from './ObjectPreview.svelte';
  import { actionName, errorText, i18n, packTypeLabel, t } from '../i18n.svelte';
  import { storage } from '../storage';
  import type { ObjectAction, ObjectRecord, PackRecord, PackType, StoragePaths } from '../types';
  import { PACK_TYPES } from '../types';

  let { refreshKey = 0, onGoCreate, onGenerateMotion }: {
    refreshKey?: number;
    onGoCreate?: () => void;
    onGenerateMotion?: (object: ObjectRecord) => void;
  } = $props();
  let list = $state<ObjectRecord[]>([]);
  let packs = $state<PackRecord[]>([]);
  let paths = $state<StoragePaths | null>(null);
  let loading = $state(true);
  let filter = $state<'all' | 'packs' | 'singles'>('all');
  let expandedPacks = $state<Record<string, boolean>>({});
  let preview = $state<ObjectRecord | null>(null);
  let refineObject = $state<ObjectRecord | null>(null);
  let pendingClear = $state<ObjectRecord | null>(null);
  let clearing = $state(false);
  let error = $state('');
  let editingId = $state<string | null>(null);
  let editName = $state('');
  let renaming = $state(false);
  let nameInputEl = $state<HTMLInputElement | null>(null);

  async function load(): Promise<void> {
    loading = true;
    try {
      const [objects, packRows, storagePaths] = await Promise.all([
        storage.listObjects(),
        storage.listPacks().catch(() => [] as PackRecord[]),
        storage.paths().catch(() => null),
      ]);
      list = objects;
      packs = packRows;
      paths = storagePaths;
    } catch {
      list = [];
      packs = [];
    } finally {
      loading = false;
    }
  }

  async function refreshPacks(): Promise<void> {
    try {
      packs = await storage.listPacks();
    } catch {
      // keep previous pack metadata
    }
  }

  $effect(() => { refreshKey; void load(); });

  function packGroupType(obj: ObjectRecord): PackType | string {
    return obj.packType && (PACK_TYPES as readonly string[]).includes(obj.packType)
      ? (obj.packType as PackType)
      : 'item';
  }

  function packTypeGroups(objects: ObjectRecord[]): { type: string; items: ObjectRecord[] }[] {
    return PACK_TYPES.map((type) => ({
      type: type as string,
      items: objects.filter((o) => packGroupType(o) === type),
    })).filter((group) => group.items.length > 0);
  }

  const singleObjects = $derived(list.filter((o) => !o.packId));
  const packGroups = $derived.by(() => {
    const byPack = new Map<string, ObjectRecord[]>();
    for (const object of list) {
      if (!object.packId) continue;
      const items = byPack.get(object.packId) ?? [];
      items.push(object);
      byPack.set(object.packId, items);
    }
    const metaById = new Map(packs.map((pack) => [pack.id, pack]));
    const orderedIds = [
      ...packs.map((pack) => pack.id),
      ...[...byPack.keys()].filter((id) => !metaById.has(id)),
    ];
    const seen = new Set<string>();
    const groups: { pack: PackRecord; objects: ObjectRecord[] }[] = [];
    for (const id of orderedIds) {
      if (seen.has(id)) continue;
      seen.add(id);
      const objects = byPack.get(id) ?? [];
      if (objects.length === 0) continue;
      const pack = metaById.get(id) ?? {
        id,
        name: objects[0]?.packName || id,
        description: '',
        world: '',
        createdAt: objects[0]?.createdAt || '',
        updatedAt: objects[0]?.updatedAt || '',
        dir: '',
        objectCount: objects.length,
      };
      groups.push({ pack, objects });
    }
    return groups;
  });

  function togglePack(id: string): void {
    expandedPacks[id] = !expandedPacks[id];
  }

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

  function handleRefineChanged(rows: ObjectRecord[]): void {
    list = rows;
    if (preview) preview = rows.find((o) => o.id === preview!.id) ?? null;
    void refreshPacks();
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
      if (refineObject?.id === target.id) refineObject = null;
      pendingClear = null;
      void refreshPacks();
    } catch (e) {
      error = errorText(e);
    } finally {
      clearing = false;
    }
  }
</script>

<svelte:window onkeydown={(e) => { if (e.key === 'Escape' && pendingClear && !clearing) pendingClear = null; }} />

{#snippet assetCard(c: ObjectRecord, inPack: boolean)}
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
      {#if inPack && storage.mode === 'tauri'}
        <button class="action-chip add-action refine-action" onclick={() => (refineObject = c)}>
          <svg viewBox="0 0 16 16" aria-hidden="true">
            <path d="M13 3a6 6 0 1 0 1.4 5.6" />
            <path d="M13 3v4h-4" />
          </svg>
          <b>{t('library.refine')}</b>
        </button>
      {/if}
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
{/snippet}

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
    <div class="filter-row">
      <div class="seg" role="group" aria-label={t('library.filter.label')}>
        <button class={`seg-btn${filter === 'all' ? ' on' : ''}`} onclick={() => (filter = 'all')} aria-pressed={filter === 'all'}>
          {t('library.filter.all')} <span class="seg-count">{list.length}</span>
        </button>
        <button class={`seg-btn${filter === 'packs' ? ' on' : ''}`} onclick={() => (filter = 'packs')} aria-pressed={filter === 'packs'}>
          {t('library.filter.packs')} <span class="seg-count">{packGroups.length}</span>
        </button>
        <button class={`seg-btn${filter === 'singles' ? ' on' : ''}`} onclick={() => (filter = 'singles')} aria-pressed={filter === 'singles'}>
          {t('library.filter.singles')} <span class="seg-count">{singleObjects.length}</span>
        </button>
      </div>
    </div>

    {#if filter !== 'singles' && packGroups.length > 0}
      {#if filter === 'all' && singleObjects.length > 0}
        <h2 class="section-title">{t('library.packsTitle')}</h2>
      {/if}
      <ul class="packs-list">
        {#each packGroups as group (group.pack.id)}
          <li class="pack-card">
            <div class="pack-head">
              <div class="pack-covers" aria-hidden="true">
                {#each group.objects.slice(0, 5) as o (o.id)}
                  <div class="cover">{#if o.thumbSrc}<img src={o.thumbSrc} alt="" />{/if}</div>
                {/each}
                {#if group.objects.length > 5}
                  <span class="cover more">+{group.objects.length - 5}</span>
                {/if}
              </div>
              <div class="pack-info">
                <div class="pack-title-row">
                  <b>{group.pack.name}</b>
                  <span class="count-chip">{t('library.pack.assets', { n: group.objects.length })}</span>
                </div>
                {#if group.pack.description}
                  <small class="pack-desc">{group.pack.description}</small>
                {/if}
                {#if group.pack.world}
                  <small class="pack-world" title={group.pack.world}>{t('library.pack.world')}: {group.pack.world}</small>
                {/if}
                <span class="pack-date">{t('library.updated', { date: formatDate(group.pack.updatedAt || group.objects[0]?.updatedAt || '') })}</span>
              </div>
              <div class="pack-actions">
                {#if storage.mode === 'tauri' && group.pack.dir}
                  <button
                    class="icon-btn"
                    onclick={() => storage.reveal(group.pack.dir)}
                    aria-label={t('library.pack.openFolder')}
                    title={t('library.pack.openFolder')}
                  >
                    <svg viewBox="0 0 24 24" aria-hidden="true">
                      <path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Z" />
                    </svg>
                  </button>
                {/if}
                <button
                  class="ghost pack-toggle"
                  onclick={() => togglePack(group.pack.id)}
                  aria-expanded={!!expandedPacks[group.pack.id]}
                >
                  {expandedPacks[group.pack.id] ? t('library.pack.close') : t('library.pack.open')}
                </button>
              </div>
            </div>
            {#if expandedPacks[group.pack.id]}
              <div class="pack-assets">
                {#each packTypeGroups(group.objects) as typeGroup (typeGroup.type)}
                  <section class="pack-type-group">
                    <header class="pack-type-head">
                      <h3>{packTypeLabel(typeGroup.type)}</h3>
                      <span>{typeGroup.items.length}</span>
                    </header>
                    <ul class="objects">
                      {#each typeGroup.items as c (c.id)}
                        {@render assetCard(c, true)}
                      {/each}
                    </ul>
                  </section>
                {/each}
              </div>
            {/if}
          </li>
        {/each}
      </ul>
    {/if}

    {#if filter !== 'packs' && singleObjects.length > 0}
      {#if filter === 'all' && packGroups.length > 0}
        <h2 class="section-title">{t('library.singlesTitle')}</h2>
      {/if}
      <ul class="objects">
        {#each singleObjects as c (c.id)}
          {@render assetCard(c, false)}
        {/each}
      </ul>
    {/if}

    {#if filter === 'packs' && packGroups.length === 0}
      <div class="empty-line">{t('library.packsEmpty')}</div>
    {:else if filter === 'singles' && singleObjects.length === 0}
      <div class="empty-line">{t('library.singlesEmpty')}</div>
    {/if}
  {/if}
  {#if paths}<div class="path mono">{paths.objects}</div>{/if}
</div>

{#if preview}
  <ObjectPreview object={preview} onClose={() => (preview = null)} onChanged={handlePreviewChanged} />
{/if}

{#if refineObject}
  <AssetRefineModal object={refineObject} onClose={() => (refineObject = null)} onChanged={handleRefineChanged} />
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
  .filter-row { display: flex; align-items: center; justify-content: flex-start; }
  .seg { display: inline-flex; background: var(--panel); border-radius: 10px; padding: 2px; gap: 2px; }
  .seg-btn { border: 0; background: transparent; height: 29px; padding: 0 11px; border-radius: 8px; font-size: 12px; color: var(--muted); display: inline-flex; align-items: center; gap: 5px; }
  .seg-btn:hover { color: var(--ink); }
  .seg-btn.on { background: var(--surface); color: var(--ink); font-weight: 650; box-shadow: 0 1px 2px rgba(20, 30, 15, 0.08); }
  .seg-count { font-size: 10.5px; color: var(--muted); font-variant-numeric: tabular-nums; }
  .section-title { margin: 2px 0 -4px; font-size: 13px; font-weight: 700; color: var(--ink-2); }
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
  .packs-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 10px; }
  .pack-card {
    display: flex;
    flex-direction: column;
    gap: 12px;
    padding: 12px;
    border-radius: 14px;
    background: var(--panel);
  }
  .pack-head { display: flex; align-items: flex-start; gap: 12px; }
  .pack-covers { display: flex; gap: 4px; flex: 0 0 auto; }
  .cover {
    width: 38px;
    height: 38px;
    border-radius: 9px;
    background: var(--surface);
    display: flex;
    align-items: center;
    justify-content: center;
    overflow: hidden;
    border: 1px solid var(--line);
  }
  .cover img { width: 30px; height: 30px; object-fit: contain; }
  .cover.more { font-size: 11px; font-weight: 650; color: var(--muted); background: var(--panel-2); }
  .pack-info { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  .pack-title-row { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; }
  .pack-title-row b { font-size: 14px; font-weight: 700; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .count-chip { font-size: 10.5px; border-radius: 999px; padding: 2px 8px; background: var(--surface); color: var(--ink-2); white-space: nowrap; border: 1px solid var(--line); }
  .pack-desc { color: var(--ink-2); font-size: 12px; line-height: 1.45; }
  .pack-world { color: var(--muted); font-size: 11.5px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .pack-date { color: var(--muted); font-size: 11px; }
  .pack-actions { display: flex; align-items: center; gap: 6px; flex: 0 0 auto; }
  .pack-toggle { height: 30px; }
  .pack-assets { display: flex; flex-direction: column; gap: 12px; border-top: 1px solid var(--line); padding-top: 12px; }
  .pack-type-group { display: flex; flex-direction: column; gap: 6px; }
  .pack-type-head { display: flex; align-items: baseline; gap: 6px; padding: 0 2px; }
  .pack-type-head h3 { margin: 0; font-size: 12px; font-weight: 650; color: var(--ink-2); }
  .pack-type-head span { font-size: 10.5px; color: var(--muted); }
  .objects { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 10px; }
  .object {
    display: flex;
    flex-direction: column;
    gap: 10px;
    padding: 11px 12px;
    border-radius: 14px;
    background: var(--panel);
  }
  .pack-assets .object { background: var(--surface); border: 1px solid var(--line); }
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
  .pack-assets .thumb { background: var(--panel); }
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
  .pack-assets .action-chip { background: var(--panel); }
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
  .action-chip.add-action svg { width: 12px; height: 12px; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; }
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

  @media (max-width: 720px) {
    .pack-head { flex-wrap: wrap; }
    .pack-actions { width: 100%; justify-content: flex-end; }
  }
</style>
