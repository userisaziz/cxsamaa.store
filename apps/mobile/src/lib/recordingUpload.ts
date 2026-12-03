/**
 * Uploads one finished recording for the signed-in salesperson.
 *
 * Cloud storage: ask the server for a signed address, send the file straight there,
 * then confirm. That keeps large files off the API server.
 * Local storage (development): the server refuses the signed address with 409
 * before creating anything, and the file goes through POST /recordings/upload.
 *
 * The server only accepts uploads for the salesperson's own record.
 */
import { API_BASE_URL, tokenSource } from "./session";

export interface UploadedRecording {
  id: string;
  status: string;
}

async function authed(path: string, init: RequestInit): Promise<Response> {
  const send = async (token: string) =>
    fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers: { ...(init.headers as Record<string, string>), Authorization: `Bearer ${token}` },
    });
  let res = await send(await tokenSource.current());
  if (res.status === 401) res = await send(await tokenSource.refresh());
  return res;
}

async function failure(res: Response, fallback: string): Promise<Error> {
  const detail = await res.json().then((b) => b?.detail).catch(() => null);
  return new Error(typeof detail === "string" ? detail : `${fallback} (HTTP ${res.status})`);
}

function isoNoZone(date: Date): string {
  return date.toISOString().slice(0, 19);
}

/** Cloud route. Returns null when the server has no signed address to give (local storage). */
async function uploadDirect(
  fileUri: string,
  salespersonId: string,
  mimeType: string,
  recordedAt: Date,
): Promise<UploadedRecording | null> {
  const filename = `recording-${Date.now()}.m4a`;
  const presign = await authed("/recordings/presign-upload", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ filename, content_type: mimeType, salesperson_id: salespersonId, recorded_at: isoNoZone(recordedAt) }),
  });
  if (presign.status === 409) return null;
  if (!presign.ok) throw await failure(presign, "Could not start the upload");
  const { upload_url, recording_id } = (await presign.json()) as { upload_url: string; recording_id: string };

  const blob = await (await fetch(fileUri)).blob();
  const put = await fetch(upload_url, { method: "PUT", headers: { "Content-Type": mimeType }, body: blob });
  if (!put.ok) throw new Error(`The file could not be sent (HTTP ${put.status})`);

  const confirm = await authed(`/recordings/${recording_id}/confirm-upload`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ file_size: blob.size }),
  });
  if (!confirm.ok) throw await failure(confirm, "Could not finish the upload");
  return (await confirm.json()) as UploadedRecording;
}

/** Development route: send the file through the API server. */
async function uploadThroughApi(
  fileUri: string,
  salespersonId: string,
  mimeType: string,
  recordedAt: Date,
): Promise<UploadedRecording> {
  const form = new FormData();
  // React Native reads the file from its URI; no bytes are copied into JS memory.
  form.append("file", { uri: fileUri, name: `recording-${Date.now()}.m4a`, type: mimeType } as unknown as Blob);
  form.append("salesperson_id", salespersonId);
  form.append("recorded_at", isoNoZone(recordedAt));
  const res = await authed("/recordings/upload", { method: "POST", body: form });
  if (!res.ok) throw await failure(res, "Upload failed");
  return (await res.json()) as UploadedRecording;
}

export async function uploadRecording(
  fileUri: string,
  salespersonId: string,
  mimeType: string,
  recordedAt: Date,
): Promise<UploadedRecording> {
  const direct = await uploadDirect(fileUri, salespersonId, mimeType, recordedAt);
  return direct ?? uploadThroughApi(fileUri, salespersonId, mimeType, recordedAt);
}
