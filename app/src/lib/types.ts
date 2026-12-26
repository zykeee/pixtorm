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

export interface MotionPlan {
  name: string;
  loop: boolean;
  duration_ms: number;
  frame_ms: number;
  theme?: string | null;
  keys: unknown[];
  effects?: unknown[];
  events?: unknown[];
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
