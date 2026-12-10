import { Box, ClipboardCheck, History, House, LayoutDashboard, ListChecks, ShieldCheck, Sparkles, type LucideIcon } from "lucide-react";

export type Tab = "home" | "model" | "rooms" | "scenes" | "commands" | "approvals" | "assistant" | "governance";

const NAV_ITEMS: { id: Tab; label: string; icon: LucideIcon }[] = [
  { id: "home", label: "Tổng quan", icon: LayoutDashboard },
  { id: "model", label: "Mô hình 3D", icon: Box },
  { id: "rooms", label: "Phòng", icon: House },
  { id: "scenes", label: "Cảnh", icon: ListChecks },
  { id: "commands", label: "Lịch sử", icon: History },
  { id: "approvals", label: "Phê duyệt", icon: ClipboardCheck },
  { id: "assistant", label: "Trợ lý", icon: Sparkles },
  { id: "governance", label: "Quản trị AI", icon: ShieldCheck },
];

export function tabLabel(tab: Tab): string {
  return NAV_ITEMS.find((item) => item.id === tab)?.label ?? "";
}

/** One navigation list. The shell places a "side" copy on desktop and a "bottom" copy on phones.
 *  ``showHistory`` and ``showAssistant`` are false for guests: they cannot read history or plan.
 *  ``showGovernance`` is true for owners only: the AI governance dashboard is an owner-only read.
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
  const items = NAV_ITEMS.filter(
    (item) =>
      (showHistory || item.id !== "commands") &&
      (showAssistant || item.id !== "assistant") &&
      (showGovernance || item.id !== "governance") &&
      (showApprovals || item.id !== "approvals"),
  );
  return (
    <nav className={`nav nav--${variant}`} aria-label="Điều hướng chính">
      {items.map(({ id, label, icon: Icon }) => (
        <button
          key={id}
          type="button"
          className="nav__item"
          aria-current={tab === id ? "page" : undefined}
          onClick={() => onChange(id)}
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
      ))}
    </nav>
  );
}
