import { useState } from "react";
import { api, errorText } from "../api/client";
import { Card, CardHead, EmptyState, ErrorState, Skeleton, StatusBadge } from "./ui";
import { useApi } from "../lib/useApi";

interface ReviewItem { id: string; kind: string; recording_id: string | null; payload: Record<string, unknown>; status: string; created_at: string }

/** Items a person must decide. Live from /admin/review-queue. Never blocks processing. */
export function ReviewQueue() {
  const queue = useApi<ReviewItem[]>("/admin/review-queue?status_filter=open");
  const [message, setMessage] = useState("");

  async function resolve(id: string, resolution: "confirmed" | "rejected" | "dismissed") {
    setMessage("");
    try {
      await api("POST", `/admin/review-queue/${id}/resolve`, { resolution });
      queue.retry();
    } catch (e) {
      setMessage(errorText(e));
    }
  }

  return (
    <Card>
      <CardHead title="Review queue" sub="Voice matches and classifier outcomes that need a person. Processing continues without them." />
      {queue.loading && <Skeleton />}
      {queue.error && <ErrorState message={queue.error} onRetry={queue.retry} />}
      {queue.data && queue.data.length === 0 && <EmptyState title="Nothing waiting for review" body="Uncertain matches will appear here." />}
      {queue.data && queue.data.map((item) => (
        <div key={item.id} className="insight">
          <span className="insight-dot" aria-hidden="true" style={{ background: "#d59a32" }} />
          <div style={{ minWidth: 0 }}>
            <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
              <h3>{item.kind.replace(/_/g, " ")}</h3>
              <StatusBadge tone="warn">Open</StatusBadge>
            </div>
            <div className="meta">
              Score {String(item.payload["score"] ?? "unknown")}{item.payload["reason"] ? ` · ${String(item.payload["reason"])}` : ""}
            </div>
            <div style={{ display: "flex", gap: 8, marginTop: 8, flexWrap: "wrap" }}>
              <button className="btn sm" onClick={() => resolve(item.id, "confirmed")}>Confirm</button>
              <button className="btn sm" onClick={() => resolve(item.id, "rejected")}>Reject</button>
              <button className="btn sm" onClick={() => resolve(item.id, "dismissed")}>Dismiss</button>
            </div>
          </div>
        </div>
      ))}
      {message && <p role="alert" className="muted small" style={{ marginTop: 8 }}>{message}</p>}
    </Card>
  );
}
