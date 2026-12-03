import { useState } from "react";
import { api, errorText } from "../api/client";
import { DeleteButton } from "./Destructive";
import { ErrorState, Skeleton } from "./ui";

export interface SpeechModelRow {
  id: string;
  name: string;
  source_repo: string;
  family: string;
  status: "downloading" | "ready" | "error";
  error: string | null;
  size_bytes: number | null;
  revision: string | null;
  verified: boolean;
  bench_rtf: number | null;
  bench_wer: number | null;
  bench_note: string | null;
}

/** What each family needs, so an admin can pick the right one for a repository. */
const FAMILIES: { id: string; label: string; hint: string }[] = [
  { id: "transducer", label: "Transducer (Parakeet, NeMo)", hint: "Needs encoder, decoder, joiner and tokens files. Gives word times and confidence." },
  { id: "gguf", label: "GGUF (Handy models, transcribe.cpp)", hint: "One quantised .gguf file, run in its own process on the Apple GPU. Used by Handy's Parakeet, Canary, Cohere and Whisper builds. Word times come from the model when it has them, otherwise they are estimated." },
  { id: "whisper", label: "Whisper (CTranslate2)", hint: "A faster-whisper export with a model.bin file. Gives word times." },
  { id: "moonshine", label: "Moonshine", hint: "Needs preprocess, encode, uncached and cached decode files. Gives text only, so times are estimated." },
  { id: "canary", label: "Canary (NeMo)", hint: "Needs encoder, decoder and tokens files. Gives text only." },
];

function size(bytes: number | null): string {
  if (!bytes) return "Not known yet";
  return bytes >= 1e9 ? `${(bytes / 1e9).toFixed(2)} GB` : `${Math.round(bytes / 1e6)} MB`;
}

/**
 * Speech models on this machine. Nothing is built in: an admin adds a model by
 * naming its Hugging Face repository, the server downloads it, and it can then be
 * used or deleted here.
 */
export function SpeechModels({
  rows, loading, error, retry, activeName, onUse,
}: {
  rows: SpeechModelRow[] | null;
  loading: boolean;
  error: string | null;
  retry: () => void;
  activeName: string | null;
  onUse: (name: string) => void;
}) {
  const [name, setName] = useState("");
  const [repo, setRepo] = useState("");
  const [family, setFamily] = useState("transducer");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  async function add() {
    setBusy(true);
    setMessage(null);
    try {
      await api("POST", "/admin/models/speech", { name: name.trim(), source_repo: repo.trim(), family });
      setName("");
      setRepo("");
      retry();
    } catch (e) {
      setMessage(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  async function recheck(row: SpeechModelRow) {
    setMessage(null);
    try {
      await api("POST", `/admin/models/speech/${row.id}/recheck`);
      retry();
    } catch (e) {
      setMessage(errorText(e));
    }
  }

  async function remove(row: SpeechModelRow) {
    setMessage(null);
    try {
      await api("DELETE", `/admin/models/speech/${row.id}`);
      retry();
    } catch (e) {
      setMessage(errorText(e));
    }
  }

  const hint = FAMILIES.find((f) => f.id === family)?.hint;

  return (
    <section className="stack" aria-labelledby="speech-models-heading">
      <h3 id="speech-models-heading" style={{ fontSize: 14 }}>Speech models on this machine</h3>
      <p className="muted small">
        Add any model from Hugging Face, wait for the download, then use it. Each download is pinned to one revision and checked against the checksums Hugging Face publishes.
        Speed and word errors are measured on one 18 second clean synthetic clip, so they show that a model works, not how it performs on noisy store audio.
      </p>

      {loading && !rows && <Skeleton />}
      {error && <ErrorState message={error} onRetry={retry} />}
      {rows && rows.length === 0 && <p className="muted small">No models yet. Add one below.</p>}
      {rows && rows.length > 0 && (
        <div className="table-wrap">
          <table className="data">
            <thead>
              <tr>
                <th scope="col">Model</th>
                <th scope="col">Type</th>
                <th scope="col" className="num">Size</th>
                <th scope="col" className="num">Speed</th>
                <th scope="col" className="num">Word errors</th>
                <th scope="col">Status</th>
                <th scope="col"><span className="sr-only">Actions</span></th>
              </tr>
            </thead>
            <tbody>
              {rows.map((m) => {
                const inUse = m.name === activeName;
                return (
                  <tr key={m.id}>
                    <td>
                      <div style={{ fontWeight: 500 }}>
                        {m.name}{inUse ? <span className="badge ok" style={{ marginLeft: 8 }}>In use</span> : null}
                      </div>
                      <div className="muted small">{m.source_repo}</div>
                    </td>
                    <td className="muted small">{FAMILIES.find((f) => f.id === m.family)?.label ?? m.family}</td>
                    <td className="num">{size(m.size_bytes)}</td>
                    <td className="num" title={m.bench_note ?? "Not measured"}>{m.bench_rtf === null ? "Not measured" : `${m.bench_rtf}× real time`}</td>
                    <td className="num" title={m.bench_note ?? "Not measured"}>{m.bench_wer === null ? "Not measured" : `${Math.round(m.bench_wer * 100)}%`}</td>
                    <td>
                      {m.status === "downloading" && <span className="muted small">Downloading and checking…</span>}
                      {m.status === "ready" && (
                        <span title={m.revision ? `Pinned to revision ${m.revision.slice(0, 12)}` : undefined}>
                          <span className="badge ok">Ready</span>{" "}
                          {m.verified ? <span className="muted small">Checksums match</span> : <span className="muted small">Not checksum verified</span>}
                        </span>
                      )}
                      {m.status === "error" && <span className="notice notice-danger small" title={m.error ?? ""}>{m.error ?? "Failed"}</span>}
                    </td>
                    <td>
                      <span className="row" style={{ justifyContent: "flex-end", gap: 8 }}>
                        {m.status === "ready" && !inUse ? <button className="btn sm primary" onClick={() => onUse(m.name)}>Use</button> : null}
                        {m.status !== "downloading" ? <button className="btn sm" onClick={() => recheck(m)}>Check again</button> : null}
                        {m.status !== "downloading" && !inUse ? <DeleteButton label="Delete" onConfirm={() => remove(m)} /> : null}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      <div className="stack" role="group" aria-label="Add a speech model">
        <h4 style={{ fontSize: 13 }}>Add a model</h4>
        <div className="form-grid">
          <label className="field">
            <span className="field-label">Name</span>
            <input className="input" value={name} onChange={(e) => setName(e.target.value)} placeholder="parakeet-tdt-0.6b-v2" />
            <span className="field-hint">Lower-case letters, digits, dots and dashes.</span>
          </label>
          <label className="field">
            <span className="field-label">Hugging Face repository</span>
            <input className="input" value={repo} onChange={(e) => setRepo(e.target.value)} placeholder="owner/repository" />
          </label>
          <label className="field field-wide">
            <span className="field-label">Type</span>
            <select className="select" value={family} onChange={(e) => setFamily(e.target.value)}>
              {FAMILIES.map((f) => <option key={f.id} value={f.id}>{f.label}</option>)}
            </select>
            <span className="field-hint">{hint}</span>
          </label>
        </div>
        <div className="form-actions">
          <button className="btn primary" onClick={add} disabled={busy || !name.trim() || !repo.trim()}>
            {busy ? "Adding…" : "Add and download"}
          </button>
          {message && <span role="status" className="notice notice-danger">{message}</span>}
        </div>
      </div>
    </section>
  );
}
