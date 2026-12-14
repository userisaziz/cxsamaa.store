import { useState } from "react";
import { api, errorText, setSession } from "../api/client";

export default function SignIn({ onSignedIn }: { onSignedIn: () => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMessage("");
    try {
      const out = await api<{ access_token: string; refresh_token: string }>("POST", "/auth/login", { email, password });
      setSession(out.access_token, out.refresh_token);
      onSignedIn();
    } catch (err) {
      setMessage(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main style={{ minHeight: "100%", display: "grid", placeItems: "center", padding: 24 }}>
      <form onSubmit={submit} className="card" style={{ width: "min(400px, 100%)", display: "grid", gap: 14, padding: 28 }}>
        <div>
          <h1 style={{ fontSize: 22 }}>Sign in to SAMAA</h1>
          <p className="muted small" style={{ marginTop: 4 }}>Retail conversation intelligence, admin workspace.</p>
        </div>
        <label className="small muted">Email
          <input className="input" style={{ width: "100%", marginTop: 6 }} type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required />
        </label>
        <label className="small muted">Password
          <input className="input" style={{ width: "100%", marginTop: 6 }} type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
        </label>
        <button className="btn primary" disabled={busy}>{busy ? "Signing in" : "Sign in"}</button>
        {message && <p role="alert" className="notice notice-danger">{message}</p>}
      </form>
    </main>
  );
}
