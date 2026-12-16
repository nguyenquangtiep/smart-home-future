import { lazy, Suspense, useState } from "react";
import { LogOut } from "lucide-react";
import { SessionProvider, useSession } from "./auth/SessionContext";
import { HomeProvider, useHome } from "./home/HomeProvider";
import { ROLE_LABEL } from "./home/labels";
import { LoginPage } from "./pages/LoginPage";
import { DashboardPage } from "./pages/DashboardPage";
// The 3D page (three.js, React Three Fiber) is downloaded only when the person first opens it.
const ModelPage = lazy(() => import("./pages/ModelPage").then((module) => ({ default: module.ModelPage })));
import { RoomsPage } from "./pages/RoomsPage";
import { CommandsPage } from "./pages/CommandsPage";
import { ScenesPage } from "./pages/ScenesPage";
import { AssistantPage } from "./pages/AssistantPage";
import { GovernancePage } from "./pages/GovernancePage";
import { ApprovalsPage } from "./pages/ApprovalsPage";
import { useApprovals } from "./home/useApprovals";
import { SafetyBanner } from "./components/SafetyBanner";
import { Brand } from "./components/Brand";
import { DemoRoleSwitcher } from "./components/DemoRoleSwitcher";
import { RoleSwitchPending } from "./components/RoleSwitchPending";
import { AppNav, tabLabel } from "./components/AppNav";
import { canOpenTab, effectiveTab, type Tab } from "./components/tabPolicy";
import type { StreamState } from "./realtime/streamCache";


const CONNECTION_LABEL: Record<StreamState | "loading", string> = {
  loading: "Đang tải",
  connecting: "Đang kết nối trực tiếp",
  live: "Trực tiếp",
  offline: "Mất kết nối trực tiếp",
  desync: "Đang đồng bộ lại",
  incompatible: "Phiên bản không tương thích",
};

/** Home id of the retired Living Home feature. It is never offered as the active home, even when an account still lists it. */
const RETIRED_HOME_ID = "home-living";

/**
 * The home a session opens: the first listed home that is not retired, in the order the session lists them. An account
 * whose only membership is retired has no active home and sees the no-home state.
 */
function activeHome<T extends { id: string }>(homes: readonly T[]): T | undefined {
  return homes.find((home) => home.id !== RETIRED_HOME_ID);
}

export function App() {
  return (
    <SessionProvider>
      <Root />
    </SessionProvider>
  );
}

/**
 * Current page and which lazily loaded pages were opened. Kept in Root so a house switch keeps the page. ``tab`` is
 * always a page the settled role may open (see Root).
 */
interface ShellNavigation {
  tab: Tab;
  setTab: (next: Tab) => void;
  modelOpened: boolean;
  setModelOpened: (opened: boolean) => void;
  assistantOpened: boolean;
  setAssistantOpened: (opened: boolean) => void;
}

function Root() {
  const { state, expire, switchingTo, switchError } = useSession();
  // The page the person is on lives outside the home-keyed provider: a house switch changes the data, not the page.
  const [tab, setTab] = useState<Tab>("home");
  const [modelOpened, setModelOpened] = useState(false);
  const [assistantOpened, setAssistantOpened] = useState(false);
  if (state.status === "loading") return <p className="page-note" role="status">Đang kiểm tra phiên…</p>;
  // A pending switch hides the previous role's shell at once; the page returns only when the session has settled.
  if (switchingTo !== null) return <RoleSwitchPending role={switchingTo} />;
  if (state.status === "anonymous") return <LoginPage />;

  const { session } = state;
  const home = activeHome(session.homes);
  if (home === undefined) {
    return <p className="page-note page-note--error" role="alert">Tài khoản chưa thuộc nhà nào.</p>;
  }
  // The page follows the settled role of the active home. A page this role may not open (for example Phê duyệt after a
  // switch to a member) becomes the dashboard in this same render, so the main area is never empty, and the fallback is
  // stored, so a later switch to a stronger role starts from the dashboard instead of bringing the old page back.
  const shownTab = effectiveTab(home.role, tab);
  if (shownTab !== tab) setTab(shownTab);
  const navigation: ShellNavigation = {
    tab: shownTab,
    setTab,
    modelOpened,
    setModelOpened,
    assistantOpened,
    setAssistantOpened,
  };
  return (
    // Keyed by the session's CSRF token, the active home and the role: a new session, a home switch or a role change
    // (for example a member demoted to guest) gets a fresh data layer. The old realtime socket closes and no state
    // from the previous home, session or role remains, so a guest never renders what an owner's snapshot held.
    <HomeProvider
      key={`${session.csrf_token}:${home.id}:${home.role}`}
      homeId={home.id}
      role={home.role}
      csrfToken={session.csrf_token}
      onSessionLost={expire}
    >
      {switchError !== null && (
        <p className="page-note page-note--error" role="alert">
          {switchError}
        </p>
      )}
      <Shell
        userId={session.user.id}
        userName={session.user.display_name}
        roleName={ROLE_LABEL[home.role]}
        navigation={navigation}
      />
    </HomeProvider>
  );
}

