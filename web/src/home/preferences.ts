import type { PreferenceItem, PreferenceStatus } from "../api/types";

/** Vietnamese label of a preference status, as shown to the person. */
export function preferenceStatusLabel(status: PreferenceStatus): string {
  switch (status) {
    case "active":
      return "Đang dùng";
    case "disabled":
      return "Đang tắt";
    case "expired":
      return "Hết hạn, không dùng";
    case "unset":
      return "Chưa đặt";
  }
}

/** True when the value lies in the device range and on its step grid. The server decides; this
 *  only keeps the confirm button honest before a request is sent. */
export function isSteppedValue(value: number, item: PreferenceItem): boolean {
  if (!Number.isFinite(value)) return false;
  if (value < item.minimum || value > item.maximum) return false;
  const steps = (value - item.minimum) / item.step;
  return Math.abs(steps - Math.round(steps)) < 1e-9;
}

/** The explanation line a plan card shows for a preference it used (ADR 0017, proposal 7). */
export function preferenceExplanation(item: PreferenceItem): string {
  return `Theo sở thích bạn đã đặt: ${item.label.toLowerCase()} ${item.value ?? ""} ${item.unit}.`;
}
