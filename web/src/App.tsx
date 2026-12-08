import { useState } from "react";
import { LogOut } from "lucide-react";
import { SessionProvider, useSession } from "./auth/SessionContext";
import { HomeProvider, useHome } from "./home/HomeProvider";
import { ROLE_LABEL } from "./home/labels";
import { LoginPage } from "./pages/LoginPage";
import { DashboardPage } from "./pages/DashboardPage";
import { ModelPage } from "./pages/ModelPage";
import { RoomsPage } from "./pages/RoomsPage";
import { CommandsPage } from "./pages/CommandsPage";
import { SafetyBanner } from "./components/SafetyBanner";
import { Brand } from "./components/Brand";
import { DemoRoleSwitcher } from "./components/DemoRoleSwitcher";
import { AppNav, tabLabel, type Tab } from "./components/AppNav";
import type { StreamState } from "./realtime/streamCache";


const CONNECTION_LABEL: Record<StreamState | "loading", string> = {
  loading: "Đang tải",
  connecting: "Đang kết nối trực tiếp",
  live: "Trực tiếp",
  offline: "Mất kết nối trực tiếp",
  desync: "Đang đồng bộ lại",
  incompatible: "Phiên bản không tương thích",
};

export function App() {
  return (
    <SessionProvider>
      <Root />
    </SessionProvider>
  );
}

function Root() {
  const { state, expire } = useSession();
  if (state.status === "loading") return <p className="page-note" role="status">Đang kiểm tra phiên…</p>;
  if (state.status === "anonymous") return <LoginPage />;

  const { session } = state;
  const home = session.homes[0];
  if (home === undefined) {
    return <p className="page-note page-note--error" role="alert">Tài khoản chưa thuộc nhà nào.</p>;
  }
  return (
    // Keyed by the session's CSRF token: every new session (sign-in or role switch) gets a fresh
    // data layer, so the old realtime socket closes and no state from the previous session remains.
    <HomeProvider
      key={session.csrf_token}
      homeId={home.id}
      role={home.role}
      csrfToken={session.csrf_token}
      onSessionLost={expire}
    >
      <Shell userName={session.user.display_name} roleName={ROLE_LABEL[home.role]} />
    </HomeProvider>
  );
}

function Shell({ userName, roleName }: { userName: string; roleName: string }) {
  const { home, role, connection, connectionReason } = useHome();
  const { logout } = useSession();
  const [tab, setTab] = useState<Tab>("home");
  const [logoutError, setLogoutError] = useState<string | null>(null);

  const doLogout = async () => {
    setLogoutError(null);
    try {
      await logout();
    } catch {
      setLogoutError("Không đăng xuất được. Hãy thử lại.");
    }
  };

  return (
    <div className="app">
      <aside className="sidebar">
        <Brand />
        <AppNav tab={tab} onChange={setTab} variant="side" showHistory={role !== "guest"} />
        <div className="sidebar__foot">
          <p className="small muted">{home.name}</p>
          <p className="small muted">{userName} · {roleName}</p>
        </div>
      </aside>

      <div className="app__main">
        <header className="topbar">
          <div className="topbar__title">
            <span className="topbar__mobile-brand"><Brand /></span>
            <h1 className="topbar__page">{tabLabel(tab)}</h1>
          </div>
          <div className="topbar__right">
            <DemoRoleSwitcher />
            <span className={`connection connection--${connection}`} role="status" title={connectionReason ?? undefined}>
              {CONNECTION_LABEL[connection]}
            </span>
            <span className="muted small topbar__user">{userName} · {roleName}</span>
            <button type="button" className="button button--quiet" onClick={() => void doLogout()}>
              <LogOut size={16} aria-hidden="true" /> <span className="topbar__logout-text">Đăng xuất</span>
            </button>
          </div>
        </header>
        {logoutError !== null && <p className="page-note page-note--error" role="alert">{logoutError}</p>}

        <main className="content">
          <p className="demo-banner" role="note">Bản demo giả lập: toàn bộ thiết bị là giả lập, không điều khiển thiết bị thật.</p>
          <SafetyBanner onOpenCommands={() => setTab("commands")} />
          {tab === "home" && <DashboardPage />}
          {/* Kept mounted while hidden: unmounting the 3D canvas breaks React's DOM bookkeeping. */}
          <div hidden={tab !== "model"}>
            <ModelPage active={tab === "model"} />
          </div>
          {tab === "rooms" && <RoomsPage />}
          {tab === "commands" && role !== "guest" && <CommandsPage />}
        </main>
      </div>

      <AppNav tab={tab} onChange={setTab} variant="bottom" showHistory={role !== "guest"} />
    </div>
  );
}
