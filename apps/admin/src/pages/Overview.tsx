import { ArrowRight, Info } from "lucide-react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, CardHead, Delta, DemoNotice, PageHead, StatusBadge } from "../components/ui";
import type { Range } from "../components/Topbar";
import { DEMO_INSIGHTS, DEMO_KPIS, DEMO_PROCESSING, DEMO_STORE_PERF, DEMO_VOLUME } from "../data/demo";

function greeting(now = new Date()): string {
  const h = now.getHours();
  if (h < 12) return "Good morning";
  if (h < 17) return "Good afternoon";
  return "Good evening";
}

function fmtDuration(sec: number): string {
  const m = Math.floor(sec / 60);
  const s = Math.round(sec % 60);
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

function Kpi({ label, value, delta, definition, suffix = "%", deltaSuffix = "%", invert = false, note }: {
  label: string; value: string; delta: number; definition: string; suffix?: string; deltaSuffix?: string; invert?: boolean; note?: string;
}) {
  return (
    <div className="card" style={{ padding: 18 }}>
      <div className="kpi-label">
        {label}
        <span title={definition} aria-label={`Definition: ${definition}`} style={{ display: "inline-flex", color: "#748179" }}>
          <Info size={13} aria-hidden="true" />
        </span>
      </div>
      <div className="kpi-value">{value}{suffix}</div>
      <div className="kpi-delta">
        <span className={invert ? (delta < 0 ? "delta-up" : "delta-down") : delta > 0 ? "delta-up" : "delta-down"}>
          {`${delta > 0 ? "+" : ""}${delta.toFixed(1)}${deltaSuffix}`}
        </span>
        <span className="muted small">vs previous period</span>
      </div>
      {note && <p className="muted small" style={{ marginTop: 6 }}>{note}</p>}
    </div>
  );
}

export default function Overview({ range, scope, onOpenInsights, onOpenOnboarding }: {
  range: Range; scope: string; onOpenInsights: () => void; onOpenOnboarding: () => void;
}) {
  const k = DEMO_KPIS;
  const rangeLabel = { today: "today", "7d": "the last 7 days", "30d": "the last 30 days", custom: "the custom range" }[range];
  return (
    <>
      <PageHead
        title={`${greeting()}, Admin`}
        sub={`Here is what is happening across ${scope} for ${rangeLabel}.`}
        actions={<button className="btn primary" onClick={onOpenOnboarding}>Onboard a brand</button>}
      />
      <DemoNotice what="Every number and chart on this page" />

      <div className="grid kpis" style={{ marginTop: 16 }}>
        <Kpi label="Total interactions" value={k.interactions.value.toLocaleString("en-IN")} suffix="" delta={k.interactions.delta} definition={k.interactions.definition} />
        <Kpi label="Average interaction duration" value={fmtDuration(k.avgDurationSec.value)} suffix="" delta={k.avgDurationSec.delta} definition={k.avgDurationSec.definition} />
        <Kpi label="Greeting compliance" value={k.greetingCompliance.value.toFixed(1)} delta={k.greetingCompliance.delta} definition={k.greetingCompliance.definition} />
        <Kpi label="Objection rate" value={k.objectionRate.value.toFixed(1)} delta={k.objectionRate.delta} definition={k.objectionRate.definition} invert note="Lower is better." />
      </div>

      <div className="grid split-2" style={{ marginTop: 16 }}>
        <Card>
          <CardHead title="Interaction volume" sub="Daily customer conversations across all stores" />
          <div style={{ height: 300, minWidth: 0 }}>
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={DEMO_VOLUME} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
                <CartesianGrid stroke="#eef2ef" vertical={false} />
                <XAxis dataKey="day" tick={{ fill: "#748179", fontSize: 12 }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fill: "#748179", fontSize: 12 }} axisLine={false} tickLine={false} width={40} />
                <Tooltip
                  cursor={{ stroke: "#d3ddd7" }}
                  contentStyle={{ borderRadius: 10, border: "1px solid #e4eaea", fontSize: 12 }}
                  formatter={(v: number) => [v.toLocaleString("en-IN"), "Interactions"]}
                />
                <Line type="monotone" dataKey="interactions" stroke="#3b8a65" strokeWidth={2.25} dot={{ r: 3, fill: "#3b8a65" }} activeDot={{ r: 5 }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card>
          <CardHead
            title="AI insights to review"
            sub="Patterns detected in recent interactions"
            actions={<button className="btn sm" onClick={onOpenInsights}>All insights <ArrowRight size={14} /></button>}
          />
          {DEMO_INSIGHTS.slice(0, 3).map((i) => (
            <div className="insight" key={i.id}>
              <span className="insight-dot" aria-hidden="true" style={{ background: i.severity === "high" ? "#d59a32" : i.severity === "medium" ? "#c96a61" : "#3b8a65" }} />
              <div style={{ minWidth: 0 }}>
                <h3>{i.title}</h3>
                <div className="meta">{i.scope}</div>
                <div className="evidence">{i.interactions} interactions · {i.kind === "interpreted" ? "Model interpretation" : "Observed"}</div>
                <button className="action" onClick={onOpenInsights}>{i.action}</button>
              </div>
            </div>
          ))}
        </Card>
      </div>

      <div className="grid split-even" style={{ marginTop: 16 }}>
        <Card>
          <CardHead title="Store performance" sub="Compare conversation quality across locations" />
          <div className="table-wrap">
            <table className="data">
              <thead>
                <tr><th>Store</th><th className="num">Interactions</th><th className="num">Greeting</th><th className="num">Trend</th></tr>
              </thead>
              <tbody>
                {DEMO_STORE_PERF.map((s) => (
                  <tr key={s.store}>
                    <td>{s.store}</td>
                    <td className="num">{s.interactions}</td>
                    <td className="num">{s.greeting}%</td>
                    <td className="num"><span className="delta-up">+{s.trend}%</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <Card>
          <CardHead title="Processing health" sub="Audio pipeline status" />
          {DEMO_PROCESSING.map((p) => (
            <div className="stat-row" key={p.label}>
              <span>{p.label}</span>
              <span className="stat-value">{p.value.toLocaleString("en-IN")}</span>
              <span aria-label={p.tone} style={{ width: 10, height: 10, borderRadius: 999, background: p.tone === "ok" ? "#3b8a65" : p.tone === "warn" ? "#d59a32" : "#c96a61" }} />
            </div>
          ))}
          <div style={{ marginTop: 12 }}>
            <StatusBadge tone="warn">18 recordings waiting</StatusBadge>
          </div>
        </Card>
      </div>
    </>
  );
}
