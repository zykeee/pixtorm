export type ViewId = 'create' | 'library' | 'models';

export interface Candidate {
  id: string;
  index: number;
  objectId: string;
  seed: number;
  label: string;
  caption: string;
  src: string;
}

export interface InbetweenMeta {
  requested?: string;
  method: 'neural' | 'deterministic' | 'none';
  model: string;
  inserted: number;
  transitions?: number;
  reason?: string;
}

export interface MotionPlan {
  name: string;
  loop: boolean;
  duration_ms: number;
  frame_ms: number;
  theme?: string | null;
  keys: unknown[];
  effects?: unknown[];
  events?: unknown[];
  inbetween?: InbetweenMeta | null;
  [key: string]: unknown;
}

export interface PlanEvent {
  name: string;
  frame: number;
}

export interface QA {
  frames: number;
  durationMs: number;
  frameMs: number;
  uniqueFrames: number;
  planAttempts: number;
  planSecs?: number;
  maskPx?: number;
}

export interface RenderResult {
  jobId: string;
  objectId: string;
  spriteId: string;
  action: string;
  actionKey: string;
  custom: boolean;
  note?: string;
  sourceSrc: string;
  stripSrc: string;
  gifSrc: string;
  plan: MotionPlan;
  planBundle: Record<string, unknown>;
  events: PlanEvent[];
  qa: QA;
}

export interface EngineStatus {
  connected: boolean;
  kind: 'worker';
  label: string;
  version: string;
  protocol: string;
  transport: string;
  models: { slot: string; id: string; status: string }[];
  notes: string;
}

export type EngineEvent =
  | {
      event: 'job.progress';
      job_id: string;
      stage: string;
      percent: number;
      message?: string;
      asset_id?: string;
      status?: string;
    }
  | { event: 'job.done'; job_id: string; result?: unknown }
  | { event: 'job.error'; job_id: string; error: string };

export interface ObjectAction {
  id: string;
  action: string;
  actionKey: string;
  custom: boolean;
  frames: number;
  durationMs: number;
  frameMs: number;
  createdAt: string;
  updatedAt: string;
  files: string[];
}

export interface ObjectRecord {
  id: string;
  name: string;
  prompt: string;
  spriteId: string;
  category?: string;
  view?: string;
  createdAt: string;
  updatedAt: string;
  dir: string;
  thumbSrc?: string;
  actions: ObjectAction[];
  packId?: string;
  packName?: string;
  packType?: string;
}

export const PACK_TYPES = [
  'character',
  'animal',
  'monster',
  'item',
  'weapon',
  'armor',
  'consumable',
  'prop',
  'plant',
  'building',
  'background',
  'terrain',
  'effect',
  'vehicle',
  'icon',
] as const;

export type PackType = (typeof PACK_TYPES)[number];

export interface PackAssetPlan {
  id: string;
  name: string;
  type: PackType;
  category: string;
  prompt: string;
  view: 'front' | 'side' | 'back';
}

export interface PackPlanResponse {
  source: 'llm' | 'rules';
  name: string;
  description: string;
  world: string;
  assets: PackAssetPlan[];
  timingMs?: number;
}

export interface PackAssetGeneration {
  id: string;
  status: 'done' | 'error';
  error?: string;
  candidates: Candidate[];
}

export interface PackGenerateResponse {
  assets: PackAssetGeneration[];
  model?: string | null;
  timingMs?: number;
  parallel?: boolean;
  batchSize?: number;
  batches?: number;
}

export interface PackRecord {
  id: string;
  name: string;
  description: string;
  world: string;
  createdAt: string;
  updatedAt: string;
  dir: string;
  objectCount: number;
}

export interface StoragePaths {
  root: string;
  assets: string;
  objects: string;
  models: string;
  cache: string;
}

export interface ModelInfo {
  id: string;
  name: string;
  repo: string;
  sizeLabel: string;
  license: string;
  installed: boolean;
  active: boolean;
}

export interface ModelCategory {
  id: string;
  models: ModelInfo[];
}
