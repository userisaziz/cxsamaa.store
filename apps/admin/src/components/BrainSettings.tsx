import { useState } from "react";
import { api, errorText, type Schemas } from "../api/client";
import { useApi } from "../lib/useApi";
import { DeleteButton } from "./Destructive";
import { ErrorState, Skeleton } from "./ui";

type Settings = Schemas["PipelineSettings"];

interface Endpoint {
  id: string;
  name: string;
  base_url: string;
  model: string;
  api_key_env: string;
  temperature: number;
  max_tokens: number;
  timeout_seconds: number;
  last_test_ok: boolean | null;
  last_test_ms: number | null;
}

/**
 * Language-model endpoints. Nothing is built in: an admin adds an address and a
 * model name, tests it, and uses it. Using an endpoint copies its address, model
 * and sampling values into the settings version, so a saved version keeps working
 * if the endpoint is later changed or deleted. API keys are never entered here;
 * an endpoint names a server environment variable that holds its key.
 */
export function BrainSettings({ draft, onChange }: { draft: Settings; onChange: (patch: Partial<Settings>) => void }) {
  const endpoints = useApi<Endpoint[]>("/admin/models/llm", 5000);
  const [form, setForm] = useState({ name: "", base_url: "", model: "", api_key_env: "" });
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const inUse = (e: Endpoint) => draft.llm_provider === "openai_compatible_open_weights" && draft.llm_base_url === e.base_url && draft.llm_model === e.model;

  async function run(label: string, action: () => Promise<unknown>) {
    setBusy(label);
    setMessage(null);
    try {
      await action();
      endpoints.retry();
    } catch (e) {
      setMessage(errorText(e));
    } finally {
      setBusy(null);
    }
  }

  const add = () =>
    run("add", async () => {
      await api("POST", "/admin/models/llm", { ...form, name: form.name.trim(), base_url: form.base_url.trim(), model: form.model.trim() });
      setForm({ name: "", base_url: "", model: "", api_key_env: "" });
    });

  function use(e: Endpoint) {
    onChange({
      llm_provider: "openai_compatible_open_weights",
      llm_base_url: e.base_url,
      llm_model: e.model,
      llm_temperature: e.temperature,
      llm_max_tokens: e.max_tokens,
      llm_timeout_seconds: e.timeout_seconds,
    });
    setMessage(`${e.name} selected. Save to apply it.`);
  }

  return (
    <section className="stack" aria-labelledby="brain-heading">
      <h3 id="brain-heading" style={{ fontSize: 14 }}>Language model endpoints</h3>
      <p className="muted small">
        Analysis, role classification, segmentation and scoring call the endpoint you use. Add any server that speaks chat completions, including the local bridge for a command-line agent.
      </p>

      {endpoints.loading && !endpoints.data && <Skeleton />}
      {endpoints.error && <ErrorState message={endpoints.error} onRetry={endpoints.retry} />}
      {endpoints.data && endpoints.data.length === 0 && <p className="muted small">No endpoints yet. Add one below.</p>}
      {endpoints.data && endpoints.data.length > 0 && (
        <div className="table-wrap">
          <table className="data">
            <thead>
              <tr>
                <th scope="col">Endpoint</th>
                <th scope="col">Model</th>
                <th scope="col">Last test</th>
                <th scope="col"><span className="sr-only">Actions</span></th>
              </tr>
            </thead>
            <tbody>
              {endpoints.data.map((e) => (
                <tr key={e.id}>
                  <td>
                    <div style={{ fontWeight: 500 }}>{e.name}{inUse(e) ? <span className="badge ok" style={{ marginLeft: 8 }}>In use</span> : null}</div>
                    <div className="muted small">{e.base_url}{e.api_key_env ? `, key from ${e.api_key_env}` : ""}</div>
                  </td>
                  <td>{e.model}</td>
                  <td>
                    {e.last_test_ok === null && <span className="muted small">Not tested</span>}
                    {e.last_test_ok === true && <span className="badge ok">Replied in {((e.last_test_ms ?? 0) / 1000).toFixed(1)} s</span>}
                    {e.last_test_ok === false && <span className="notice notice-danger small">Failed</span>}
                  </td>
                  <td>
                    <span className="row" style={{ justifyContent: "flex-end", gap: 8 }}>
                      <button className="btn sm" disabled={busy !== null} onClick={() => run(`test-${e.id}`, () => api("POST", `/admin/models/llm/${e.id}/test`))}>
                        {busy === `test-${e.id}` ? "Testing…" : "Test"}
                      </button>
                      {!inUse(e) ? <button className="btn sm primary" onClick={() => use(e)}>Use</button> : null}
                      {!inUse(e) ? <DeleteButton label="Delete" onConfirm={() => run("delete", () => api("DELETE", `/admin/models/llm/${e.id}`))} /> : null}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div className="stack" role="group" aria-label="Add a language model endpoint">
        <h4 style={{ fontSize: 13 }}>Add an endpoint</h4>
        <div className="form-grid">
          <label className="field">
            <span className="field-label">Name</span>
            <input className="input" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="claude-code-bridge" />
          </label>
          <label className="field">
            <span className="field-label">Address</span>
            <input className="input" value={form.base_url} onChange={(e) => setForm({ ...form, base_url: e.target.value })} placeholder="http://127.0.0.1:8765/v1" />
          </label>
          <label className="field">
            <span className="field-label">Model name</span>
            <input className="input" value={form.model} onChange={(e) => setForm({ ...form, model: e.target.value })} placeholder="Model name as the server expects it" />
          </label>
          <label className="field">
            <span className="field-label">Key variable (optional)</span>
            <input className="input" value={form.api_key_env} onChange={(e) => setForm({ ...form, api_key_env: e.target.value.toUpperCase() })} placeholder="LLM_KEY_CLAUDE" />
            <span className="field-hint">The name of a server environment variable, starting with LLM_KEY_. The key itself is set on the server, never here.</span>
          </label>
        </div>
        <div className="form-actions">
          <button className="btn primary" onClick={add} disabled={busy !== null || !form.name.trim() || !form.base_url.trim() || !form.model.trim()}>
            {busy === "add" ? "Adding…" : "Add endpoint"}
          </button>
        </div>
      </div>

      <div className="stack" role="group" aria-label="Settings for this version">
        <h4 style={{ fontSize: 13 }}>Settings for this version</h4>
        <div className="form-grid">
          <label className="field">
            <span className="field-label">Temperature</span>
            <input className="input" type="number" min={0} max={1} step={0.05} value={draft.llm_temperature} onChange={(e) => onChange({ llm_temperature: Number(e.target.value) })} />
            <span className="field-hint">Lower is more consistent. 0.1 suits scoring and classification.</span>
          </label>
          <label className="field">
            <span className="field-label">Max response tokens</span>
            <input className="input" type="number" min={64} max={16384} step={64} value={draft.llm_max_tokens} onChange={(e) => onChange({ llm_max_tokens: Number(e.target.value) })} />
          </label>
          <label className="field">
            <span className="field-label">Timeout (seconds)</span>
            <input className="input" type="number" min={5} max={900} step={5} value={draft.llm_timeout_seconds} onChange={(e) => onChange({ llm_timeout_seconds: Number(e.target.value) })} />
            <span className="field-hint">A command-line agent can take several seconds per call. Raise this if calls time out.</span>
          </label>
          <label className="field">
            <span className="field-label">Minimum confidence to keep a result</span>
            <input className="input" type="number" min={0} max={100} step={5} value={draft.analysis_min_confidence} onChange={(e) => onChange({ analysis_min_confidence: Number(e.target.value) })} />
            <span className="field-hint">Analysis the model rates below this is discarded. Lower it for short or noisy audio.</span>
          </label>
        </div>
      </div>
      {message && <p role="status" className="muted small">{message}</p>}
    </section>
  );
}

/** Speech-to-text decoding options that change accuracy and speed. */
export function DecodingSettings({ draft, onChange }: { draft: Settings; onChange: (patch: Partial<Settings>) => void }) {
  return (
    <section className="stack" aria-labelledby="decode-heading">
      <h3 id="decode-heading" style={{ fontSize: 14 }}>Speech-to-text decoding</h3>
      <div className="form-grid">
        <label className="field">
          <span className="field-label">Beam size</span>
          <input className="input" type="number" min={1} max={10} value={draft.stt_beam_size} onChange={(e) => onChange({ stt_beam_size: Number(e.target.value) })} />
          <span className="field-hint">1 is fastest. Higher searches more options and is usually more accurate.</span>
        </label>
        <label className="field">
          <span className="field-label">Language</span>
          <input className="input" value={draft.stt_language ?? ""} placeholder="Auto-detect" onChange={(e) => onChange({ stt_language: e.target.value.trim() || null })} />
          <span className="field-hint">Two-letter code such as en or hi. Leave empty to auto-detect.</span>
        </label>
        <label className="field field-wide">
          <span className="field-label">Vocabulary hints</span>
          <textarea className="input" rows={2} maxLength={500} value={draft.stt_initial_prompt ?? ""} placeholder="Store brand names and product terms, for example: Samaa, Himalaya Jacket" onChange={(e) => onChange({ stt_initial_prompt: e.target.value || null })} />
          <span className="field-hint">Names and terms the speaker is likely to use. Helps the speech model spell them correctly.</span>
        </label>
      </div>
    </section>
  );
}
