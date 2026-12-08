import { Check, FlaskConical, HelpCircle, History, Loader2, WifiOff } from "lucide-react";
import type { DisplayStatus } from "../api/types";
import { DISPLAY_STATUS_LABEL } from "../home/labels";

const ICON: Record<DisplayStatus, typeof Check> = {
  confirmed: Check,
  simulated: FlaskConical,
  pending: Loader2,
  stale: History,
  unknown: HelpCircle,
  offline: WifiOff,
};

/** Icon + text label + class-based border style: never color alone (VISUAL_DESIGN_STANDARD §3.3). */
export function StatusBadge({ status, title }: { status: DisplayStatus; title?: string }) {
  const Icon = ICON[status];
  return (
    <span className={`badge badge--${status}`} title={title}>
      <Icon size={14} aria-hidden="true" className={status === "pending" ? "spin" : undefined} />
      <span>{DISPLAY_STATUS_LABEL[status]}</span>
    </span>
  );
}
