import type {
  Candidate,
  EngineEvent,
  EngineStatus,
  PackGenerateResponse,
  PackPlanResponse,
  RenderResult,
} from '../types';
import { countUniqueFrames } from './media';
import { EngineCancelledError } from './types';
import type {
  AnimateRequest,
  CopyAnimRequest,
  EngineClient,
  EventHandler,
  ExpressionRequest,
  GenerateSpritesRequest,
  MotionPlanRequest,
  MotionPlanResponse,
  PackGenerateRequest,
  PackPlanRequest,
  TurnaroundRequest,
} from './types';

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

  planMotion(req: MotionPlanRequest, onEvent?: EventHandler): Promise<MotionPlanResponse> {
    const params: Record<string, unknown> = {
      prompt: req.prompt,
      category: req.category,
      view: req.view,
      job_id: req.jobId,
    };
    if (req.instruction) params.instruction = req.instruction;
    return this.call<MotionPlanResponse>('motion.plan', params, req.jobId, onEvent);
  }

  planPack(req: PackPlanRequest, onEvent?: EventHandler): Promise<PackPlanResponse> {
    return this.call<PackPlanResponse>(
      'pack.plan',
      { world: req.world, job_id: req.jobId },
      req.jobId,
      onEvent,
    );
  }

  generatePack(req: PackGenerateRequest, onEvent?: EventHandler): Promise<PackGenerateResponse> {
    const params: Record<string, unknown> = {
      assets: req.assets.map((a) => ({
        id: a.id,
        prompt: a.prompt,
        category: a.category,
        view: a.view,
      })),
      n: req.n,
      job_id: req.jobId,
    };
    if (req.seed != null) params.seed = req.seed;
    if (req.batchSize != null) params.batch_size = req.batchSize;
    return this.call<PackGenerateResponse>('pack.generate', params, req.jobId, onEvent);
  }

  copyAnim(req: CopyAnimRequest, onEvent?: EventHandler): Promise<RenderResult> {
    const params: Record<string, unknown> = {
      sprite_id: req.spriteId,
      prompt: req.prompt,
      category: req.category,
      view: req.view,
      action: req.action,
      direction: req.direction,
      palette_lock: req.paletteLock ?? true,
      steps: req.steps ?? 1,
      job_id: req.jobId,
    };
    if (req.spritePath) params.sprite_path = req.spritePath;
    if (req.frameMs != null) params.frame_ms = req.frameMs;
    return this.call<RenderResult>('copyanim.animate', params, req.jobId, onEvent);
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
    if (req.seed != null) params.seed = req.seed;
    if (o.frames != null) params.frames = o.frames;
    if (o.facing) params.facing = o.facing;
    if (o.method) params.method = o.method;
    if (o.kind) params.kind = o.kind;
    if (o.idleMode) params.idle_mode = o.idleMode;
    if (o.paletteLock != null) params.palette_lock = o.paletteLock;
    if (o.expression) params.expression = o.expression;
    if (o.smear != null) params.smear = o.smear;
    if (o.inbetween != null) params.inbetween = o.inbetween;
    if (o.plan) params.pose_plan = o.plan;
    return this.finishRender(await this.call<RenderResult>('solstice.animate', params, req.jobId, onEvent));
  }

  async turnaround(req: TurnaroundRequest, onEvent?: EventHandler): Promise<RenderResult> {
    const params: Record<string, unknown> = {
      sprite_id: req.spriteId,
      prompt: req.prompt,
      category: req.category,
      view: req.view,
      job_id: req.jobId,
    };
    if (req.spritePath) params.sprite_path = req.spritePath;
    if (req.views) params.views = req.views;
    if (req.windowEnd != null) params.window_end = req.windowEnd;
    if (req.mirror != null) params.mirror = req.mirror;
    if (req.reroll) params.reroll = req.reroll;
    if (req.frameMs != null) params.frame_ms = req.frameMs;
    if (req.seed != null) params.seed = req.seed;
    return this.finishRender(await this.call<RenderResult>('solstice.turnaround', params, req.jobId, onEvent));
  }

  async expression(req: ExpressionRequest, onEvent?: EventHandler): Promise<RenderResult> {
    const params: Record<string, unknown> = {
      sprite_id: req.spriteId,
      prompt: req.prompt,
      category: req.category,
      view: req.view,
      job_id: req.jobId,
    };
    if (req.spritePath) params.sprite_path = req.spritePath;
    if (req.expressions) params.expressions = req.expressions;
    if (req.method) params.method = req.method;
    if (req.headFraction != null) params.head_fraction = req.headFraction;
    if (req.paletteSnap != null) params.palette_snap = req.paletteSnap;
    if (req.frameMs != null) params.frame_ms = req.frameMs;
    if (req.seed != null) params.seed = req.seed;
    return this.finishRender(await this.call<RenderResult>('solstice.expression', params, req.jobId, onEvent));
  }

  private async finishRender<T extends RenderResult>(result: T): Promise<T> {
    if (!result.qa.uniqueFrames) {
      result.qa.uniqueFrames = await countUniqueFrames(result.stripSrc, result.qa.frames);
    }
    return result;
  }

  cancel(jobId: string): Promise<boolean> {
    return this.invoke<boolean>('engine_cancel', { jobId });
  }
}
