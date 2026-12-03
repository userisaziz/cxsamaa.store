import type { CSSProperties, ReactNode } from "react";
import { AlertTriangle, Inbox, Loader2 } from "lucide-react";

export function Card({ children, className = "", style }: { children: ReactNode; className?: string; style?: CSSProperties }) {
  return <section className={`card ${className}`} style={style}>{children}</section>;
}

export function CardHead({ title, sub, actions }: { title: string; sub?: string; actions?: ReactNode }) {
  return (
    <div className="card-head">
      <div>
        <h2>{title}</h2>
        {sub && <p>{sub}</p>}
      </div>
      <div className="spacer" />
      {actions}
    </div>
  );
}

export function PageHead({ title, sub, actions }: { title: string; sub?: string; actions?: ReactNode }) {
  return (
    <div className="page-head">
      <div>
        <h1>{title}</h1>
        {sub && <p>{sub}</p>}
      </div>
      <div className="page-actions">{actions}</div>
    </div>
  );
}

export type Tone = "ok" | "warn" | "bad" | "neutral";

export function StatusBadge({ tone, children }: { tone: Tone; children: ReactNode }) {
  return <span className={`badge ${tone}`}>{children}</span>;
}

export function DemoNotice({ what }: { what: string }) {
  return (
    <div className="notice" role="note">
      <strong>Demo data.</strong> {what} comes from isolated fixtures until the analytics API exists. Nothing here is a real measurement.
    </div>
  );
}

export function Skeleton({ lines = 3 }: { lines?: number }) {
  return (
    <div aria-busy="true" aria-label="Loading" style={{ display: "grid", gap: 10 }}>
      {Array.from({ length: lines }).map((_, i) => (
        <div key={i} className="skeleton" style={{ height: 18, width: `${92 - i * 12}%` }} />
      ))}
    </div>
  );
}

export function EmptyState({ title, body, action }: { title: string; body?: string; action?: ReactNode }) {
  return (
    <div className="state">
      <Inbox size={28} aria-hidden="true" />
      <h3>{title}</h3>
      {body && <p>{body}</p>}
      {action}
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="state" role="alert">
      <AlertTriangle size={28} aria-hidden="true" color="#c96a61" />
      <h3>Could not load this</h3>
      <p>{message}</p>
      {onRetry && (
        <button className="btn" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  );
}

export function Loading() {
  return (
    <div className="state" aria-busy="true">
      <Loader2 size={24} className="spin" aria-hidden="true" />
      <p>Loading</p>
    </div>
  );
}

export function Delta({ value, suffix = "%", label = "vs previous period" }: { value: number | null; suffix?: string; label?: string }) {
  if (value === null) return <span className="muted small">No comparison yet</span>;
  const cls = value > 0 ? "delta-up" : value < 0 ? "delta-down" : "delta-flat";
  const sign = value > 0 ? "+" : "";
  return (
    <span className="kpi-delta">
      <span className={cls}>{`${sign}${value.toFixed(1)}${suffix}`}</span>
      <span className="muted small">{label}</span>
    </span>
  );
}
