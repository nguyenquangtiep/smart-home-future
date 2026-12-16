import type { DemoRole } from "../api/types";
import { ROLE_LABEL } from "../home/labels";

/**
 * Shown in place of the whole shell while a demo role switch is pending. It renders no page content, navigation or
 * action of the previous role, so nothing from that role stays visible or clickable during the transition.
 */
export function RoleSwitchPending({ role }: { role: DemoRole }) {
  return (
    <main className="content" aria-busy="true">
      <p className="page-note" role="status">
        Đang chuyển sang vai trò {ROLE_LABEL[role]}…
      </p>
    </main>
  );
}
