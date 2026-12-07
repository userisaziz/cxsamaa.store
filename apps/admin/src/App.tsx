import { useEffect, useMemo, useState } from "react";
import { SESSION_EXPIRED_EVENT, clearSession, getToken } from "./api/client";
import { Sidebar, type Page } from "./components/Sidebar";
import { Range, Topbar } from "./components/Topbar";
import Analytics from "./pages/Analytics";
import Brands from "./pages/Brands";
import { BrandDetail, SalespersonDetail, StoreDetail } from "./pages/Details";
import Coaching from "./pages/Coaching";
import Devices from "./pages/Devices";
import Insights from "./pages/Insights";
import { InteractionDetail, InteractionsList } from "./pages/Interactions";
import Onboarding from "./pages/Onboarding";
import Overview from "./pages/Overview";
import Recordings from "./pages/Recordings";
import Salespeople from "./pages/Salespeople";
import SchedulePage from "./pages/SchedulePage";
import SettingsPage from "./pages/SettingsPage";
import SignIn from "./pages/SignIn";
import Stores from "./pages/Stores";
import TeamAccess from "./pages/TeamAccess";

const TITLES: Record<Page, string> = {
  overview: "Overview", analytics: "Analytics", insights: "AI Insights",
  brands: "Brands", stores: "Stores", salespeople: "Salespeople", onboarding: "Onboarding",
  interactions: "Interactions", recordings: "Recordings", coaching: "Coaching",
  devices: "Devices & Hubs", team: "Team & Access", schedule: "Schedule", settings: "Settings",
};
const GROUP: Record<Page, string> = {
  overview: "Workspace", analytics: "Workspace", insights: "Workspace",
  brands: "Organization", stores: "Organization", salespeople: "Organization", onboarding: "Organization",
  interactions: "Intelligence", recordings: "Intelligence", coaching: "Intelligence",
  devices: "System", team: "System", schedule: "System", settings: "System",
};

function pageFromHash(): Page {
  const h = window.location.hash.replace(/^#\/?/, "") as Page;
  return h in TITLES ? h : "overview";
}

export default function App() {
  const [signedIn, setSignedIn] = useState(Boolean(getToken()));
  const [page, setPage] = useState<Page>(pageFromHash());
  const [range, setRange] = useState<Range>("7d");
  const [openInteraction, setOpenInteraction] = useState<string | null>(null);
  const [detail, setDetail] = useState<{ kind: "brand" | "store" | "salesperson"; id: string } | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const scope = "All brands · All stores";

  // An expired session (refresh failed) returns to sign-in instead of leaving
  // every screen showing "HTTP 401".
  useEffect(() => {
    const onExpired = () => setSignedIn(false);
    window.addEventListener(SESSION_EXPIRED_EVENT, onExpired);
    return () => window.removeEventListener(SESSION_EXPIRED_EVENT, onExpired);
  }, []);

  useEffect(() => {
    const onHash = () => setPage(pageFromHash());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  function go(p: Page, keepDetail = false) {
    setOpenInteraction(null);
    if (!keepDetail) setDetail(null);
    window.location.hash = `/${p}`;
    setPage(p);
  }

  const crumbs = useMemo(() => {
    const base = ["Samaa", GROUP[page], TITLES[page]];
    if (page === "interactions" && openInteraction) return [...base, openInteraction];
    return base;
  }, [page, openInteraction]);

  if (!signedIn) {
    return <SignIn onSignedIn={() => setSignedIn(true)} />;
  }

  function signOut() {
    clearSession();
    setSignedIn(false);
  }

  let body: React.ReactNode;
  switch (page) {
    case "overview": body = <Overview range={range} scope={scope} onOpenInsights={() => go("insights")} onOpenOnboarding={() => go("onboarding")} />; break;
    case "analytics": body = <Analytics range={range} scope={scope} />; break;
    case "insights": body = <Insights onOpenEvidence={(id) => { setOpenInteraction(id); go("interactions"); }} />; break;
    case "brands":
      body = detail?.kind === "brand"
        ? <BrandDetail id={detail.id} onBack={() => setDetail(null)} onOpenStore={(id) => { setDetail({ kind: "store", id }); go("stores", true); }} />
        : <Brands onOpenOnboarding={() => go("onboarding")} onOpen={(id) => setDetail({ kind: "brand", id })} />;
      break;
    case "stores":
      body = detail?.kind === "store"
        ? <StoreDetail id={detail.id} onBack={() => setDetail(null)} onOpenSalesperson={(id) => { setDetail({ kind: "salesperson", id }); go("salespeople", true); }} />
        : <Stores onOpenOnboarding={() => go("onboarding")} onOpen={(id) => setDetail({ kind: "store", id })} />;
      break;
    case "salespeople":
      body = detail?.kind === "salesperson"
        ? <SalespersonDetail id={detail.id} onBack={() => setDetail(null)} />
        : <Salespeople onOpenOnboarding={() => go("onboarding")} onOpen={(id) => setDetail({ kind: "salesperson", id })} />;
      break;
    case "onboarding": body = <Onboarding />; break;
    case "interactions":
      body = openInteraction
        ? <InteractionDetail id={openInteraction} onBack={() => setOpenInteraction(null)} />
        : <InteractionsList onOpen={(id) => setOpenInteraction(id)} />;
      break;
    case "recordings": body = <Recordings />; break;
    case "coaching": body = <Coaching onOpenInteraction={(id) => { setOpenInteraction(id); go("interactions"); }} />; break;
    case "devices": body = <Devices />; break;
    case "team": body = <TeamAccess />; break;
    case "schedule": body = <SchedulePage />; break;
    case "settings": body = <SettingsPage />; break;
  }

  return (
    <div className="shell">
      <Sidebar page={page} onNavigate={go} open={menuOpen} onClose={() => setMenuOpen(false)} />
      <div className="main">
        <Topbar
          title={TITLES[page]}
          crumbs={crumbs}
          range={page === "overview" || page === "analytics" ? range : undefined}
          onRange={setRange}
          onMenu={() => setMenuOpen((m) => !m)}
          right={<button className="btn sm" onClick={signOut}>Sign out</button>}
        />
        <div className="content" id="main">{body}</div>
      </div>
    </div>
  );
}
