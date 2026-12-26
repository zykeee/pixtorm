import { isTauriRuntime } from './engine/tauriEngine';
import type { ModelCategory } from './types';

async function invoke<T>(cmd: string, args?: Record<string, unknown>): Promise<T> {
  const { invoke: call } = await import('@tauri-apps/api/core');
  return call<T>(cmd, args);
}

export async function listModels(): Promise<ModelCategory[]> {
  if (!isTauriRuntime()) return [];
  return invoke<ModelCategory[]>('list_models');
}

export async function downloadModel(category: string, id: string): Promise<ModelCategory[]> {
  return invoke<ModelCategory[]>('download_model', { category, id });
}

export async function activateModel(category: string, id: string): Promise<ModelCategory[]> {
  return invoke<ModelCategory[]>('activate_model', { category, id });
}

export async function deleteModel(category: string, id: string): Promise<ModelCategory[]> {
  return invoke<ModelCategory[]>('delete_model', { category, id });
}
