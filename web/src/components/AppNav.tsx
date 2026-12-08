import { History, House, LayoutDashboard, type LucideIcon } from "lucide-react";

export type Tab = "home" | "rooms" | "commands";

const NAV_ITEMS: { id: Tab; label: string; icon: LucideIcon }[] = [
  { id: "home", label: "Tổng quan", icon: LayoutDashboard },
  { id: "rooms", label: "Phòng & thiết bị", icon: House },
  { id: "commands", label: "Lệnh & lịch sử", icon: History },
];

export function tabLabel(tab: Tab): string {
  return NAV_ITEMS.find((item) => item.id === tab)?.label ?? "";
}

/** One navigation list. The shell places a "side" copy on desktop and a "bottom" copy on phones. */
export function AppNav({ tab, onChange, variant }: { tab: Tab; onChange: (tab: Tab) => void; variant: "side" | "bottom" }) {
  return (
    <nav className={`nav nav--${variant}`} aria-label="Điều hướng chính">
      {NAV_ITEMS.map(({ id, label, icon: Icon }) => (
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
