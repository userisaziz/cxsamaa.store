/**
 * A persistent queue of finished recordings waiting to upload.
 *
 * A recording is added to the queue *before* any network call, so a failed
 * upload (store Wi-Fi drops, server error, app killed) never loses it. The
 * queue survives restarts and is drained on the next attempt.
 *
 * The core is storage-agnostic so it can be unit-tested; `fileQueueStore()`
 * is the device implementation (a JSON file in the app's document directory).
 */

export interface PendingUpload {
  id: string;
  uri: string;
  salespersonId: string;
  mimeType: string;
  /** ISO timestamp of when the conversation started. */
  recordedAt: string;
  attempts: number;
  lastError?: string;
  /** Epoch ms before which no retry is attempted (exponential backoff). */
  nextAttemptAt: number;
}

export interface QueueStore {
  read(): Promise<string | null>;
  write(data: string): Promise<void>;
}

export type Uploader = (item: PendingUpload) => Promise<void>;

export interface DrainResult {
  uploaded: number;
  failed: number;
  remaining: number;
}

const BASE_BACKOFF_MS = 15_000;
const MAX_BACKOFF_MS = 30 * 60_000;

export function backoffMs(attempts: number): number {
  return Math.min(MAX_BACKOFF_MS, BASE_BACKOFF_MS * 2 ** Math.max(0, attempts - 1));
}

let counter = 0;
function newId(now: number): string {
  counter += 1;
  return `rec-${now}-${counter}`;
}

export class UploadQueue {
  private draining: Promise<DrainResult | null> | null = null;

  constructor(
    private readonly store: QueueStore,
    private readonly now: () => number = Date.now,
  ) {}

  async list(): Promise<PendingUpload[]> {
    const raw = await this.store.read();
    if (!raw) return [];
    try {
      const parsed = JSON.parse(raw) as PendingUpload[];
      return Array.isArray(parsed) ? parsed : [];
    } catch {
      return [];
    }
  }

  private async save(items: PendingUpload[]): Promise<void> {
    await this.store.write(JSON.stringify(items));
  }

  async add(
    item: Omit<PendingUpload, "id" | "attempts" | "nextAttemptAt" | "lastError">,
  ): Promise<PendingUpload> {
    const entry: PendingUpload = { ...item, id: newId(this.now()), attempts: 0, nextAttemptAt: 0 };
    const items = await this.list();
    items.push(entry);
    await this.save(items);
    return entry;
  }

  /**
   * Try every due item once. Successful items are removed; failed ones stay
   * with backoff. `force` ignores backoff (a user tapping "Retry").
   *
   * Drains never overlap, so an item is never uploaded twice at once. A drain
   * requested while one is running runs right after it, so items added in the
   * meantime (a clip saved just now) are always attempted.
   */
  drain(upload: Uploader, force = false): Promise<DrainResult> {
    const previous = this.draining ?? Promise.resolve(null);
    const next = previous
      .catch(() => null)
      .then(() => this.drainOnce(upload, force));
    this.draining = next;
    void next.finally(() => {
      if (this.draining === next) this.draining = null;
    }).catch(() => undefined);
    return next;
  }

  async contains(id: string): Promise<boolean> {
    return (await this.list()).some((i) => i.id === id);
  }

  private async drainOnce(upload: Uploader, force: boolean): Promise<DrainResult> {
    let uploaded = 0;
    let failed = 0;
    const items = await this.list();
    for (const item of items) {
      if (!force && item.nextAttemptAt > this.now()) continue;
      try {
        await upload(item);
        uploaded += 1;
        await this.save((await this.list()).filter((i) => i.id !== item.id));
      } catch (e) {
        failed += 1;
        const attempts = item.attempts + 1;
        const updated: PendingUpload = {
          ...item,
          attempts,
          lastError: e instanceof Error ? e.message : String(e),
          nextAttemptAt: this.now() + backoffMs(attempts),
        };
        await this.save((await this.list()).map((i) => (i.id === item.id ? updated : i)));
      }
    }
    return { uploaded, failed, remaining: (await this.list()).length };
  }
}

/** Device store: a JSON file in the app's document directory (not cache). */
export function fileQueueStore(): QueueStore {
  // Imported lazily so the core above stays testable without native modules.
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const FileSystem = require("expo-file-system") as typeof import("expo-file-system");
  const path = `${FileSystem.documentDirectory}pending-uploads.json`;
  return {
    async read() {
      const info = await FileSystem.getInfoAsync(path);
      return info.exists ? FileSystem.readAsStringAsync(path) : null;
    },
    async write(data: string) {
      await FileSystem.writeAsStringAsync(path, data);
    },
  };
}

/**
 * Move a finished clip out of the cache directory (which the OS may purge)
 * into durable storage before it is queued.
 */
export async function persistClip(uri: string): Promise<string> {
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const FileSystem = require("expo-file-system") as typeof import("expo-file-system");
  const dir = `${FileSystem.documentDirectory}recordings/`;
  await FileSystem.makeDirectoryAsync(dir, { intermediates: true }).catch(() => undefined);
  const name = uri.split("/").pop() ?? `clip-${Date.now()}.m4a`;
  const dest = `${dir}${name}`;
  await FileSystem.moveAsync({ from: uri, to: dest });
  return dest;
}

/** Remove a clip once the server has it. Never throws. */
export async function deleteClip(uri: string): Promise<void> {
  try {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const FileSystem = require("expo-file-system") as typeof import("expo-file-system");
    await FileSystem.deleteAsync(uri, { idempotent: true });
  } catch {
    // A leftover file is harmless; the queue entry is already gone.
  }
}