function Shell({
  userId,
  userName,
  roleName,
  navigation,
}: {
  userId: string;
  userName: string;
  roleName: string;
  navigation: ShellNavigation;
}) {
  const { home, role, connection, connectionReason } = useHome();
  const { logout } = useSession();
  const { tab, setTab, modelOpened, setModelOpened, assistantOpened, setAssistantOpened } = navigation;
  // Every way of changing the page goes through here: the navigation, the safety banner and the links inside pages.
  // A page the role may not open is ignored, so no link can show an empty or forbidden page.
  // The assistant stays mounted once opened, so a conversation survives switching tabs.
  const openTab = (next: Tab) => {
    if (!canOpenTab(role, next)) return;
    if (next === "model") setModelOpened(true);
    if (next === "assistant") setAssistantOpened(true);
    setTab(next);
  };
  const [logoutError, setLogoutError] = useState<string | null>(null);
  // Owner-only; loaded here so the navigation badge and the page share one list.
  const approvals = useApprovals(role);
  const pendingCount = approvals.actionable.length;
  // The banner's link leads to the approval centre for an owner and to the history for a member; a guest has neither.
  const bannerTarget: Tab = role === "owner" ? "approvals" : "commands";
  const navProps = {
    tab,
    onChange: openTab,
    showHistory: canOpenTab(role, "commands"),
    showAssistant: canOpenTab(role, "assistant"),
    showGovernance: canOpenTab(role, "governance"),
    showApprovals: canOpenTab(role, "approvals"),
    pendingApprovals: pendingCount,
  };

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
        <AppNav {...navProps} variant="side" />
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

        {/* On the assistant tab the page fills the rows below the banner, so the composer stays put when the banner changes. */}
        <main className={tab === "assistant" ? "content content--assistant" : "content"}>
          <SafetyBanner
            onOpenCommands={canOpenTab(role, bannerTarget) ? () => openTab(bannerTarget) : undefined}
            ownerView={role === "owner"}
            hideAwaiting={tab === "approvals"}
          />
          {tab === "home" && <DashboardPage />}
          {/* Kept mounted while hidden: unmounting the 3D canvas breaks React's DOM bookkeeping. */}
          {modelOpened && (
            <div hidden={tab !== "model"}>
              <Suspense fallback={<p className="page-note" role="status">Đang tải mô hình 3D…</p>}>
                <ModelPage active={tab === "model"} />
              </Suspense>
            </div>
          )}
          {tab === "rooms" && <RoomsPage />}
          {tab === "scenes" && <ScenesPage />}
          {tab === "commands" && canOpenTab(role, "commands") && <CommandsPage onOpenApprovals={() => openTab("approvals")} viewerId={userId} />}
          {tab === "approvals" && canOpenTab(role, "approvals") && (
            <ApprovalsPage approvals={approvals} onOpenHistory={() => openTab("commands")} />
          )}
          {tab === "governance" && canOpenTab(role, "governance") && (
            <GovernancePage onOpenCommands={() => openTab("commands")} />
          )}
          {assistantOpened && canOpenTab(role, "assistant") && (
            <div className="content__fill" hidden={tab !== "assistant"}>
              <AssistantPage active={tab === "assistant"} onOpenHistory={() => openTab("commands")} />
            </div>
          )}
        </main>
      </div>

      <AppNav {...navProps} variant="bottom" />
    </div>
  );
}
