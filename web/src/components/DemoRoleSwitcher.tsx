import type { ChangeEvent } from "react";
import type { DemoRole } from "../api/types";
import { useSession } from "../auth/SessionContext";
import { useHome } from "../home/HomeProvider";
import { ROLE_LABEL } from "../home/labels";

/**
 * Quick switch between the three synthetic demo accounts. Shown only for demo sessions. While a switch is pending the
 * whole shell is replaced by a placeholder (see App Root), so this control is unmounted and cannot be used twice; a
 * failed switch reports its error at Root level after the session is re-read.
 */
export function DemoRoleSwitcher() {
  const { state, demoRoles, switchingTo, demoLogin } = useSession();
  const { role } = useHome();

  if (state.status !== "authenticated" || demoRoles.length === 0) return null;
  if (!state.session.user.email.endsWith("@demo.invalid")) return null;

  const change = (event: ChangeEvent<HTMLSelectElement>) => {
    const next = event.target.value as DemoRole;
    if (next === role || switchingTo !== null) return;
    void demoLogin(next).catch(() => undefined);
  };

  return (
    <div className="demo-switch">
      <label>
        <span className="demo-switch__label small muted">Vai trò demo</span>
        <select value={role} onChange={change} disabled={switchingTo !== null}>
          {demoRoles.map((option) => (
            <option key={option} value={option}>
              {ROLE_LABEL[option]}
            </option>
          ))}
        </select>
      </label>
    </div>
  );
}
