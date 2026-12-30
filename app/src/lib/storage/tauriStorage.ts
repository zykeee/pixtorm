import type { ObjectRecord, PackRecord, StoragePaths } from '../types';
import {
  buildSheetJson,
  exportFileName,
  fetchBase64,
  type ExportRequest,
  type LibraryRequest,
  type PreviewAssetFile,
  type SavedExport,
  type SavedPack,
  type SavePackRequest,
  type StorageClient,
  type UpdateObjectSourceRequest,
} from './types';

interface RustObjectRecord extends ObjectRecord {
  thumb_b64?: string | null;
}

interface RustSavedExport {
  object_id: string;
  action_id: string;
  dir: string;
  files: string[];
  saved_file: string;
  message: string;
}

interface RustPackRow {
  id: string;
  name: string;
  description: string;
  world: string;
  createdAt: string;
  updatedAt: string;
  dir: string;
  object_count: number;
}

interface RustSavedPack {
  pack_id: string;
  object_ids: string[];
  dir: string;
  count: number;
  message: string;
}

/** Desktop storage: every file write goes through Rust into ~/.pixtorm/. */
export class TauriStorage implements StorageClient {
  readonly mode = 'tauri' as const;

  private async invoke<T>(cmd: string, args?: Record<string, unknown>): Promise<T> {
    const { invoke } = await import('@tauri-apps/api/core');
    return invoke<T>(cmd, args);
  }

  paths(): Promise<StoragePaths> {
    return this.invoke<StoragePaths>('storage_paths');
  }

  private mapRows(rows: RustObjectRecord[]): ObjectRecord[] {
    return rows.map(({ thumb_b64, ...row }) => ({
      ...row,
      thumbSrc: thumb_b64 ? `data:image/png;base64,${thumb_b64}` : undefined,
    }));
  }

  async listObjects(): Promise<ObjectRecord[]> {
    const rows = await this.invoke<RustObjectRecord[]>('list_objects');
    return this.mapRows(rows);
  }

  async renameObject(objectId: string, name: string): Promise<ObjectRecord[]> {
    const rows = await this.invoke<RustObjectRecord[]>('rename_object', { objectId, name });
    return this.mapRows(rows);
  }

  async deleteObject(objectId: string): Promise<ObjectRecord[]> {
    const rows = await this.invoke<RustObjectRecord[]>('delete_object', { objectId });
    return this.mapRows(rows);
  }

  async deleteAction(objectId: string, actionId: string): Promise<ObjectRecord[]> {
    const rows = await this.invoke<RustObjectRecord[]>('delete_action', { objectId, actionId });
    return this.mapRows(rows);
  }

  async saveExport(req: ExportRequest): Promise<SavedExport> {
    const sourcePngB64 = await fetchBase64(req.sourceSrc);
    const payload: Record<string, unknown> = {
      created_at: req.createdAt,
      kind: req.kind,
      sprite_id: req.spriteId,
      prompt: req.prompt,
      action: req.action,
      action_key: req.actionKey,
      frames: req.frames,
      duration_ms: req.durationMs,
      frame_ms: req.frameMs,
      custom: req.custom,
      source_png_b64: sourcePngB64,
    };
    if (req.kind === 'strip') {
      payload.strip_png_b64 = await fetchBase64(req.stripSrc);
    } else if (req.kind === 'gif') {
      payload.gif_b64 = await fetchBase64(req.gifSrc);
    } else {
      payload.sheet_json = buildSheetJson(req);
    }
    const res = await this.invoke<RustSavedExport>('save_export', { payload });
    return {
      objectId: res.object_id,
      actionId: res.action_id,
      dir: res.dir,
      files: res.files,
      savedFile: res.saved_file,
      message: res.message,
      mode: 'tauri',
    };
  }

  async saveToLibrary(req: LibraryRequest): Promise<SavedExport> {
    const [sourcePngB64, stripPngB64, gifB64] = await Promise.all([
      fetchBase64(req.sourceSrc),
      fetchBase64(req.stripSrc),
      fetchBase64(req.gifSrc),
    ]);
    const payload: Record<string, unknown> = {
      created_at: req.createdAt,
      kind: 'library',
      sprite_id: req.spriteId,
      object_id: req.objectId,
      category: req.category ?? '',
      view: req.view ?? '',
      prompt: req.prompt,
      action: req.action,
      action_key: req.actionKey,
      frames: req.frames,
      duration_ms: req.durationMs,
      frame_ms: req.frameMs,
      custom: req.custom,
      source_png_b64: sourcePngB64,
      strip_png_b64: stripPngB64,
      gif_b64: gifB64,
      sheet_json: buildSheetJson(req),
    };
    const res = await this.invoke<RustSavedExport>('save_export', { payload });
    return {
      objectId: res.object_id,
      actionId: res.action_id,
      dir: res.dir,
      files: res.files,
      savedFile: res.files[0] ?? '',
      message: res.message,
      mode: 'tauri',
    };
  }

  reveal(path: string): Promise<boolean> {
    return this.invoke<boolean>('reveal_path', { path });
  }

  async savePack(req: SavePackRequest): Promise<SavedPack> {
    const assets = await Promise.all(
      req.assets.map(async (asset) => ({
        id: asset.id,
        name: asset.name,
        pack_type: asset.packType,
        category: asset.category,
        view: asset.view,
        prompt: asset.prompt,
        sprite_id: asset.spriteId,
        source_png_b64: await fetchBase64(asset.sourceSrc),
      })),
    );
    const res = await this.invoke<RustSavedPack>('save_pack', {
      payload: {
        name: req.name,
        description: req.description,
        world: req.world,
        created_at: req.createdAt,
        assets,
      },
    });
    return {
      packId: res.pack_id,
      objectIds: res.object_ids,
      dir: res.dir,
      count: res.count,
      message: res.message,
      mode: 'tauri',
    };
  }

  async listPacks(): Promise<PackRecord[]> {
    const rows = await this.invoke<RustPackRow[]>('list_packs');
    return rows.map((row) => ({
      id: row.id,
      name: row.name,
      description: row.description,
      world: row.world,
      createdAt: row.createdAt,
      updatedAt: row.updatedAt,
      dir: row.dir,
      objectCount: row.object_count,
    }));
  }

  async updateObjectSource(req: UpdateObjectSourceRequest): Promise<ObjectRecord[]> {
    const payload: Record<string, unknown> = {
      object_id: req.objectId,
      source_png_b64: await fetchBase64(req.sourceSrc),
    };
    if (req.prompt != null) payload.prompt = req.prompt;
    if (req.view != null) payload.view = req.view;
    if (req.spriteId != null) payload.sprite_id = req.spriteId;
    const rows = await this.invoke<RustObjectRecord[]>('update_object_source', { payload });
    return this.mapRows(rows);
  }

  async getActionAsset(
    objectId: string,
    actionId: string,
    file: PreviewAssetFile,
  ): Promise<string | null> {
    try {
      const b64 = await this.invoke<string>('read_object_asset', {
        objectId,
        actionId,
        file,
      });
      const mime = file === 'preview.gif' ? 'image/gif' : 'image/png';
      return `data:${mime};base64,${b64}`;
    } catch {
      return null;
    }
  }
}

export { exportFileName };
