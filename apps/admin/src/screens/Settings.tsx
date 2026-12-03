import { useEffect, useState } from "react";
import { api, errorText, type Schemas } from "../api/client";
import { BrainSettings, DecodingSettings } from "../components/BrainSettings";
import { DeleteButton } from "../components/Destructive";
import { SpeakerModels, type SpeakerModelRow } from "../components/SpeakerModels";
import { SpeechModels, type SpeechModelRow } from "../components/SpeechModels";
import { ErrorState, Skeleton } from "../components/ui";
import { downloadJson } from "../lib/download";
import { PRESET_VALUES, reasonFor, suggestionsFor, weakChoiceNote } from "../lib/recommended";
import { useApi } from "../lib/useApi";

type Catalog = Schemas["CatalogOut"];
type Active = Schemas["ActiveSettingsOut"];
type Settings = Schemas["PipelineSettings"];
type Provider = Catalog["components"][string][number];

interface HistoryRow { version: number; settings: Record<string, unknown>; is_active: boolean; created_at: string }
type Notice = { tone: "ok" | "error"; text: string } | null;
type Tab = "stt" | "llm" | "voice" | "pre" | "seg" | "versions";

/** Provider fields on the form, grouped by tab. Component names match the catalog. */
type ProviderField = { name: keyof Settings; component: string; label: string; only?: string[] };
const TABS: { id: Tab; label: string; hint: string }[] = [
  { id: "pre", label: "1. Preprocessing", hint: "Clean-up before transcription: noise reduction and speech detection." },
  { id: "stt", label: "2. Speech-to-text", hint: "How speech becomes text: the engine, the model and how it decodes." },
  { id: "seg", label: "3. Conversation segmentation", hint: "Where one customer conversation ends and the next begins. Runs on the transcript, before speakers are separated." },
  { id: "voice", label: "4. Speakers and voice", hint: "Who spoke when (diarization), and matching a voice to a salesperson." },
  { id: "llm", label: "5. Language model", hint: "Used by four stages: speaker roles, conversation segmentation, analysis and scoring. These run in different steps of the pipeline but share one model." },
  { id: "versions", label: "Versions", hint: "Every saved version, with download and guarded delete." },
];
const TAB_FIELDS: Partial<Record<Tab, ProviderField[]>> = {
  pre: [
    { name: "denoise_provider", component: "preprocess_denoise", label: "Noise reduction" },
    { name: "vad_provider", component: "preprocess_vad", label: "Speech detection (VAD)" },
  ],
  seg: [
    { name: "segmentation_signal_provider", component: "segmentation_signal", label: "Segmentation signal" },
  ],
  voice: [
    { name: "diarization_provider", component: "diarization", label: "Speaker separation (diarization)" },
    { name: "voiceprint_provider", component: "voiceprint", label: "Voiceprint matching" },
  ],
};

const RECOMMENDED_FIELDS: Record<string, { key: string }[]> = Object.fromEntries(
  ["denoise_provider", "vad_provider", "segmentation_signal_provider", "diarization_provider", "voiceprint_provider"].map((f) => [f, suggestionsFor(f)]),
);
const ALL_FIELDS: ProviderField[] = Object.values(TAB_FIELDS).flatMap((f) => f ?? []);

