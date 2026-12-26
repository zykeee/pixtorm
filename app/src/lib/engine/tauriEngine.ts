import type { Candidate, EngineEvent, EngineStatus, RenderResult } from '../types';
import { countUniqueFrames } from './media';
import { EngineCancelledError } from './types';
import type { AnimateRequest, EngineClient, EventHandler, GenerateSpritesRequest } from './types';

export function isTauriRuntime(): boolean {
  return typeof window !== 'undefined' && '__TAURI_INTERNALS__' in window;
}

/**
 * EngineClient implementation for the desktop shell. Each method maps 1:1 to
 * the Rust `engine_call` command which owns the real StdioWorkerClient and
 * speaks line-delimited JSON-RPC to the pixtorm-engine worker process.
 */
export class TauriEngineClient implements EngineClient {
  readonly kind = 'worker' as const;

  private async invoke<T>(cmd: string, args?: Record<string, unknown>): Promise<T> {
    const { invoke } = await import('@tauri-apps/api/core');
    return invoke<T>(cmd, args);
  }

  private async call<T>(
    method: string,
    params: Record<string, unknown>,
    jobId: string,
    onEvent?: EventHandler,
  ): Promise<T> {
    const { listen } = await import('@tauri-apps/api/event');
    let unlisten: (() => void) | null = null;
    if (onEvent) {
      unlisten = await listen<EngineEvent>('engine://event', (event) => {
        if (event.payload && event.payload.job_id === jobId) onEvent(event.payload);
      });
    }
    try {
      return await this.invoke<T>('engine_call', { method, params });
    } catch (err) {
      const message = typeof err === 'string' ? err : err instanceof Error ? err.message : String(err);
      if (message.includes('cancelled')) throw new EngineCancelledError(jobId);
      throw new Error(message);
    } finally {
      unlisten?.();
    }
  }

  status(): Promise<EngineStatus> {
    return this.invoke<EngineStatus>('engine_status');
  }

  generateSprites(req: GenerateSpritesRequest, onEvent?: EventHandler): Promise<Candidate[]> {
    const params: Record<string, unknown> = {
      prompt: req.prompt,
      n: req.n,
      seed: req.seed ?? null,
      job_id: req.jobId,
    };
    if (req.category) params.category = req.category;
    if (req.view) params.view = req.view;
    return this.call<Candidate[]>('sprite.generate', params, req.jobId, onEvent);
  }

  async animate(req: AnimateRequest, onEvent?: EventHandler): Promise<RenderResult> {
    const o = req.options ?? {};
    const params: Record<string, unknown> = {
      sprite_id: req.spriteId,
      prompt: req.prompt,
      category: req.category,
      view: req.view,
      motion: req.motion,
      job_id: req.jobId,
    };
    if (req.spritePath) params.sprite_path = req.spritePath;
    if (o.frames != null) params.frames = o.frames;
    if (o.facing) params.facing = o.facing;
    if (o.method) params.method = o.method;
    if (o.kind) params.kind = o.kind;
    if (o.idleMode) params.idle_mode = o.idleMode;
    const result = await this.call<RenderResult>('solstice.animate', params, req.jobId, onEvent);
    if (!result.qa.uniqueFrames) {
      result.qa.uniqueFrames = await countUniqueFrames(result.stripSrc, result.qa.frames);
    }
    return result;
  }

  cancel(jobId: string): Promise<boolean> {
    return this.invoke<boolean>('engine_cancel', { jobId });
  }
}
