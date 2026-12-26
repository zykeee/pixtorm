import { TauriEngineClient, isTauriRuntime } from './tauriEngine';
import { UnavailableEngine } from './unavailable';
import type { EngineClient } from './types';

export function createEngineClient(): EngineClient {
  return isTauriRuntime() ? new TauriEngineClient() : new UnavailableEngine();
}

export const engine: EngineClient = createEngineClient();

export { isTauriRuntime };
export { EngineCancelledError } from './types';
export type { EngineClient } from './types';
