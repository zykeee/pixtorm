import type {
  Candidate,
  EngineStatus,
  PackGenerateResponse,
  PackPlanResponse,
  RenderResult,
} from '../types';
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

const MESSAGE = 'The real engine worker only runs inside the desktop app. Start it with `pnpm tauri dev` (or the packaged app).';

/** Shown when the UI is opened in a plain browser: there is no mock backend. */
export class UnavailableEngine implements EngineClient {
  readonly kind = 'worker' as const;

  status(): Promise<EngineStatus> {
    return Promise.resolve({
      connected: false,
      kind: 'worker',
      label: 'Pixtorm Engine · desktop only',
      version: '',
      protocol: 'JSON-RPC 2.0 / line-delimited stdio',
      transport: 'Tauri stdio worker',
      models: [],
      notes: 'Open the desktop app to start the real Rust + Python engine worker.',
    });
  }

  private fail<T>(_onEvent?: EventHandler): Promise<T> {
    return Promise.reject(new Error(MESSAGE));
  }

  generateSprites(_req: GenerateSpritesRequest, onEvent?: EventHandler): Promise<Candidate[]> {
    return this.fail(onEvent);
  }

  planMotion(_req: MotionPlanRequest, onEvent?: EventHandler): Promise<MotionPlanResponse> {
    return this.fail(onEvent);
  }

  planPack(_req: PackPlanRequest, onEvent?: EventHandler): Promise<PackPlanResponse> {
    return this.fail(onEvent);
  }

  generatePack(_req: PackGenerateRequest, onEvent?: EventHandler): Promise<PackGenerateResponse> {
    return this.fail(onEvent);
  }

  animate(_req: AnimateRequest, onEvent?: EventHandler): Promise<RenderResult> {
    return this.fail(onEvent);
  }

  copyAnim(_req: CopyAnimRequest, onEvent?: EventHandler): Promise<RenderResult> {
    return this.fail(onEvent);
  }

  turnaround(_req: TurnaroundRequest, onEvent?: EventHandler): Promise<RenderResult> {
    return this.fail(onEvent);
  }

  expression(_req: ExpressionRequest, onEvent?: EventHandler): Promise<RenderResult> {
    return this.fail(onEvent);
  }

  cancel(_jobId: string): Promise<boolean> {
    return Promise.resolve(false);
  }
}
