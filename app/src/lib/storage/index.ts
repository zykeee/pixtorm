import { isTauriRuntime } from '../engine/tauriEngine';
import { BrowserStorage } from './browserStorage';
import { TauriStorage } from './tauriStorage';
import type { StorageClient } from './types';

export function createStorageClient(): StorageClient {
  return isTauriRuntime() ? new TauriStorage() : new BrowserStorage();
}

export const storage: StorageClient = createStorageClient();

export { buildSheetJson, exportFileName } from './types';
export type { ExportKind, ExportRequest, LibraryRequest, SavedExport, StorageClient } from './types';
