import { useState } from "react";

/** Two-step delete: the first press asks for confirmation, so a stray click cannot remove data. */
export function DeleteButton({ label, onConfirm, disabledReason }: { label: string; onConfirm: () => Promise<void>; disabledReason?: string }) {
  const [armed, setArmed] = useState(false);
  const [busy, setBusy] = useState(false);
  if (disabledReason) {
    return <span className="muted small" title={disabledReason}>{disabledReason}</span>;
  }
  if (!armed) {
    return <button className="btn sm danger" onClick={() => setArmed(true)}>{label}</button>;
  }
  return (
    <span style={{ display: "inline-flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
      <span className="small">This cannot be undone.</span>
      <button className="btn sm danger" disabled={busy} onClick={async () => { setBusy(true); try { await onConfirm(); } finally { setBusy(false); setArmed(false); } }}>
        Yes, {label.toLowerCase()}
      </button>
      <button className="btn sm" onClick={() => setArmed(false)}>Keep</button>
    </span>
  );
}
