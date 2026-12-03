import { api, errorText } from "../api/client";
import { useState } from "react";
import { Card, CardHead, EmptyState, ErrorState, Skeleton, StatusBadge } from "./ui";
import { useApi } from "../lib/useApi";

interface Consent { id: string; salesperson_id: string; status: string; consent_text_version: string; created_at: string }
interface Voiceprint { id: string; salesperson_id: string; status: string; sample_count: number; engine: string; notes: string | null }

/** Consent records and voiceprint review. Voiceprints and sample URLs are never displayed. */
export function EnrollmentAdmin() {
  const consents = useApi<Consent[]>("/admin/enrollment/consents");
  const prints = useApi<Voiceprint[]>("/admin/enrollment/voiceprints");
  const [message, setMessage] = useState("");

  async function act(fn: () => Promise<unknown>) {
    setMessage("");
    try { await fn(); consents.retry(); prints.retry(); } catch (e) { setMessage(errorText(e)); }
  }

  return (
    <Card>
      <CardHead title="Voice enrollment and consent" sub="Consent and biometric controls. Every change is audited. Reject any voiceprint that looks wrong; deleting removes the voiceprint and its samples." />
      <div className="grid split-even">
        <div>
          <h3 style={{ fontSize: 14, marginBottom: 8 }}>Consent records</h3>
          {consents.loading && <Skeleton lines={2} />}
          {consents.error && <ErrorState message={consents.error} onRetry={consents.retry} />}
          {consents.data && consents.data.length === 0 && <EmptyState title="No consent recorded" body="Record consent from a salesperson's profile." />}
          {consents.data && consents.data.slice(0, 20).map((c) => (
            <div key={c.id} className="stat-row" style={{ gridTemplateColumns: "minmax(0,1fr) auto" }}>
              <span className="tabular small">{c.salesperson_id.slice(0, 8)}… <span className="muted">{new Date(c.created_at).toLocaleDateString("en-IN")}</span></span>
              <StatusBadge tone={c.status === "granted" ? "ok" : "neutral"}>{c.status}</StatusBadge>
            </div>
          ))}
        </div>
        <div>
          <h3 style={{ fontSize: 14, marginBottom: 8 }}>Voiceprints</h3>
          {prints.loading && <Skeleton lines={2} />}
          {prints.error && <ErrorState message={prints.error} onRetry={prints.retry} />}
          {prints.data && prints.data.length === 0 && <EmptyState title="No voiceprints" body="Voiceprints appear after a salesperson enrols in the mobile app." />}
          {prints.data && prints.data.slice(0, 20).map((v) => (
            <div key={v.id} className="stat-row" style={{ gridTemplateColumns: "minmax(0,1fr) auto auto" }}>
              <span className="small">{v.salesperson_id.slice(0, 8)}… · {v.sample_count} sample(s)</span>
              <StatusBadge tone={v.status === "enrolled" ? "ok" : v.status === "failed" ? "bad" : "neutral"}>{v.status}</StatusBadge>
              <span style={{ display: "flex", gap: 6 }}>
                {v.status !== "failed" && <button className="btn sm" onClick={() => act(() => api("POST", `/admin/enrollment/voiceprints/${v.id}/reject`))}>Reject</button>}
                <button className="btn sm danger" onClick={() => act(() => api("DELETE", `/admin/enrollment/voiceprints/${v.id}`))}>Delete</button>
              </span>
            </div>
          ))}
        </div>
      </div>
      {message && <p role="alert" className="muted small" style={{ marginTop: 10 }}>{message}</p>}
    </Card>
  );
}
