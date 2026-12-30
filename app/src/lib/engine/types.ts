import type {
  Candidate,
  EngineEvent,
  EngineStatus,
  PackGenerateResponse,
  PackPlanResponse,
  RenderResult,
} from '../types';

export type EventHandler = (event: EngineEvent) => void;

export type MotionType =
  | 'walk'
  | 'hop'
  | 'idle'
  | 'static'
  | 'run'
  | 'jump'
  | 'hurt'
  | 'emote'
  | 'slash'
  | 'cast'
  | 'shoot'
  | 'block'
  | 'turnaround'
  | 'expression'
  | 'custom';

export type AnimateMotion = Exclude<MotionType, 'turnaround' | 'expression'>;

export type MotionBody = 'biped' | 'quadruped' | 'winged' | 'blob' | 'serpent' | 'floating' | 'construct';

export interface MotionProfile {
  species: string;
  body: MotionBody;
  gear: string[];
  abilities: string[];
}

export interface MotionActionPlan {
  id: string;
  label: string;
  intent: string;
  description: string;
  poses: string[];
  sequence: Array<string | number>;
  frameMs: number;
  loop: boolean;
}

export interface MotionPlanRequest {
  prompt: string;
  category: 'character' | 'item' | 'scene';
  view: 'front' | 'side' | 'back';
  instruction?: string;
  jobId: string;
}

export interface MotionPlanResponse {
  source: 'llm' | 'rules';
  profile: MotionProfile;
  actions: MotionActionPlan[];
  timingMs?: number;
}

export interface GenerateSpritesRequest {
  prompt: string;
  n: number;
  seed?: number;
  category?: string;
  view?: string;
  jobId: string;
}

export interface PackPlanRequest {
  world: string;
  jobId: string;
}

export interface PackGenerateAsset {
  id: string;
  prompt: string;
  category: string;
  view: string;
}

export interface PackGenerateRequest {
  assets: PackGenerateAsset[];
  n: number;
  seed?: number;
  batchSize?: number;
  jobId: string;
}

export interface AnimateRequest {
  spriteId: string;
  spritePath?: string;
  prompt: string;
  category: 'character' | 'item' | 'scene';
  view: 'front' | 'side' | 'back';
  motion: AnimateMotion;
  seed?: number;
  options?: {
    frames?: number;
    facing?: 'left' | 'right';
    method?: 'shear' | 'redraw';
    kind?: 'auto' | 'biped' | 'quadruped';
    idleMode?: 'auto' | 'body' | 'float' | 'flame' | 'liquid' | 'sway';
    paletteLock?: boolean;
    expression?: string;
    smear?: boolean;
    inbetween?: 'auto' | 'off' | 'deterministic' | 'neural';
    plan?: MotionActionPlan;
  };
  jobId: string;
}

export interface CopyAnimRequest {
  spriteId: string;
  spritePath?: string;
  prompt: string;
  category: 'character' | 'item' | 'scene';
  view: 'front' | 'side' | 'back';
  action: 'idle' | 'walk' | 'run' | 'slash' | 'thrust' | 'spellcast' | 'shoot' | 'jump' | 'emote' | 'hurt';
  direction: 'up' | 'left' | 'down' | 'right';
  paletteLock?: boolean;
  steps?: number;
  frameMs?: number;
  jobId: string;
}

export interface TurnaroundRequest {
  spriteId: string;
  spritePath?: string;
  prompt: string;
  category: 'character' | 'item' | 'scene';
  view: 'front' | 'side' | 'back';
  views?: string[];
  windowEnd?: number;
  mirror?: boolean;
  reroll?: string;
  frameMs?: number;
  seed?: number;
  jobId: string;
}

export interface ExpressionRequest {
  spriteId: string;
  spritePath?: string;
  prompt: string;
  category: 'character' | 'item' | 'scene';
  view: 'front' | 'side' | 'back';
  expressions?: string[];
  method?: 'reference' | 'inpaint' | 'flowedit';
  headFraction?: number;
  paletteSnap?: boolean;
  frameMs?: number;
  seed?: number;
  jobId: string;
}

/**
 * Single abstraction shared by the Tauri stdio JSON-RPC Engine Worker
 * (routed through Tauri `engine_call`) and the browser unavailable fallback.
 */
export interface EngineClient {
  readonly kind: 'worker';
  status(): Promise<EngineStatus>;
  generateSprites(req: GenerateSpritesRequest, onEvent?: EventHandler): Promise<Candidate[]>;
  planMotion(req: MotionPlanRequest, onEvent?: EventHandler): Promise<MotionPlanResponse>;
  planPack(req: PackPlanRequest, onEvent?: EventHandler): Promise<PackPlanResponse>;
  generatePack(req: PackGenerateRequest, onEvent?: EventHandler): Promise<PackGenerateResponse>;
  animate(req: AnimateRequest, onEvent?: EventHandler): Promise<RenderResult>;
  copyAnim(req: CopyAnimRequest, onEvent?: EventHandler): Promise<RenderResult>;
  turnaround(req: TurnaroundRequest, onEvent?: EventHandler): Promise<RenderResult>;
  expression(req: ExpressionRequest, onEvent?: EventHandler): Promise<RenderResult>;
  cancel(jobId: string): Promise<boolean>;
}

export class EngineCancelledError extends Error {
  readonly jobId: string;

  constructor(jobId: string) {
    super('Task cancelled');
    this.name = 'EngineCancelledError';
    this.jobId = jobId;
  }
}
