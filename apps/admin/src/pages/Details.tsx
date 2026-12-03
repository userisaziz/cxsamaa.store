import { ArrowLeft, Download } from "lucide-react";
import { useEffect, useState } from "react";
import { api, errorText } from "../api/client";
import { DeleteButton } from "../components/Destructive";
import { Card, CardHead, EmptyState, ErrorState, Loading, PageHead, Skeleton, StatusBadge } from "../components/ui";
import { downloadCsv } from "../lib/csv";
import { useApi } from "../lib/useApi";
import type { AppUser, Brand, Salesperson, Store } from "../lib/types";
import { ROLE_LABEL } from "../lib/types";

interface StoreMetrics { store_id: string; name: string; total_salespeople: number; total_recordings: number; total_conversations: number; avg_performance_score: number | null; top_objection: string | null }
interface Performance { salesperson_id: string; name: string; total_conversations: number; avg_greeting_score: number | null; avg_discovery_score: number | null; avg_product_knowledge_score: number | null; avg_objection_handling_score: number | null; avg_overall_score: number | null }
interface EnrollmentStatus { salesperson_id: string; consent: string | null; voiceprint_id: string | null; voiceprint_status: string | null }

const score = (v: number | null | undefined) => (v === null || v === undefined ? "Not enough data" : `${v.toFixed(0)} / 100`);

function BackLink({ onBack, label }: { onBack: () => void; label: string }) {
  return <button className="btn sm" onClick={onBack} style={{ marginBottom: 12 }}><ArrowLeft size={14} aria-hidden="true" /> {label}</button>;
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return <label className="small muted" style={{ display: "grid", gap: 6 }}>{label}{children}</label>;
}

export function BrandDetail({ id, onBack, onOpenStore }: { id: string; onBack: () => void; onOpenStore: (id: string) => void }) {
  const brand = useApi<Brand>(`/brands/${id}`);
  const stores = useApi<Store[]>(`/stores?brand_id=${id}`);
  const users = useApi<AppUser[]>("/admin/users");
  const [name, setName] = useState("");
  const [desc, setDesc] = useState("");
  const [message, setMessage] = useState("");
  useEffect(() => { if (brand.data) { setName(brand.data.name); setDesc(brand.data.description ?? ""); } }, [brand.data]);
  if (brand.loading) return <Loading />;
  if (brand.error) return <ErrorState message={brand.error} onRetry={brand.retry} />;
  if (!brand.data) return null;
  const members = (users.data ?? []).filter((u) => u.brand_id === id);
  return (
    <>
      <BackLink onBack={onBack} label="All brands" />
      <PageHead title={brand.data.name} sub={`${stores.data?.length ?? "…"} store(s) · ${members.length} team member(s)`} />
      <div className="grid split-2">
        <Card>
          <CardHead title="Details" sub="Changes are audited." />
          <div style={{ display: "grid", gap: 12, maxWidth: 480 }}>
            <Field label="Brand name"><input className="input" value={name} onChange={(e) => setName(e.target.value)} /></Field>
            <Field label="Description"><input className="input" value={desc} onChange={(e) => setDesc(e.target.value)} /></Field>
            <div><button className="btn primary" disabled={name.trim().length < 2} onClick={async () => {
              try { await api("PUT", `/brands/${id}`, { name: name.trim(), description: desc.trim() || null }); setMessage("Saved."); brand.retry(); } catch (e) { setMessage(errorText(e)); }
            }}>Save changes</button></div>
            {message && <p role="status" className="muted small">{message}</p>}
          </div>
        </Card>
        <Card>
          <CardHead title="Danger zone" sub="A brand can be deleted only when it has no stores and no users." />
          <DeleteButton label="Delete brand" onConfirm={async () => {
            try { await api("DELETE", `/brands/${id}`); onBack(); } catch (e) { setMessage(errorText(e)); }
          }} />
        </Card>
      </div>
      <div style={{ marginTop: 16 }} className="grid split-2">
        <Card>
          <CardHead title="Stores" sub="Locations under this brand" />
          {stores.loading && <Skeleton />}
          {stores.data && stores.data.length === 0 && <EmptyState title="No stores yet" body="Add stores from the onboarding flow." />}
          {stores.data && stores.data.map((s) => (
            <div key={s.id} className="stat-row" style={{ gridTemplateColumns: "minmax(0,1fr) auto" }}>
              <button className="row-link" onClick={() => onOpenStore(s.id)}>{s.name}</button>
              <span className="muted small">{s.location ?? "No location"}</span>
            </div>
          ))}
        </Card>
        <Card>
          <CardHead title="Team" sub="Accounts scoped to this brand" />
          {users.loading && <Skeleton />}
          {members.length === 0 && !users.loading && <EmptyState title="No team members" body="Invite managers and operations staff from Team & Access." />}
          {members.map((u) => (
            <div key={u.id} className="stat-row" style={{ gridTemplateColumns: "minmax(0,1fr) auto" }}>
              <span>{u.full_name}<div className="muted small">{u.email}</div></span>
              <StatusBadge tone="neutral">{ROLE_LABEL[u.role]}</StatusBadge>
            </div>
          ))}
        </Card>
      </div>
    </>
  );
}

