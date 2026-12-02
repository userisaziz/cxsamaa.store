import { useEffect, useState } from "react";
import { api, errorText, type Schemas } from "../api/client";

type Raw = Schemas["RawObjectOut"];
type RunStatus = Schemas["RunStatusOut"];

export default function Runs() {
  const [objects, setObjects] = useState<Raw[]>([]);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [recordingId, setRecordingId] = useState("");
  const [status, setStatus] = useState<RunStatus | null>(null);
  const [stage, setStage] = useState("");
  const [message, setMessage] = useState("");

  async function refresh() {
    try {
      setObjects(await api<Raw[]>("GET", "/admin/runs/raw-objects"));
      setMessage("");
    } catch (e) {
      setMessage(errorText(e));
    }
  }
  useEffect(() => {
    refresh();
  }, []);

  async function startSelected() {
    const ids = objects
      .filter((o) => selected.has(o.key) && o.recording_id)
      .map((o) => o.recording_id as string);
    if (ids.length === 0) return setMessage("Select uploads that already have a recording.");
    try {
      const out = await api<Schemas["StartRunsOut"]>("POST", "/admin/runs", {
        recording_ids: ids,
      });
      setMessage(`Started ${out.started.length}, skipped ${out.skipped.length}.`);
    } catch (e) {
      setMessage(errorText(e));
    }
  }

  async function control(action: "pause" | "resume" | "cancel") {
    if (!recordingId) return setMessage("Enter a recording id.");
    try {
      setStatus(await api<RunStatus>("POST", `/admin/runs/${recordingId}/${action}`));
      setMessage(`${action}: done`);
    } catch (e) {
      setMessage(errorText(e));
    }
  }

  async function rerun() {
    if (!recordingId || !stage) return setMessage("Enter a recording id and a stage.");
    try {
      setStatus(await api<RunStatus>("POST", `/admin/runs/${recordingId}/rerun-from/${stage}`));
      setMessage(`Rerun from ${stage} queued.`);
    } catch (e) {
      setMessage(errorText(e));
    }
  }

  return (
    <section>
      <h2>Raw uploads</h2>
      <button onClick={refresh}>Refresh</button>
      <table>
        <thead>
          <tr>
            <th />
            <th>Key</th>
            <th>Size</th>
            <th>Recording</th>
            <th>New</th>
          </tr>
        </thead>
        <tbody>
          {objects.map((o) => (
            <tr key={o.key}>
              <td>
                <input
                  type="checkbox"
                  checked={selected.has(o.key)}
                  onChange={(e) => {
                    const next = new Set(selected);
                    e.target.checked ? next.add(o.key) : next.delete(o.key);
                    setSelected(next);
                  }}
                />
              </td>
              <td>{o.key}</td>
              <td>{o.size}</td>
              <td>{o.recording_id ?? "—"}</td>
              <td>{o.is_new ? "yes" : "no"}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <button onClick={startSelected}>Start selected</button>

      <h2>Run control</h2>
      <label>
        Recording id{" "}
        <input value={recordingId} onChange={(e) => setRecordingId(e.target.value)} />
      </label>
      <div>
        <button onClick={() => control("pause")}>Pause</button>{" "}
        <button onClick={() => control("resume")}>Resume</button>{" "}
        <button onClick={() => control("cancel")}>Cancel</button>
      </div>
      <label>
        Rerun from stage{" "}
        <select value={stage} onChange={(e) => setStage(e.target.value)}>
          <option value="">—</option>
          {["preprocess", "stt", "diarization", "turns", "roles", "segmentation", "extract-audio", "analyze", "scoring"].map(
            (s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ),
          )}
        </select>
      </label>{" "}
      <button onClick={rerun}>Rerun</button>
      {status && (
        <pre>{JSON.stringify(status, null, 2)}</pre>
      )}
      {message && <p role="status">{message}</p>}
    </section>
  );
}
