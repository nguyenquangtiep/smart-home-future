/**
 * Short device name for a card that already sits under its room's heading: "Đèn trần phòng khách"
 * under "Phòng khách" reads as "Đèn trần". The full name stays on the accessible label and the drawer.
 */
export function shortDeviceName(name: string, roomName: string): string {
  const suffix = ` ${roomName}`.trim().toLowerCase();
  const trimmed = name.trim();
  if (suffix.length === 0 || !trimmed.toLowerCase().endsWith(suffix)) return name;
  const shorter = trimmed.slice(0, trimmed.length - suffix.length).trim();
  return shorter.length > 0 ? shorter : name;
}
