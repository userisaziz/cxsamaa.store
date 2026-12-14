import { reasonFor } from "../lib/recommended";
import { useState } from "react";
import { api, errorText } from "../api/client";
import { DeleteButton } from "./Destructive";
import { ErrorState, Skeleton } from "./ui";

export interface SpeakerModelRow {
  key: string;
  setting: string;
  label: string;
  note: string;
  state: "not_downloaded" | "downloading" | "ready" | "error";
  approx_mb: number;
  size_mb: number;
  error: string | null;
}

/**
 * Speaker models on this machine: the diarization and voiceprint models that run
 * locally. An admin downloads one here, then uses it. A run never downloads anything.
 */
export function SpeakerModels({
  rows, loading, error, retry, active, onUse, title = "Speaker models on this machine", id = "speaker-models",
}: {
  title?: string;
  id?: string;
  rows: SpeakerModelRow[] | null;
  loading: boolean;
  error: string | null;
  retry: () => void;
  /** Currently selected provider key for each setting. */
  active: Record<string, string>;
  onUse: (row: SpeakerModelRow) => void;
}) {
  const [message, setMessage] = useState<string | null>(null);

  async function call(method: "POST" | "DELETE", row: SpeakerModelRow) {
    setMessage(null);
    try {
      await api(method, method === "POST" ? `/admin/models/speaker/${row.key}/download` : `/admin/models/speaker/${row.key}`);
      retry();
    } catch (e) {
      setMessage(errorText(e));
    }
  }

  return (
    <section className="stack" aria-labelledby={`${id}-heading`}>
      <h3 id={`${id}-heading`} style={{ fontSize: 14 }}>{title}</h3>
      <p className="muted small">
        Download a model once, then use it. Runs never download anything, so a model must be ready before you select it.
      </p>
      {loading && !rows && <Skeleton />}
      {error && <ErrorState message={error} onRetry={retry} />}
      {rows && (
        <div className="table-wrap">
          <table className="data">
            <thead>
              <tr>
                <th scope="col">Model</th>
                <th scope="col" className="num">Size</th>
                <th scope="col">Status</th>
                <th scope="col"><span className="sr-only">Actions</span></th>
              </tr>
            </thead>
            <tbody>
              {rows.map((m) => {
                const inUse = active[m.setting] === m.key;
                return (
                  <tr key={m.key}>
                    <td>
                      <div style={{ fontWeight: 500 }}>
                        {m.label}{inUse ? <span className="badge ok" style={{ marginLeft: 8 }}>In use</span> : null}{reasonFor(m.setting, m.key) ? <span className="badge rec" style={{ marginLeft: 8 }} title={reasonFor(m.setting, m.key) ?? ""}>Recommended</span> : null}
                      </div>
                      <div className="muted small">{m.note}</div>
                    </td>
                    <td className="num">{m.state === "ready" ? `${Math.round(m.size_mb)} MB` : `about ${m.approx_mb} MB`}</td>
                    <td>
                      {m.state === "not_downloaded" && <span className="muted small">Not downloaded</span>}
                      {m.state === "downloading" && <span className="muted small">Downloading…</span>}
                      {m.state === "ready" && <span className="badge ok">Ready</span>}
                      {m.state === "error" && <span className="notice notice-danger small" title={m.error ?? ""}>{m.error ?? "Failed"}</span>}
                    </td>
                    <td>
                      <span className="row" style={{ justifyContent: "flex-end", gap: 8 }}>
                        {m.state === "ready" && !inUse ? <button className="btn sm primary" onClick={() => onUse(m)}>Use</button> : null}
                        {(m.state === "not_downloaded" || m.state === "error") ? (
                          <button className="btn sm primary" onClick={() => call("POST", m)}>{m.state === "error" ? "Try again" : "Download"}</button>
                        ) : null}
                        {m.state === "ready" && !inUse ? <DeleteButton label="Delete" onConfirm={() => call("DELETE", m)} /> : null}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {message && <span role="status" className="notice notice-danger">{message}</span>}
    </section>
  );
}
