import { Box, History, House, LayoutDashboard, ListChecks, type LucideIcon } from "lucide-react";

export type Tab = "home" | "model" | "rooms" | "scenes" | "commands";

const NAV_ITEMS: { id: Tab; label: string; icon: LucideIcon }[] = [
  { id: "home", label: "Tổng quan", icon: LayoutDashboard },
  { id: "model", label: "Mô hình 3D", icon: Box },
  { id: "rooms", label: "Phòng", icon: House },
  { id: "scenes", label: "Cảnh", icon: ListChecks },
  { id: "commands", label: "Lịch sử", icon: History },
];

export function tabLabel(tab: Tab): string {
  return NAV_ITEMS.find((item) => item.id === tab)?.label ?? "";
}

/** One navigation list. The shell places a "side" copy on desktop and a "bottom" copy on phones.
 *  ``showHistory`` is false for guests: household command history is not theirs to see. */
export function AppNav({
  tab,
  onChange,
  variant,
  showHistory = true,
}: {
  tab: Tab;
  onChange: (tab: Tab) => void;
  variant: "side" | "bottom";
  showHistory?: boolean;
}) {
  const items = NAV_ITEMS.filter((item) => showHistory || item.id !== "commands");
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
