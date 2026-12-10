import { useState } from "react";
import { Box, ClipboardCheck, History, House, LayoutDashboard, ListChecks, MoreHorizontal, ShieldCheck, Sparkles, type LucideIcon } from "lucide-react";

export type Tab = "home" | "model" | "rooms" | "scenes" | "commands" | "approvals" | "assistant" | "governance";

interface NavItem {
  id: Tab;
  label: string;
  icon: LucideIcon;
  /** Used less often: listed after a divider on desktop and behind "Thêm" on phones. */
  secondary?: boolean;
}

// Everyday household tasks first. History and AI activity are secondary: still one tap away.
const NAV_ITEMS: NavItem[] = [
  { id: "home", label: "Tổng quan", icon: LayoutDashboard },
  { id: "model", label: "Mô hình 3D", icon: Box },
  { id: "rooms", label: "Phòng", icon: House },
  { id: "scenes", label: "Cảnh", icon: ListChecks },
  { id: "assistant", label: "Trợ lý", icon: Sparkles },
  { id: "approvals", label: "Phê duyệt", icon: ClipboardCheck },
  { id: "commands", label: "Lịch sử", icon: History, secondary: true },
  { id: "governance", label: "Hoạt động AI", icon: ShieldCheck, secondary: true },
];

export function tabLabel(tab: Tab): string {
  return NAV_ITEMS.find((item) => item.id === tab)?.label ?? "";
}

/** One navigation list. The shell places a "side" copy on desktop and a "bottom" copy on phones.
 *  ``showHistory`` and ``showAssistant`` are false for guests: they cannot read history or plan.
 *  ``showGovernance`` is true for owners only: AI activity is an owner-only read.
 *  ``showApprovals`` is true for owners only; ``pendingApprovals`` is shown as a count badge. */
export function AppNav({
  tab,
  onChange,
  variant,
  showHistory = true,
  showAssistant = true,
  showGovernance = false,
  showApprovals = false,
  pendingApprovals = 0,
}: {
  tab: Tab;
  onChange: (tab: Tab) => void;
  variant: "side" | "bottom";
  showHistory?: boolean;
  showAssistant?: boolean;
  showGovernance?: boolean;
  showApprovals?: boolean;
  pendingApprovals?: number;
}) {
  const [moreOpen, setMoreOpen] = useState(false);
  const items = NAV_ITEMS.filter(
    (item) =>
      (showHistory || item.id !== "commands") &&
      (showAssistant || item.id !== "assistant") &&
      (showGovernance || item.id !== "governance") &&
      (showApprovals || item.id !== "approvals"),
  );
  const primary = items.filter((item) => !item.secondary);
  const secondary = items.filter((item) => item.secondary);

  const renderItem = ({ id, label, icon: Icon }: NavItem) => (
    <button
      key={id}
      type="button"
      className="nav__item"
      aria-current={tab === id ? "page" : undefined}
      onClick={() => {
        setMoreOpen(false);
        onChange(id);
      }}
    >
      <span className="nav__icon">
        <Icon size={variant === "side" ? 18 : 20} aria-hidden={true} />
        {id === "approvals" && pendingApprovals > 0 && variant === "bottom" && (
          <span className="nav__badge nav__badge--dot" aria-hidden="true">
            {pendingApprovals > 9 ? "9+" : pendingApprovals}
          </span>
        )}
      </span>
      <span>{label}</span>
      {id === "approvals" && pendingApprovals > 0 && (
        <>
          {variant === "side" && (
            <span className="nav__badge" aria-hidden="true">
              {pendingApprovals > 99 ? "99+" : pendingApprovals}
            </span>
          )}
          <span className="visually-hidden">, {pendingApprovals} yêu cầu đang chờ</span>
        </>
      )}
    </button>
  );

  if (variant === "bottom") {
    // Phones: the everyday tabs, and one "Thêm" button that opens the rest.
    const moreHasActive = secondary.some((item) => item.id === tab);
    return (
      <nav className="nav nav--bottom" aria-label="Điều hướng chính">
        {primary.map(renderItem)}
        {secondary.length > 0 && (
          <div className="nav__more">
            <button
              type="button"
              className="nav__item"
              aria-expanded={moreOpen}
              aria-current={moreHasActive ? "page" : undefined}
              onClick={() => setMoreOpen((open) => !open)}
            >
              <span className="nav__icon">
                <MoreHorizontal size={20} aria-hidden={true} />
              </span>
              <span>Thêm</span>
            </button>
            {moreOpen && <div className="nav__sheet">{secondary.map(renderItem)}</div>}
          </div>
        )}
      </nav>
    );
  }

  return (
    <nav className="nav nav--side" aria-label="Điều hướng chính">
      {primary.map(renderItem)}
      {secondary.length > 0 && (
        <>
          <hr className="nav__divider" aria-hidden="true" />
          {secondary.map(renderItem)}
        </>
      )}
    </nav>
  );
}
