import { useState } from "react";
import { getBaseUrl, getToken, setBaseUrl, setToken } from "./api/client";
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
  const Screen = TABS[tab];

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
        <label>
          Token{" "}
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
