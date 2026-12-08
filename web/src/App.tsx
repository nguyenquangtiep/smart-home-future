import { lazy, Suspense, useState } from "react";
import { Boxes, History, LayoutDashboard, LogOut, House } from "lucide-react";
import { SessionProvider, useSession } from "./auth/SessionContext";
import { HomeProvider, useHome } from "./home/HomeProvider";
import { ROLE_LABEL } from "./home/labels";
import { LoginPage } from "./pages/LoginPage";
import { OverviewPage } from "./pages/OverviewPage";
import { RoomsPage } from "./pages/RoomsPage";
import { SafetyBanner } from "./components/SafetyBanner";
import { Brand } from "./components/Brand";
import { CommandsPage } from "./pages/CommandsPage";
import type { StreamState } from "./realtime/streamCache";

// The 3D page pulls in three.js; load it only when the user opens it.
const TwinPage = lazy(() => import("./pages/TwinPage").then((module) => ({ default: module.TwinPage })));

type Tab = "overview" | "rooms" | "twin" | "commands";

const TABS: { id: Tab; label: string; icon: typeof House }[] = [
  { id: "overview", label: "Tổng quan", icon: LayoutDashboard },
  { id: "rooms", label: "Phòng & thiết bị", icon: House },
  { id: "twin", label: "Mô hình 3D", icon: Boxes },
  { id: "commands", label: "Lệnh", icon: History },
];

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
    <HomeProvider homeId={home.id} role={home.role} csrfToken={session.csrf_token} onSessionLost={expire}>
      <Shell userName={session.user.display_name} roleName={ROLE_LABEL[home.role]} />
    </HomeProvider>
  );
}

function Shell({ userName, roleName }: { userName: string; roleName: string }) {
  const { home, connection, connectionReason } = useHome();
  const { logout } = useSession();
  const [tab, setTab] = useState<Tab>("overview");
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
    <div className="shell">
      <header className="topbar">
        <div className="topbar__title">
          <Brand />
          <span className="topbar__home">{home.name}</span>
          {home.simulated && <span className="chip">Giả lập</span>}
        </div>
        <div className="topbar__right">
          <span className={`connection connection--${connection}`} role="status" title={connectionReason ?? undefined}>
            {CONNECTION_LABEL[connection]}
          </span>
          <span className="muted small">
            {userName} · {roleName}
          </span>
          <button type="button" className="button" onClick={() => void doLogout()}>
            <LogOut size={16} aria-hidden="true" /> Đăng xuất
          </button>
        </div>
      </header>
      {logoutError !== null && <p className="page-note page-note--error" role="alert">{logoutError}</p>}

      <nav className="tabs" aria-label="Điều hướng chính">
        {TABS.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            type="button"
            className="tab"
            aria-current={tab === id ? "page" : undefined}
            onClick={() => setTab(id)}
          >
            <Icon size={18} aria-hidden="true" />
            <span>{label}</span>
          </button>
        ))}
      </nav>

      <main className="content">
        <SafetyBanner onOpenCommands={() => setTab("commands")} />
        {tab === "overview" && <OverviewPage />}
        {tab === "rooms" && <RoomsPage />}
        {tab === "twin" && (
          <Suspense fallback={<p className="page-note" role="status">Đang tải mô hình 3D…</p>}>
            <TwinPage />
          </Suspense>
        )}
        {tab === "commands" && <CommandsPage />}
      </main>
    </div>
  );
}
