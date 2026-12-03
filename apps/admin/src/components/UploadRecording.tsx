import { useState } from "react";
import { errorText, getBaseUrl, getToken, api } from "../api/client";
import { useApi } from "../lib/useApi";
import type { Salesperson } from "../lib/types";

interface Uploaded { id: string; status: string; salesperson_id: string }

/**
 * Manual test upload: pick a salesperson and an audio file and send it to
 * POST /recordings/upload. In full pipeline mode the server starts processing
 * straight away; in cloud-only mode, start it from the recording row.
 */
export function UploadRecording({ onUploaded }: { onUploaded: (id: string) => void }) {
  const people = useApi<Salesperson[]>("/salespeople");
  const [salesperson, setSalesperson] = useState("");
  const [recordedAt, setRecordedAt] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ tone: "ok" | "error"; text: string } | null>(null);
  const [lastId, setLastId] = useState<string | null>(null);

  async function upload() {
    if (!file || !salesperson) {
      setMessage({ tone: "error", text: "Choose a salesperson and an audio file." });
      return;
    }
    setBusy(true);
    setMessage(null);
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("salesperson_id", salesperson);
      if (recordedAt) form.append("recorded_at", recordedAt);
      const res = await fetch(`${getBaseUrl()}/recordings/upload`, {
        method: "POST",
        headers: { Authorization: `Bearer ${getToken()}` },
        body: form,
      });
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(body?.detail ?? `Upload failed (${res.status})`);
      }
      const rec = (await res.json()) as Uploaded;
      setMessage({ tone: "ok", text: `Uploaded as ${rec.id.slice(0, 8)}. Status: ${rec.status.toLowerCase()}.` });
      setLastId(rec.id);
      onUploaded(rec.id);
      setFile(null);
    } catch (e) {
      setMessage({ tone: "error", text: errorText(e) });
    } finally {
      setBusy(false);
    }
  }

  async function startPipeline(id: string) {
    setMessage(null);
    try {
      await api("POST", `/recordings/${id}/start-pipeline`);
      setMessage({ tone: "ok", text: `Pipeline started for ${id.slice(0, 8)}.` });
    } catch (e) {
      setMessage({ tone: "error", text: errorText(e) });
    }
  }

  return (
    <div className="stack">
      <div className="form-grid">
        <label className="field">
          <span className="field-label">Salesperson</span>
          <select className="select" value={salesperson} onChange={(e) => setSalesperson(e.target.value)}>
            <option value="">Choose a salesperson</option>
            {(people.data ?? []).map((p) => (
              <option key={p.id} value={p.id}>{p.name}</option>
            ))}
          </select>
        </label>
        <label className="field">
          <span className="field-label">Recorded at (optional)</span>
          <input className="input" type="datetime-local" value={recordedAt} onChange={(e) => setRecordedAt(e.target.value)} />
        </label>
        <label className="field field-wide">
          <span className="field-label">Audio file</span>
          <input className="input" type="file" accept="audio/*,.wav,.mp3,.m4a,.ogg,.webm" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          <span className="field-hint">{file ? `${file.name}, ${(file.size / 1024 / 1024).toFixed(1)} MB` : "WAV, MP3, M4A, OGG or WebM"}</span>
        </label>
      </div>
      <div className="form-actions">
        <button className="btn primary" onClick={upload} disabled={busy || !file || !salesperson}>
          {busy ? "Uploading…" : "Upload recording"}
        </button>
        {!busy && (!file || !salesperson) && (
          <span className="muted small">
            {!salesperson ? "Choose a salesperson" : "Choose an audio file"} to enable upload.
          </span>
        )}
      </div>
      {message && (
        <p role="status" className={message.tone === "error" ? "notice notice-danger" : "notice"}>{message.text}</p>
      )}
      {lastId && (
        <div className="form-actions">
          <span className="muted small">Recording {lastId.slice(0, 8)} is in the live pipeline above.</span>
          <button className="btn" onClick={() => startPipeline(lastId)}>Start pipeline</button>
        </div>
      )}
    </div>
  );
}
