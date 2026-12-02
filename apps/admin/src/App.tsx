import { useState } from "react";
import { api, errorText, getBaseUrl, getToken, setBaseUrl, setToken } from "./api/client";
import Runs from "./screens/Runs";
import SettingsScreen from "./screens/Settings";
import { AuditLog, ReviewQueue, ScheduleScreen } from "./screens/Operations";

const TABS = {
  Runs,
  Settings: SettingsScreen,
  Review: ReviewQueue,
  Schedule: ScheduleScreen,
  Audit: AuditLog,
} as const;
type TabName = keyof typeof TABS;

export default function App() {
  const [tab, setTab] = useState<TabName>("Runs");
  const [base, setBase] = useState(getBaseUrl());
  const [token, setTok] = useState(getToken());
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loginMessage, setLoginMessage] = useState("");
  const Screen = TABS[tab];

  async function signIn() {
    setBaseUrl(base);
    try {
      const out = await api<{ access_token: string }>("POST", "/auth/login", { email, password });
      setToken(out.access_token);
      setTok(out.access_token);
      setLoginMessage("Signed in.");
      setPassword("");
    } catch (e) {
      setLoginMessage(errorText(e));
    }
  }

  return (
    <div className="app">
      <nav>
        {(Object.keys(TABS) as TabName[]).map((name) => (
          <button key={name} aria-pressed={tab === name} onClick={() => setTab(name)}>
            {name}
          </button>
        ))}
      </nav>
      <details open>
        <summary>Connection</summary>
        <label>
          API base{" "}
          <input value={base} onChange={(e) => setBase(e.target.value)} onBlur={() => setBaseUrl(base)} />
        </label>{" "}
        <div>
          <label>
            Email{" "}
            <input value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" />
          </label>{" "}
          <label>
            Password{" "}
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="current-password"
            />
          </label>{" "}
          <button onClick={signIn}>Sign in</button>{" "}
          <span>{token ? "Signed in" : "Not signed in"}</span>
          {loginMessage && <span role="status"> {loginMessage}</span>}
        </div>
        <label>
          Or paste a token{" "}
          <input
            type="password"
            value={token}
            onChange={(e) => setTok(e.target.value)}
            onBlur={() => setToken(token)}
          />
        </label>
      </details>
      <main>
        <Screen />
      </main>
    </div>
  );
}
