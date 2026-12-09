import { Box, History, House, LayoutDashboard, ListChecks, ShieldCheck, Sparkles, type LucideIcon } from "lucide-react";

export type Tab = "home" | "model" | "rooms" | "scenes" | "commands" | "assistant" | "governance";

const NAV_ITEMS: { id: Tab; label: string; icon: LucideIcon }[] = [
  { id: "home", label: "Tổng quan", icon: LayoutDashboard },
  { id: "model", label: "Mô hình 3D", icon: Box },
  { id: "rooms", label: "Phòng", icon: House },
  { id: "scenes", label: "Cảnh", icon: ListChecks },
  { id: "commands", label: "Lịch sử", icon: History },
  { id: "assistant", label: "Trợ lý", icon: Sparkles },
  { id: "governance", label: "Quản trị AI", icon: ShieldCheck },
];

export function tabLabel(tab: Tab): string {
  return NAV_ITEMS.find((item) => item.id === tab)?.label ?? "";
}

/** One navigation list. The shell places a "side" copy on desktop and a "bottom" copy on phones.
 *  ``showHistory`` and ``showAssistant`` are false for guests: they cannot read history or plan.
 *  ``showGovernance`` is true for owners only: the AI governance dashboard is an owner-only read. */
export function AppNav({
  tab,
  onChange,
  variant,
  showHistory = true,
  showAssistant = true,
  showGovernance = false,
}: {
  tab: Tab;
  onChange: (tab: Tab) => void;
  variant: "side" | "bottom";
  showHistory?: boolean;
  showAssistant?: boolean;
  showGovernance?: boolean;
}) {
  const items = NAV_ITEMS.filter(
    (item) =>
      (showHistory || item.id !== "commands") &&
      (showAssistant || item.id !== "assistant") &&
      (showGovernance || item.id !== "governance"),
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
          <Icon size={variant === "side" ? 18 : 20} aria-hidden={true} />
          <span>{label}</span>
        </button>
      ))}
    </nav>
  );
}