export default function SettingsScreen() {
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [active, setActive] = useState<Active | null>(null);
  const [draft, setDraft] = useState<Settings | null>(null);
  const [notice, setNotice] = useState<Notice>(null);
  const [saving, setSaving] = useState(false);
  const [tab, setTab] = useState<Tab>("pre");
  const history = useApi<HistoryRow[]>("/admin/pipeline/settings/history?limit=50");
  const speech = useApi<SpeechModelRow[]>("/admin/models/speech", 3000);
  const speaker = useApi<SpeakerModelRow[]>("/admin/models/speaker", 3000);
  const preModels = useApi<SpeakerModelRow[]>("/admin/models/speaker?group=preprocess", 5000);
  const segModels = useApi<SpeakerModelRow[]>("/admin/models/speaker?group=segmentation", 5000);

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
        setNotice({ tone: "error", text: errorText(e) });
      }
    })();
  }, []);

  if (!catalog || !draft) {
    return notice ? <ErrorState message={notice.text} /> : <Skeleton />;
  }

  const patch = (p: Partial<Settings>) => setDraft({ ...draft, ...p });
  const set = <K extends keyof Settings>(name: K, value: Settings[K]) => patch({ [name]: value } as Partial<Settings>);

  async function save() {
    setSaving(true);
    try {
      const out = await api<Active>("PUT", "/admin/pipeline/settings", draft);
      setActive(out);
      setNotice({ tone: "ok", text: `Saved as version ${out.version}.` });
      history.retry();
    } catch (e) {
      setNotice({ tone: "error", text: errorText(e) });
    } finally {
      setSaving(false);
    }
  }

  async function remove(version: number) {
    try {
      await api("DELETE", `/admin/pipeline/settings/history/${version}`);
      setNotice({ tone: "ok", text: `Deleted version ${version}.` });
      history.retry();
    } catch (e) {
      setNotice({ tone: "error", text: errorText(e) });
    }
  }

  /** A local speaker model that is listed but not on disk yet cannot be selected. */
  const needsDownload = (key: string) => {
    const row = speaker.data?.find((r) => r.key === key);
    return !!row && row.state !== "ready";
  };

  /** One provider dropdown. Providers that are not implemented are shown but cannot be picked. */
  const providerSelect = (f: ProviderField) => {
    const all: Provider[] = catalog.components[f.component] ?? [];
    // Show only the allowed providers, plus the one already chosen so it is never hidden.
    const options = [...(f.only ? all.filter((p) => f.only!.includes(p.key) || p.key === draft[f.name]) : all)];
    const field = String(f.name);
    const rank = (k: string) => { const i = suggestionsFor(field).findIndex((s) => s.key === k); return i < 0 ? 99 : i; };
    options.sort((a, b) => rank(a.key) - rank(b.key));
    const current = options.find((o) => o.key === draft[f.name]);
    const why = reasonFor(field, String(draft[f.name]));
    const weak = weakChoiceNote(field, String(draft[f.name]));
    const hint = current ? `${current.gpu === "none" ? "No accelerator needed" : `GPU: ${current.gpu}`}. ${current.gpu_note}` : "";
    return (
      <label className="field" key={String(f.name)}>
        <span className="field-label">{f.label}</span>
        <select className="select" value={String(draft[f.name])} onChange={(e) => set(f.name, e.target.value as never)}>
          {options.map((p) => (
            <option key={p.key} value={p.key} disabled={!p.implemented || needsDownload(p.key)}>
              {p.label}
              {rank(p.key) < 99 ? " (Recommended)" : ""}
              {p.hosted_closed ? " (hosted, closed)" : ""}
              {p.implemented ? "" : " (not implemented yet)"}
              {p.implemented && needsDownload(p.key) ? " (download it below first)" : ""}
            </option>
          ))}
        </select>
        {hint && <span className="field-hint">{hint}</span>}
        {why && <span className="field-hint rec-why">Recommended for retail: {why}</span>}
        {weak && <span className="field-hint field-warn" role="note">{weak}</span>}
      </label>
    );
  };

  /** Lists what a tab's component still lacks, so an admin sees the gaps in one place. */
  const gaps = (fields: ProviderField[]) => {
    const missing = fields.flatMap((f) =>
      (catalog.components[f.component] ?? []).filter((p) => !p.implemented).map((p) => `${f.label}: ${p.label}`),
    );
    if (missing.length === 0) return null;
    return (
      <div className="notice" role="note">
        <strong>Not implemented yet.</strong> These options are listed for planning and cannot be selected: {missing.join("; ")}.
      </div>
    );
  };

  const sttModels = catalog.model_options["stt_model"] ?? [];
  // Local engines are not listed: a local model comes from the catalog below.
  const sttFields: ProviderField[] = [
    { name: "stt_provider", component: "stt", label: "Engine", only: ["local_model", "deepgram", "nvidia_riva"] },
  ];
  const readyModels = (speech.data ?? []).filter((m) => m.status === "ready");
  const llmFields: ProviderField[] = [{ name: "llm_provider", component: "llm", label: "Provider" }];
  const preFields = TAB_FIELDS.pre ?? [];
  const segFields = TAB_FIELDS.seg ?? [];
  const voiceFields = TAB_FIELDS.voice ?? [];
  /** Fills the fields with the retail suggestions that can run here. Nothing is saved. */
  function applyPreset() {
    const next: Partial<Settings> = { ...PRESET_VALUES };
    const skipped: string[] = [];
    for (const [field, list] of Object.entries(RECOMMENDED_FIELDS)) {
      const component = ALL_FIELDS.find((f) => String(f.name) === field)?.component ?? "";
      const usable = list.find((s) => {
        const p = (catalog!.components[component] ?? []).find((x) => x.key === s.key);
        return !!p && p.implemented && !needsDownload(s.key);
      });
      if (usable) (next as Record<string, unknown>)[field] = usable.key;
      else skipped.push(field.replace("_provider", "").replace(/_/g, " "));
    }
    const turbo = readyModels.find((m) => /large-v3-turbo/.test(m.name));
    if (turbo) { next.stt_provider = "local_model"; next.stt_model = turbo.name; }
    patch(next);
    setNotice({
      tone: "ok",
      text: skipped.length ? `Retail preset filled. Not available yet, left as is: ${skipped.join(", ")}. Review, then save.` : "Retail preset filled. Review, then save.",
    });
  }

  const currentTab = TABS.find((t) => t.id === tab) ?? TABS[0];

  return (
    <div className="stack-lg">
      <div className="row-between">
        <span className="muted small">Active version {active?.version ?? "none"}</span>
        <label className="check">
          <input type="checkbox" checked={draft.allow_hosted_closed_providers} onChange={(e) => set("allow_hosted_closed_providers", e.target.checked)} />
          Allow hosted closed-source providers
        </label>

        <div className="row" style={{ gap: 8 }}>
          <button className="btn" onClick={applyPreset} title="Fills every tab with the settings suggested for retail stores. Nothing is saved until you save.">
            Apply retail recommended preset
          </button>
          {notice && (
            <span role="status" className={notice.tone === "error" ? "notice notice-danger" : "muted small"}>{notice.text}</span>
          )}
          <button className="btn primary" onClick={save} disabled={saving}>
            {saving ? "Saving…" : "Save as new version"}
          </button>
        </div>
      </div>

      <div className="tabs" role="tablist" aria-label="Pipeline settings">
        {TABS.map((t) => (
          <button
            key={t.id}
            role="tab"
            id={`tab-${t.id}`}
            aria-selected={tab === t.id}
            aria-controls={`panel-${t.id}`}
            tabIndex={tab === t.id ? 0 : -1}
            className={tab === t.id ? "tab active" : "tab"}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`} className="stack-lg">
        <p className="muted small">{currentTab.hint}</p>

        {tab === "stt" && (
          <>
            <div className="form-grid">
              {providerSelect(sttFields[0])}
              {draft.stt_provider === "local_model" && (
                <label className="field">
                  <span className="field-label">Model</span>
                  <select className="select" value={draft.stt_model} onChange={(e) => patch({ stt_model: e.target.value })}>
                    {!readyModels.some((m) => m.name === draft.stt_model) && <option value={draft.stt_model}>{draft.stt_model} (not in the list)</option>}
                    {readyModels.map((m) => <option key={m.id} value={m.name}>{m.name}</option>)}
                  </select>
                  <span className="field-hint">Models you have added below. Add one to see it here.</span>
                </label>
              )}
            </div>
            <DecodingSettings draft={draft} onChange={patch} />
            <SpeechModels
              rows={speech.data}
              loading={speech.loading}
              error={speech.error}
              retry={speech.retry}
              activeName={draft.stt_provider === "local_model" ? draft.stt_model : null}
              onUse={(name) => {
                patch({ stt_provider: "local_model", stt_model: name });
                setNotice({ tone: "ok", text: `${name} selected. Save to apply it.` });
              }}
            />
            {gaps(sttFields)}
          </>
        )}

        {tab === "llm" && (
          <>
            <div className="form-grid">{providerSelect(llmFields[0])}</div>
            <BrainSettings draft={draft} onChange={patch} />
            {gaps(llmFields)}
          </>
        )}

        {tab === "seg" && (
          <>
            <div className="form-grid">{segFields.map(providerSelect)}</div>
            {draft.segmentation_signal_provider === "pyannote_segmentation_3" && (
              <label className="field">
                <span className="field-label">Pause that ends a conversation (seconds)</span>
                <input className="input" type="number" min={3} max={300} step={1} value={draft.segmentation_min_pause_seconds} onChange={(e) => patch({ segmentation_min_pause_seconds: Number(e.target.value) })} />
                <span className="field-hint">Speech must stop this long for the audio signal to suggest a new customer. A new voice after a short quiet moment also counts.</span>
              </label>
            )}
            {draft.segmentation_signal_provider === "sentence_transformers_multilingual" && (
              <label className="field">
                <span className="field-label">Topic change threshold (0 to 1)</span>
                <input className="input" type="number" min={0} max={1} step={0.05} value={draft.segmentation_topic_threshold} onChange={(e) => patch({ segmentation_topic_threshold: Number(e.target.value) })} />
                <span className="field-hint">The text signal suggests a new customer when the meaning before and after a quiet gap is less similar than this (cosine similarity). Higher means more splits, lower means fewer. A split also needs at least 3 seconds of quiet. Tune it on real conversations; very short sentences are not reliable.</span>
              </label>
            )}
            <SpeakerModels
              id="seg-models"
              title="Segmentation models on this machine"
              rows={segModels.data}
              loading={segModels.loading}
              error={segModels.error}
              retry={segModels.retry}
              active={{ segmentation_signal_provider: draft.segmentation_signal_provider }}
              onUse={(row) => {
                patch({ [row.setting]: row.key } as Partial<Settings>);
                setNotice({ tone: "ok", text: `${row.label} selected. Save to apply it.` });
              }}
            />
            {gaps(segFields)}
          </>
        )}

        {tab === "voice" && (
          <>
            <div className="form-grid">{voiceFields.map(providerSelect)}</div>
            <SpeakerModels
              rows={speaker.data}
              loading={speaker.loading}
              error={speaker.error}
              retry={speaker.retry}
              active={{ diarization_provider: draft.diarization_provider, voiceprint_provider: draft.voiceprint_provider }}
              onUse={(row) => {
                patch({ [row.setting]: row.key } as Partial<Settings>);
                setNotice({ tone: "ok", text: `${row.label} selected. Save to apply it.` });
              }}
            />
            {gaps(voiceFields)}
          </>
        )}

        {tab === "pre" && (
          <>
            <div className="form-grid">{preFields.map(providerSelect)}</div>
            {draft.vad_provider === "silero_v5" && (
              <div className="form-grid">
              <label className="field">
                <span className="field-label">Speech sensitivity threshold (0.1 to 0.95)</span>
                <input className="input" type="number" min={0.1} max={0.95} step={0.05} value={draft.vad_threshold} onChange={(e) => patch({ vad_threshold: Number(e.target.value) })} />
                <span className="field-hint">Lower catches quieter speech, such as soft customer replies, but may pick up more noise. Default 0.5.</span>
              </label>
              <label className="field">
                <span className="field-label">Minimum speech length (ms)</span>
                <input className="input" type="number" min={50} max={2000} step={50} value={draft.vad_min_speech_duration_ms} onChange={(e) => patch({ vad_min_speech_duration_ms: Number(e.target.value) })} />
                <span className="field-hint">Shorter sounds are ignored. Keep low so short answers like “yes” or “no” survive. Default 250.</span>
              </label>
              <label className="field">
                <span className="field-label">Silence that ends speech (ms)</span>
                <input className="input" type="number" min={50} max={5000} step={50} value={draft.vad_min_silence_duration_ms} onChange={(e) => patch({ vad_min_silence_duration_ms: Number(e.target.value) })} />
                <span className="field-hint">Silence this long splits one speech region into two. Default 500.</span>
              </label>
              <label className="field">
                <span className="field-label">Padding around speech (ms)</span>
                <input className="input" type="number" min={0} max={500} step={10} value={draft.vad_speech_pad_ms} onChange={(e) => patch({ vad_speech_pad_ms: Number(e.target.value) })} />
                <span className="field-hint">Extra audio kept before and after each speech region so word starts and ends are not cut. Default 30.</span>
              </label>
              </div>
            )}
            <SpeakerModels
              id="pre-models"
              title="Preprocessing models on this machine"
              rows={preModels.data}
              loading={preModels.loading}
              error={preModels.error}
              retry={preModels.retry}
              active={{ denoise_provider: draft.denoise_provider, vad_provider: draft.vad_provider }}
              onUse={(row) => {
                patch({ [row.setting]: row.key } as Partial<Settings>);
                setNotice({ tone: "ok", text: `${row.label} selected. Save to apply it.` });
              }}
            />
            {gaps(preFields)}
          </>
        )}

        {tab === "versions" && (
          <section className="stack" aria-labelledby="versions-heading">
            <h3 id="versions-heading" style={{ fontSize: 14 }}>Saved versions</h3>
            <p className="muted small">Every save is kept. A run keeps the version it started with. The active version and any version a run used cannot be deleted.</p>
            {history.loading && <Skeleton />}
            {history.error && <ErrorState message={history.error} onRetry={history.retry} />}
            {history.data && history.data.length > 0 && (
              <div className="table-wrap">
                <table className="data">
                  <thead>
                    <tr>
                      <th scope="col">Version</th>
                      <th scope="col">Saved</th>
                      <th scope="col">Status</th>
                      <th scope="col"><span className="sr-only">Actions</span></th>
                    </tr>
                  </thead>
                  <tbody>
                    {history.data.map((v) => (
                      <tr key={v.version}>
                        <td className="num">{v.version}</td>
                        <td className="muted">{new Date(v.created_at).toLocaleString()}</td>
                        <td>{v.is_active ? <span className="badge ok">Active</span> : <span className="muted">Saved</span>}</td>
                        <td>
                          <span className="row" style={{ justifyContent: "flex-end", gap: 8 }}>
                            <button className="btn sm" onClick={() => downloadJson(`pipeline-settings-v${v.version}.json`, v.settings)}>Download JSON</button>
                            {v.is_active ? (
                              <DeleteButton label="Delete version" disabledReason="Active" onConfirm={async () => {}} />
                            ) : (
                              <DeleteButton label="Delete version" onConfirm={() => remove(v.version)} />
                            )}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        )}
      </div>
    </div>
  );
}
