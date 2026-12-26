import type { Candidate, EngineEvent, EngineStatus, RenderResult } from '../types';

export type EventHandler = (event: EngineEvent) => void;

export interface GenerateSpritesRequest {
  prompt: string;
  n: number;
  seed?: number;
  category?: string;
  view?: string;
  jobId: string;
}

export interface AnimateRequest {
  spriteId: string;
  spritePath?: string;
  prompt: string;
  category: 'character' | 'item' | 'scene';
  view: 'front' | 'side' | 'back';
  motion: 'walk' | 'hop' | 'idle' | 'static';
  options?: {
    frames?: number;
    facing?: 'left' | 'right';
    method?: 'shear' | 'redraw';
    kind?: 'auto' | 'biped' | 'quadruped';
    idleMode?: 'auto' | 'body' | 'float' | 'flame' | 'liquid' | 'sway';
  };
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
  animate(req: AnimateRequest, onEvent?: EventHandler): Promise<RenderResult>;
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
