import { useEffect, useState } from "react";
import { api, errorText, type Schemas } from "../api/client";

type Catalog = Schemas["CatalogOut"];
type Active = Schemas["ActiveSettingsOut"];
type Settings = Schemas["PipelineSettings"];

export default function SettingsScreen() {
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [active, setActive] = useState<Active | null>(null);
  const [draft, setDraft] = useState<Settings | null>(null);
  const [message, setMessage] = useState("");

  useEffect(() => {
    (async () => {
      try {
        const [c, a] = await Promise.all([
          api<Catalog>("GET", "/admin/pipeline/catalog"),
          api<Active>("GET", "/admin/pipeline/settings"),
        ]);
        setCatalog(c);
        setActive(a);
        setDraft(a.settings);
      } catch (e) {
        setMessage(errorText(e));
      }
    })();
  }, []);

  if (!catalog || !draft) return <p>{message || "Loading…"}</p>;

  const field = (name: keyof Settings) => (value: string | number | boolean | null) =>
    setDraft({ ...draft, [name]: value } as Settings);

  async function save() {
    try {
      const out = await api<Active>("PUT", "/admin/pipeline/settings", draft);
      setActive(out);
      setMessage(`Saved as version ${out.version}.`);
    } catch (e) {
      setMessage(errorText(e));
    }
  }

  const providerSelect = (name: keyof Settings, component: string) => {
    const options = catalog.components[component] ?? [];
    return (
      <label key={name}>
        {component}{" "}
        <select
          value={String(draft[name])}
          onChange={(e) => field(name)(e.target.value)}
        >
          {options.map((p) => (
            <option key={p.key} value={p.key} disabled={!p.implemented}>
              {p.label}
              {p.hosted_closed ? " (hosted, closed)" : ""}
              {p.implemented ? "" : " — not implemented"}
            </option>
          ))}
        </select>
        <small>
          {" "}
          GPU: {options.find((o) => o.key === draft[name])?.gpu ?? "?"}
          {" — "}
          {options.find((o) => o.key === draft[name])?.gpu_note ?? ""}
        </small>
      </label>
    );
  };

  return (
    <section>
      <h2>Pipeline settings</h2>
      <p>Active version: {active?.version}</p>
      {providerSelect("stt_provider", "stt")}
      <label>
        STT model{" "}
        <select value={draft.stt_model} onChange={(e) => field("stt_model")(e.target.value)}>
          {(catalog.model_options["stt_model"] ?? []).map((m) => (
            <option key={m.value} value={m.value}>
              {m.label} — GPU {m.gpu}, ~{m.approx_memory_gb} GB
            </option>
          ))}
        </select>
      </label>
      {providerSelect("diarization_provider", "diarization")}
      {providerSelect("voiceprint_provider", "voiceprint")}
      {providerSelect("llm_provider", "llm")}
      <label>
        Allow hosted closed providers{" "}
        <input
          type="checkbox"
          checked={draft.allow_hosted_closed_providers}
          onChange={(e) => field("allow_hosted_closed_providers")(e.target.checked)}
        />
      </label>
      <div>
        <button onClick={save}>Save new version</button>
      </div>
      {message && <p role="status">{message}</p>}
    </section>
  );
}
