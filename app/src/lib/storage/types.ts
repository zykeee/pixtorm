import type { ObjectRecord, PackRecord, QA, StoragePaths } from '../types';

export type ExportKind = 'strip' | 'sheet' | 'gif';

export interface ExportRequest {
  createdAt: string;
  spriteId: string;
  kind: ExportKind;
  title: string;
  prompt: string;
  action: string;
  actionKey: string;
  objectId: string;
  frames: number;
  durationMs: number;
  frameMs: number;
  custom: boolean;
  sourceSrc: string;
  stripSrc: string;
  gifSrc: string;
  planBundle: Record<string, unknown>;
  qa: QA;
}

export type LibraryRequest = Omit<ExportRequest, 'kind'> & {
  category?: string;
  view?: string;
};

export interface SavedExport {
  objectId: string;
  actionId: string;
  dir: string;
  files: string[];
  savedFile: string;
  message: string;
  mode: 'tauri' | 'browser';
  download?: { filename: string; url: string };
}

export interface SavePackAsset {
  id: string;
  name: string;
  packType: string;
  category: string;
  view: string;
  prompt: string;
  spriteId: string;
  sourceSrc: string;
}

export interface SavePackRequest {
  name: string;
  description: string;
  world: string;
  createdAt: string;
  assets: SavePackAsset[];
}

export interface SavedPack {
  packId: string;
  objectIds: string[];
  dir: string;
  count: number;
  message: string;
  mode: 'tauri' | 'browser';
}

export interface UpdateObjectSourceRequest {
  objectId: string;
  prompt?: string;
  view?: string;
  spriteId?: string;
  sourceSrc: string;
}

export type PreviewAssetFile = 'preview.gif' | 'strip.png' | 'source.png';

export interface StorageClient {
  readonly mode: 'tauri' | 'browser';
  paths(): Promise<StoragePaths>;
  listObjects(): Promise<ObjectRecord[]>;
  renameObject(objectId: string, name: string): Promise<ObjectRecord[]>;
  deleteObject(objectId: string): Promise<ObjectRecord[]>;
  deleteAction(objectId: string, actionId: string): Promise<ObjectRecord[]>;
  saveExport(req: ExportRequest): Promise<SavedExport>;
  saveToLibrary(req: LibraryRequest): Promise<SavedExport>;
  savePack(req: SavePackRequest): Promise<SavedPack>;
  listPacks(): Promise<PackRecord[]>;
  updateObjectSource(req: UpdateObjectSourceRequest): Promise<ObjectRecord[]>;
  reveal(path: string): Promise<boolean>;
  getActionAsset(objectId: string, actionId: string, file: PreviewAssetFile): Promise<string | null>;
}

export function buildSheetJson(req: LibraryRequest): Record<string, unknown> {
  const bundle = req.planBundle;
  return {
    format: 'pixtorm-sheet/v1',
    title: req.title,
    sprite_id: req.spriteId,
    prompt: req.prompt,
    action: req.action,
    action_key: req.actionKey,
    object_id: req.objectId,
    source: 'source.png',
    strip: {
      file: 'strip.png',
      frame_size: [192, 192],
      gap: 4,
      frame_count: req.frames,
    },
    gif: 'preview.gif',
    duration_ms: req.durationMs,
    frame_ms: req.frameMs,
    events: bundle.events ?? [],
    spec: bundle.spec ?? null,
    spec_valid: bundle.spec_valid ?? null,
    frac: bundle.frac ?? null,
    plan: bundle.plan ?? null,
    qa: { ...req.qa, mock: false },
    mock: false,
    custom: req.custom,
    note: bundle.note ?? null,
    generated_at: req.createdAt,
  };
}

export function exportFileName(kind: ExportKind): string {
  if (kind === 'strip') return 'strip.png';
  if (kind === 'gif') return 'preview.gif';
  return 'sheet.json';
}

export function exportMime(kind: ExportKind): string {
  if (kind === 'strip') return 'image/png';
  if (kind === 'gif') return 'image/gif';
  return 'application/json';
}

export function bytesToBase64(buffer: ArrayBuffer): string {
  const bytes = new Uint8Array(buffer);
  const chunk = 0x8000;
  let binary = '';
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunk));
  }
  return btoa(binary);
}

export async function fetchBase64(src: string): Promise<string> {
  const res = await fetch(src);
  if (!res.ok) throw new Error(`Failed to read asset: ${src}`);
  return bytesToBase64(await res.arrayBuffer());
}

export async function fetchBytes(src: string): Promise<{ bytes: ArrayBuffer; mime: string }> {
  const res = await fetch(src);
  if (!res.ok) throw new Error(`Failed to read asset: ${src}`);
  const blob = await res.blob();
  return { bytes: await blob.arrayBuffer(), mime: blob.type };
}
