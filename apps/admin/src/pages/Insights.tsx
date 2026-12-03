import { useMemo, useState } from "react";
import { Card, CardHead, DemoNotice, EmptyState, ErrorState, PageHead, Skeleton, StatusBadge } from "../components/ui";
import { DEMO_INSIGHTS, type DemoInsight } from "../data/demo";
import { ReviewQueue } from "../components/ReviewQueue";

const STATUSES: DemoInsight["status"][] = ["new", "reviewing", "actioned", "dismissed"];

const EVIDENCE: Record<string, string> = { i1: "INT-20412", i2: "INT-20411", i3: "INT-20406", i4: "INT-20399" };

export default function Insights({ onOpenEvidence }: { onOpenEvidence: (interactionId: string) => void }) {
  const [filter, setFilter] = useState<DemoInsight["status"] | "all">("all");
  const [items, setItems] = useState(DEMO_INSIGHTS);
  const shown = useMemo(() => items.filter((i) => filter === "all" || i.status === filter), [items, filter]);

  function setStatus(id: string, status: DemoInsight["status"]) {
    setItems((prev) => prev.map((i) => (i.id === id ? { ...i, status } : i)));
  }

  return (
    <>
      <PageHead title="AI insights" sub="Patterns the model found in recent interactions. Each one links to the evidence it came from." />
      <DemoNotice what="The insight feed" />
      <div className="grid split-2" style={{ marginTop: 16 }}>
        <Card>
          <CardHead
            title="Insight feed"
            sub="Observed means the transcripts show it. Model interpretation needs a person to confirm."
            actions={
              <div className="segmented" role="group" aria-label="Filter by status">
                {(["all", ...STATUSES] as const).map((s) => (
                  <button key={s} aria-pressed={filter === s} onClick={() => setFilter(s)}>{s === "all" ? "All" : s[0].toUpperCase() + s.slice(1)}</button>
                ))}
              </div>
            }
          />
          {shown.length === 0 && <EmptyState title="Nothing in this status" body="Change the filter to see other insights." />}
          {shown.map((i) => (
            <div className="insight" key={i.id}>
              <span className="insight-dot" aria-hidden="true" style={{ background: i.severity === "high" ? "#d59a32" : i.severity === "medium" ? "#c96a61" : "#3b8a65" }} />
              <div style={{ minWidth: 0 }}>
                <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                  <h3>{i.title}</h3>
                  <StatusBadge tone={i.status === "actioned" ? "ok" : i.status === "dismissed" ? "neutral" : i.status === "new" ? "warn" : "neutral"}>{i.status}</StatusBadge>
                  <StatusBadge tone="neutral">{i.kind === "observed" ? "Observed" : "Model interpretation"}</StatusBadge>
                </div>
                <p className="muted small" style={{ marginTop: 4 }}>{i.explanation}</p>
                <div className="meta">{i.scope} · first seen {i.firstSeen}, last seen {i.lastSeen}</div>
                <div className="evidence">Evidence: {i.observed} Based on {i.interactions} interactions.</div>
                <div style={{ display: "flex", gap: 8, marginTop: 8, flexWrap: "wrap" }}>
                  {i.status !== "reviewing" && <button className="btn sm" onClick={() => setStatus(i.id, "reviewing")}>Start review</button>}
                  {i.status !== "actioned" && <button className="btn sm" onClick={() => setStatus(i.id, "actioned")}>Mark actioned</button>}
                  {i.status !== "dismissed" && <button className="btn sm" onClick={() => setStatus(i.id, "dismissed")}>Dismiss</button>}
                  <button className="btn sm" onClick={() => onOpenEvidence(EVIDENCE[i.id])}>View evidence</button>
                </div>
              </div>
            </div>
          ))}
        </Card>
        <ReviewQueue />
      </div>
    </>
  );
}