export function StoreDetail({ id, onBack, onOpenSalesperson }: { id: string; onBack: () => void; onOpenSalesperson: (id: string) => void }) {
  const store = useApi<Store>(`/stores/${id}`);
  const people = useApi<Salesperson[]>(`/salespeople?store_id=${id}`);
  const metrics = useApi<StoreMetrics>(`/stores/${id}/metrics`);
  const [name, setName] = useState("");
  const [loc, setLoc] = useState("");
  const [message, setMessage] = useState("");
  useEffect(() => { if (store.data) { setName(store.data.name); setLoc(store.data.location ?? ""); } }, [store.data]);
  if (store.loading) return <Loading />;
  if (store.error) return <ErrorState message={store.error} onRetry={store.retry} />;
  if (!store.data) return null;
  return (
    <>
      <BackLink onBack={onBack} label="All stores" />
      <PageHead title={store.data.name} sub={store.data.location ?? "No location recorded"} />
      <div className="grid kpis">
        <Card><div className="kpi-label">Salespeople</div><div className="kpi-value">{metrics.data?.total_salespeople ?? "Not recorded"}</div></Card>
        <Card><div className="kpi-label">Recordings</div><div className="kpi-value">{metrics.data?.total_recordings ?? "Not recorded"}</div></Card>
        <Card><div className="kpi-label">Interactions</div><div className="kpi-value">{metrics.data?.total_conversations ?? "Not recorded"}</div></Card>
        <Card><div className="kpi-label">Average performance</div><div className="kpi-value" style={{ fontSize: 22 }}>{score(metrics.data?.avg_performance_score)}</div></Card>
      </div>
      <div className="grid split-2" style={{ marginTop: 16 }}>
        <Card>
          <CardHead title="Details" sub="Changes are audited." />
          <div style={{ display: "grid", gap: 12, maxWidth: 480 }}>
            <Field label="Store name"><input className="input" value={name} onChange={(e) => setName(e.target.value)} /></Field>
            <Field label="Location"><input className="input" value={loc} onChange={(e) => setLoc(e.target.value)} /></Field>
            <div><button className="btn primary" disabled={!name.trim()} onClick={async () => {
              try { await api("PUT", `/stores/${id}`, { name: name.trim(), location: loc.trim() || null }); setMessage("Saved."); store.retry(); } catch (e) { setMessage(errorText(e)); }
            }}>Save changes</button></div>
            {message && <p role="status" className="muted small">{message}</p>}
          </div>
          <div style={{ marginTop: 20, borderTop: "1px solid var(--border)", paddingTop: 16 }}>
            <DeleteButton label="Delete store" disabledReason={people.data && people.data.length > 0 ? `Move or remove the ${people.data.length} salesperson(s) first.` : undefined}
              onConfirm={async () => { try { await api("DELETE", `/stores/${id}`); onBack(); } catch (e) { setMessage(errorText(e)); } }} />
          </div>
        </Card>
        <Card>
          <CardHead title="Salesperson roster" sub="Click a name to open the profile" />
          {people.loading && <Skeleton />}
          {people.data && people.data.length === 0 && <EmptyState title="No salespeople in this store" body="Add them from Salespeople or onboarding." />}
          {people.data && people.data.map((p) => (
            <div key={p.id} className="stat-row" style={{ gridTemplateColumns: "minmax(0,1fr) auto" }}>
              <button className="row-link" onClick={() => onOpenSalesperson(p.id)}>{p.name}</button>
              <span className="muted small">{p.shift ?? "No shift"}</span>
            </div>
          ))}
          {metrics.data && <p className="muted small" style={{ marginTop: 12 }}>Top objection (detected): {metrics.data.top_objection ?? "none detected"}.</p>}
        </Card>
      </div>
    </>
  );
}

