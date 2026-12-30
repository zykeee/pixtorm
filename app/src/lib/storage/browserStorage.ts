import type { ObjectAction, ObjectRecord, PackRecord, StoragePaths } from '../types';
import {
  buildSheetJson,
  exportFileName,
  exportMime,
  fetchBase64,
  fetchBytes,
  type ExportRequest,
  type LibraryRequest,
  type PreviewAssetFile,
  type SavedExport,
  type SavedPack,
  type SavePackRequest,
  type StorageClient,
  type UpdateObjectSourceRequest,
} from './types';

const OBJECTS_KEY = 'pixtorm.objects.v1';
const PACKS_KEY = 'pixtorm.packs.v1';
const LEGACY_OBJECTS_KEY = 'autorig.objects.v1';
const LEGACY_CHARACTERS_KEY = 'autorig.characters.v1';

function hashHex(text: string, len: number): string {
  let hash = 2166136261;
  for (let i = 0; i < text.length; i++) {
    hash ^= text.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }
  return (hash >>> 0).toString(16).padStart(8, '0').slice(0, len);
}

function slug(text: string, fallback: string): string {
  const words = text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .split('-')
    .filter(Boolean)
    .slice(0, 4);
  return words.length ? words.join('-').slice(0, 40) : fallback;
}

function actionIdFor(actionKey: string, action: string): string {
  const key = actionKey.replace(/[^a-zA-Z0-9_-]/g, '').slice(0, 80);
  if (!key || key.toLowerCase() === 'custom') {
    return `custom-${slug(action, 'action')}-${hashHex(action, 4)}`;
  }
  return key;
}

/** Browser-only fallback: downloads the file and keeps objects in localStorage. */
export class BrowserStorage implements StorageClient {
  readonly mode = 'browser' as const;

  async paths(): Promise<StoragePaths> {
    return {
      root: '~/.pixtorm/',
      assets: '~/.pixtorm/assets/',
      objects: '~/.pixtorm/assets/objects/',
      models: '~/.pixtorm/models/',
      cache: '~/.pixtorm/cache/',
    };
  }

  async listObjects(): Promise<ObjectRecord[]> {
    return this.readObjects().sort((a, b) => (a.updatedAt < b.updatedAt ? 1 : -1));
  }

  async renameObject(objectId: string, name: string): Promise<ObjectRecord[]> {
    const next = name.trim();
    if (!next) throw new Error('Name cannot be empty.');
    const rows = this.readObjects().map((o) => (o.id === objectId ? { ...o, name: next } : o));
    this.writeObjects(rows);
    return this.listObjects();
  }

  async deleteObject(objectId: string): Promise<ObjectRecord[]> {
    const next = this.readObjects().filter((o) => o.id !== objectId);
    this.writeObjects(next);
    return this.listObjects();
  }

  async deleteAction(objectId: string, actionId: string): Promise<ObjectRecord[]> {
    const next = this.readObjects()
      .map((o) => (o.id === objectId ? { ...o, actions: o.actions.filter((a) => a.id !== actionId) } : o))
      .filter((o) => o.actions.length > 0);
    this.writeObjects(next);
    return this.listObjects();
  }

  async saveExport(req: ExportRequest): Promise<SavedExport> {
    const filename = exportFileName(req.kind);
    let blob: Blob;
    if (req.kind === 'sheet') {
      blob = new Blob([JSON.stringify(buildSheetJson(req), null, 2)], {
        type: exportMime(req.kind),
      });
    } else {
      const src = req.kind === 'gif' ? req.gifSrc : req.stripSrc;
      const { bytes, mime } = await fetchBytes(src);
      blob = new Blob([bytes], { type: mime || exportMime(req.kind) });
    }
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 4000);

