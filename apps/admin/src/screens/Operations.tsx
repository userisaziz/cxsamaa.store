import { useEffect, useState } from "react";
import { api, errorText, type Schemas } from "../api/client";

type Review = Schemas["ReviewItemOut"];
type Audit = Schemas["AuditEntryOut"];
type Schedule = Schemas["ScheduleOut"];

export function ReviewQueue() {
  const [items, setItems] = useState<Review[]>([]);
  const [message, setMessage] = useState("");

  async function load() {
    try {
      setItems(await api<Review[]>("GET", "/admin/review-queue?status_filter=open"));
    } catch (e) {
      setMessage(errorText(e));
    }
  }
  useEffect(() => {
    load();
  }, []);

  async function resolve(id: string, resolution: "confirmed" | "rejected" | "dismissed") {
    try {
      await api("POST", `/admin/review-queue/${id}/resolve`, { resolution });
      await load();
    } catch (e) {
      setMessage(errorText(e));
    }
  }

  return (
    <section>
      <h2>Review queue</h2>
      {items.length === 0 && <p>Nothing waiting for review.</p>}
      <ul>
        {items.map((i) => (
          <li key={i.id}>
            {i.kind} — score {String(i.payload["score"] ?? "?")} ({String(i.payload["reason"] ?? "")}){" "}
            <button onClick={() => resolve(i.id, "confirmed")}>Confirm</button>{" "}
            <button onClick={() => resolve(i.id, "rejected")}>Reject</button>{" "}
            <button onClick={() => resolve(i.id, "dismissed")}>Dismiss</button>
          </li>
        ))}
      </ul>
      {message && <p role="status">{message}</p>}
    </section>
  );
}

export function AuditLog() {
  const [rows, setRows] = useState<Audit[]>([]);
  const [message, setMessage] = useState("");
  useEffect(() => {
    api<Audit[]>("GET", "/admin/audit-log?limit=100")
      .then(setRows)
      .catch((e) => setMessage(errorText(e)));
  }, []);
  return (
    <section>
      <h2>Audit log</h2>
      <table>
        <thead>
          <tr>
            <th>When</th>
            <th>Action</th>
            <th>Entity</th>
            <th>Id</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td>{r.created_at}</td>
              <td>{r.action}</td>
              <td>{r.entity}</td>
              <td>{r.entity_id ?? "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {message && <p role="status">{message}</p>}
    </section>
  );
}

export function ScheduleScreen() {
  const [sched, setSched] = useState<Schedule | null>(null);
  const [expr, setExpr] = useState("0 2 * * *");
  const [message, setMessage] = useState("");
  useEffect(() => {
    api<Schedule>("GET", "/admin/schedule")
      .then((s) => {
        setSched(s);
        if (s.cron_expr) setExpr(s.cron_expr);
      })
      .catch((e) => setMessage(errorText(e)));
  }, []);

  async function save(enabled: boolean) {
    try {
      setSched(await api<Schedule>("PUT", "/admin/schedule", { cron_expr: expr, enabled }));
      setMessage("Schedule saved (UTC).");
    } catch (e) {
      setMessage(errorText(e));
    }
  }

  return (
    <section>
      <h2>Schedule (UTC)</h2>
      <label>
        Cron{" "}
        <input value={expr} onChange={(e) => setExpr(e.target.value)} />
      </label>{" "}
      <button onClick={() => save(true)}>Enable</button>{" "}
      <button onClick={() => save(false)}>Disable</button>
      {sched && (
        <p>
          Enabled: {String(sched.enabled)}, next run: {sched.next_run_at ?? "—"}
        </p>
      )}
      {message && <p role="status">{message}</p>}
    </section>
  );
}
