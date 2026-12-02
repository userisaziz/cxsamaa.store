/**
 * Resumable upload of one recording to a presigned PUT URL, in byte ranges.
 *
 * Progress is kept in memory per upload id. A retry sends only the parts the
 * server has not confirmed. Each part uses a Range header, so the same logic
 * works with presigned URLs that accept ranged PUTs.
 */
import { planParts, remainingParts, type Part } from "./chunking";

export type Fetcher = (url: string, init: RequestInit) => Promise<Response>;

export interface UploadState {
  uploadId: string;
  totalBytes: number;
  confirmed: Set<number>;
}

export function newState(uploadId: string, totalBytes: number): UploadState {
  return { uploadId, totalBytes, confirmed: new Set() };
}

export async function uploadResumable(
  url: string,
  body: Uint8Array,
  state: UploadState,
  fetcher: Fetcher,
  partBytes?: number,
  maxAttempts = 3,
): Promise<UploadState> {
  if (body.byteLength !== state.totalBytes) {
    throw new Error("Body length does not match the planned upload size");
  }
  const parts: Part[] = planParts(state.totalBytes, partBytes);
  for (const part of remainingParts(parts, state.confirmed)) {
    await sendPart(url, body, part, fetcher, maxAttempts);
    state.confirmed.add(part.index);
  }
  return state;
}

async function sendPart(
  url: string,
  body: Uint8Array,
  part: Part,
  fetcher: Fetcher,
  maxAttempts: number,
): Promise<void> {
  let lastError: unknown = new Error("Upload failed");
  for (let attempt = 1; attempt <= maxAttempts; attempt++) {
    let res: Response;
    try {
      res = await fetcher(url, {
        method: "PUT",
        headers: {
          "Content-Range": `bytes ${part.start}-${part.end - 1}/${body.byteLength}`,
          "Content-Length": String(part.end - part.start),
        },
        body: body.slice(part.start, part.end),
      });
    } catch (err) {
      lastError = err; // network failure: retry
      continue;
    }
    if (res.ok) return;
    if (res.status < 500 && res.status !== 429) {
      // Client error: retrying will not help, so stop now.
      throw new Error(`Upload rejected with HTTP ${res.status}`);
    }
    lastError = new Error(`Server error HTTP ${res.status}`);
  }
  throw lastError instanceof Error ? lastError : new Error("Upload failed");
}