    const { object, actionId, files } = await this.upsertRecord(req, [filename]);
    return {
      objectId: object.id,
      actionId,
      dir: `${object.dir}actions/${actionId}/ (browser downloads)`,
      files,
      savedFile: filename,
      message: `Browser preview mode: downloaded ${filename} and recorded the object in the local Library (localStorage). Desktop saves to ~/.pixtorm/assets/objects/${object.id}/actions/${actionId}/.`,
      mode: 'browser',
    };
  }

  async saveToLibrary(req: LibraryRequest): Promise<SavedExport> {
    const { object, actionId, files } = await this.upsertRecord(req, ['strip.png', 'sheet.json', 'preview.gif']);
    return {
      objectId: object.id,
      actionId,
      dir: `${object.dir}actions/${actionId}/`,
      files,
      savedFile: 'strip.png',
      message: `Browser preview mode: recorded object ${object.id} in the local Library (localStorage).`,
      mode: 'browser',
    };
  }

  private async upsertRecord(
    req: LibraryRequest,
    addedFiles: string[],
  ): Promise<{ object: ObjectRecord; actionId: string; files: string[] }> {
    const thumbSrc = await fetchBase64(req.sourceSrc)
      .then((b64) => `data:image/png;base64,${b64}`)
      .catch(() => undefined);

    const seed = req.spriteId || req.prompt;
    const objectId = `${slug(req.prompt, 'object')}-${hashHex(seed, 6)}`;
    const actionId = actionIdFor(req.actionKey, req.action);
    const list = this.readObjects();
    const targetId = req.objectId.trim();
    const existing = list.find(
      (o) =>
        o.id === objectId ||
        (targetId && o.id === targetId) ||
        (req.spriteId && o.spriteId === req.spriteId),
    );
    const object: ObjectRecord = existing ?? {
      id: objectId,
      name: objectId,
      prompt: req.prompt,
      spriteId: req.spriteId,
      category: req.category,
      view: req.view,
      createdAt: req.createdAt,
      updatedAt: req.createdAt,
      dir: `browser-downloads/objects/${objectId}/`,
      thumbSrc,
      actions: [],
    };
    object.prompt = req.prompt || object.prompt;
    object.updatedAt = req.createdAt;
    object.thumbSrc = thumbSrc ?? object.thumbSrc;
    if (!object.category && req.category) object.category = req.category;
    if (!object.view && req.view) object.view = req.view;
    const previous = object.actions.find((a) => a.id === actionId);
    const files = Array.from(new Set([...(previous?.files ?? []), ...addedFiles]));
    const action: ObjectAction = {
      id: actionId,
      action: req.action,
      actionKey: req.actionKey,
      custom: req.custom,
      frames: req.frames,
      durationMs: req.durationMs,
      frameMs: req.frameMs,
      createdAt: previous?.createdAt ?? req.createdAt,
      updatedAt: req.createdAt,
      files,
    };
    object.actions = [action, ...object.actions.filter((a) => a.id !== actionId)];
    this.writeObjects([object, ...list.filter((o) => o.id !== object.id)]);
    return { object, actionId, files };
  }

  async reveal(_path: string): Promise<boolean> {
    return false;
  }

  async savePack(req: SavePackRequest): Promise<SavedPack> {
    const createdAt = req.createdAt || new Date().toISOString();
    const packId = `pack-${slug(req.name, 'pack')}-${hashHex(`${req.name}|${req.world}|${createdAt}`, 6)}`;
    const thumbs = await Promise.all(
      req.assets.map((asset) =>
        fetchBase64(asset.sourceSrc)
          .then((b64) => `data:image/png;base64,${b64}`)
          .catch(() => undefined),
      ),
    );
    const list = this.readObjects();
    const objectIds: string[] = [];
    const newObjects: ObjectRecord[] = req.assets.map((asset, index) => {
      const objectId = `${packId}-${slug(asset.name || asset.id, 'asset')}-${hashHex(`${asset.id}|${index}`, 4)}`;
      objectIds.push(objectId);
      return {
        id: objectId,
        name: asset.name || asset.id,
        prompt: asset.prompt,
        spriteId: asset.spriteId,
        category: asset.category,
        view: asset.view,
        createdAt,
        updatedAt: createdAt,
        dir: `browser-downloads/objects/${objectId}/`,
        thumbSrc: thumbs[index],
        actions: [],
        packId,
        packName: req.name,
        packType: asset.packType,
      };
    });
    this.writeObjects([...newObjects, ...list]);
    const pack: PackRecord = {
      id: packId,
      name: req.name,
      description: req.description,
      world: req.world,
      createdAt,
      updatedAt: createdAt,
      dir: `browser-downloads/packs/${packId}/`,
      objectCount: newObjects.length,
    };
    this.writePacks([pack, ...this.readPacks().filter((p) => p.id !== packId)]);
    return {
      packId,
      objectIds,
      dir: pack.dir,
      count: newObjects.length,
      message: `Browser preview mode: recorded pack ${packId} (${newObjects.length} assets) in localStorage.`,
      mode: 'browser',
    };
  }

  async listPacks(): Promise<PackRecord[]> {
    const objects = this.readObjects();
    return this.readPacks()
      .map((pack) => ({
        ...pack,
        objectCount: objects.filter((o) => o.packId === pack.id).length,
      }))
      .sort((a, b) => (a.updatedAt < b.updatedAt ? 1 : -1));
  }

  async updateObjectSource(req: UpdateObjectSourceRequest): Promise<ObjectRecord[]> {
    const thumbSrc = await fetchBase64(req.sourceSrc)
      .then((b64) => `data:image/png;base64,${b64}`)
      .catch(() => undefined);
    const updatedAt = new Date().toISOString();
    const rows = this.readObjects().map((o) => {
      if (o.id !== req.objectId) return o;
      return {
        ...o,
        prompt: req.prompt?.trim() || o.prompt,
        view: req.view?.trim() || o.view,
        spriteId: req.spriteId?.trim() || o.spriteId,
        thumbSrc: thumbSrc ?? o.thumbSrc,
        updatedAt,
      };
    });
    this.writeObjects(rows);
    const touched = rows.find((o) => o.id === req.objectId);
    if (touched?.packId) {
      const packs = this.readPacks().map((p) =>
        p.id === touched.packId ? { ...p, updatedAt } : p,
      );
      this.writePacks(packs);
    }
    return this.listObjects();
  }

  async getActionAsset(
    _objectId: string,
    _actionId: string,
    _file: PreviewAssetFile,
  ): Promise<string | null> {
    return null;
  }

  private readObjects(): ObjectRecord[] {
    try {
      const raw =
        localStorage.getItem(OBJECTS_KEY) ??
        localStorage.getItem(LEGACY_OBJECTS_KEY) ??
        localStorage.getItem(LEGACY_CHARACTERS_KEY);
      if (!raw) return [];
      const parsed = JSON.parse(raw);
      return Array.isArray(parsed) ? (parsed as ObjectRecord[]) : [];
    } catch {
      return [];
    }
  }

  private writeObjects(records: ObjectRecord[]): void {
    localStorage.setItem(OBJECTS_KEY, JSON.stringify(records));
    localStorage.removeItem(LEGACY_OBJECTS_KEY);
    localStorage.removeItem(LEGACY_CHARACTERS_KEY);
  }

  private readPacks(): PackRecord[] {
    try {
      const raw = localStorage.getItem(PACKS_KEY);
      if (!raw) return [];
      const parsed = JSON.parse(raw);
      return Array.isArray(parsed) ? (parsed as PackRecord[]) : [];
    } catch {
      return [];
    }
  }

  private writePacks(records: PackRecord[]): void {
    localStorage.setItem(PACKS_KEY, JSON.stringify(records));
  }
}
