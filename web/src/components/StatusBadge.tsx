import { Check, HelpCircle, History, Loader2, WifiOff } from "lucide-react";
import type { DisplayStatus } from "../api/types";
import { DISPLAY_STATUS_LABEL } from "../home/labels";

const ICON: Partial<Record<DisplayStatus, typeof Check>> = {
  confirmed: Check,
  pending: Loader2,
  stale: History,
  unknown: HelpCircle,
  offline: WifiOff,
};

/**
 * Shows only states the person must act on or double-check. "simulated" is not repeated on each
 * card: the demo disclosure is shown once, globally. Icon + text, never colour alone.
 */
export function StatusBadge({ status, title }: { status: DisplayStatus; title?: string }) {
  if (status === "simulated" || status === "confirmed") return null;
  const Icon = ICON[status] ?? HelpCircle;
  return (
    <span className={`badge badge--${status}`} title={title}>
      <Icon size={14} aria-hidden="true" className={status === "pending" ? "spin" : undefined} />
      <span>{DISPLAY_STATUS_LABEL[status]}</span>
    </span>
  );
}