export function SalespersonDetail({ id, onBack }: { id: string; onBack: () => void }) {
  const sp = useApi<Salesperson>(`/salespeople/${id}`);
  const perf = useApi<Performance>(`/salespeople/${id}/performance`);
  const enrol = useApi<EnrollmentStatus>(`/enrollment/status/${id}`);
  const [name, setName] = useState("");
  const [shift, setShift] = useState("");
  const [device, setDevice] = useState("");
  const [message, setMessage] = useState("");
  useEffect(() => { if (sp.data) { setName(sp.data.name); setShift(sp.data.shift ?? ""); setDevice(sp.data.device_number ?? ""); } }, [sp.data]);
  if (sp.loading) return <Loading />;
  if (sp.error) return <ErrorState message={sp.error} onRetry={sp.retry} />;
  if (!sp.data) return null;
  const p = perf.data;
  return (
    <>
      <BackLink onBack={onBack} label="All salespeople" />
      <PageHead title={sp.data.name} sub={`Shift: ${sp.data.shift ?? "not set"} · Device: ${sp.data.device_number ?? "not assigned"}`} />
      <div className="grid split-2">
        <Card>
          <CardHead title="Profile" sub="Changes are audited." />
          <div style={{ display: "grid", gap: 12, maxWidth: 480 }}>
            <Field label="Name"><input className="input" value={name} onChange={(e) => setName(e.target.value)} /></Field>
            <Field label="Shift"><input className="input" value={shift} onChange={(e) => setShift(e.target.value)} /></Field>
            <Field label="Device number"><input className="input" value={device} onChange={(e) => setDevice(e.target.value)} /></Field>
            <div><button className="btn primary" disabled={!name.trim()} onClick={async () => {
              try { await api("PUT", `/salespeople/${id}`, { name: name.trim(), shift: shift.trim() || null, device_number: device.trim() || null }); setMessage("Saved."); sp.retry(); } catch (e) { setMessage(errorText(e)); }
            }}>Save changes</button></div>
            {message && <p role="status" className="muted small">{message}</p>}
          </div>
          <div style={{ marginTop: 20, borderTop: "1px solid var(--border)", paddingTop: 16 }}>
            <DeleteButton label="Delete salesperson" onConfirm={async () => { try { await api("DELETE", `/salespeople/${id}`); onBack(); } catch (e) { setMessage(errorText(e)); } }} />
            <p className="muted small" style={{ marginTop: 8 }}>A salesperson with recordings or consent records cannot be deleted, because their history must be kept.</p>
          </div>
        </Card>
        <Card>
          <CardHead title="Performance" sub={p ? `${p.total_conversations} interaction(s)` : "Loading"} />
          {perf.loading && <Skeleton />}
          {perf.error && <ErrorState message={perf.error} onRetry={perf.retry} />}
          {p && (
            <div style={{ display: "grid", gap: 10 }}>
              {[["Greeting", p.avg_greeting_score], ["Needs discovery", p.avg_discovery_score], ["Product knowledge", p.avg_product_knowledge_score], ["Objection handling", p.avg_objection_handling_score], ["Overall", p.avg_overall_score]].map(([label, value]) => (
                <div key={label as string} className="stat-row" style={{ gridTemplateColumns: "minmax(0,1fr) auto" }}>
                  <span>{label as string}</span><span className="stat-value">{score(value as number | null)}</span>
                </div>
              ))}
              <p className="muted small">Verified conversion needs POS or CRM outcome data. It is not connected yet, so no conversion figure is shown.</p>
            </div>
          )}
        </Card>
      </div>
      <div style={{ marginTop: 16 }}>
        <Card>
          <CardHead title="Voice enrollment and consent" sub="Consent is given by the person. Record it only after they agree in front of you. Voiceprints are never shown." />
          {enrol.loading && <Skeleton />}
          {enrol.error && <ErrorState message={enrol.error} onRetry={enrol.retry} />}
          {enrol.data && (
            <div style={{ display: "flex", gap: 12, flexWrap: "wrap", alignItems: "center" }}>
              <StatusBadge tone={enrol.data.consent === "granted" ? "ok" : "neutral"}>Consent: {enrol.data.consent ?? "not recorded"}</StatusBadge>
              <StatusBadge tone={enrol.data.voiceprint_status === "enrolled" ? "ok" : enrol.data.voiceprint_status === "failed" ? "bad" : "neutral"}>
                Voiceprint: {enrol.data.voiceprint_status ?? "not started"}
              </StatusBadge>
              <div className="spacer" />
              {enrol.data.consent !== "granted" ? (
                <button className="btn primary" onClick={async () => { try { await api("POST", "/enrollment/consent", { salesperson_id: id }); enrol.retry(); } catch (e) { setMessage(errorText(e)); } }}>Record consent</button>
              ) : (
                <button className="btn" onClick={async () => { try { await api("POST", "/enrollment/withdraw", { salesperson_id: id }); enrol.retry(); } catch (e) { setMessage(errorText(e)); } }}>Withdraw consent</button>
              )}
              <button className="btn sm" onClick={() => downloadCsv(`salesperson-${id}.csv`, [{ salesperson_id: id, consent: enrol.data?.consent ?? "", voiceprint_status: enrol.data?.voiceprint_status ?? "" }])}>
                <Download size={14} aria-hidden="true" /> Export status
              </button>
            </div>
          )}
        </Card>
      </div>
    </>
  );
}
