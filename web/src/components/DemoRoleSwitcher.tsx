import { useState, type ChangeEvent } from "react";
import { ApiError } from "../api/client";
import type { DemoRole } from "../api/types";
import { useSession } from "../auth/SessionContext";
import { useHome } from "../home/HomeProvider";

const DEMO_ROLE_LABEL: Record<DemoRole, string> = {
  owner: "Chủ nhà",
  member: "Thành viên",
  guest: "Khách",
};

/** Quick switch between the three synthetic demo accounts. Shown only for demo sessions. */
export function DemoRoleSwitcher() {
  const { state, demoRoles, demoLogin } = useSession();
  const { role } = useHome();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (state.status !== "authenticated" || demoRoles.length === 0) return null;
  if (!state.session.user.email.endsWith("@demo.invalid")) return null;

  const change = async (event: ChangeEvent<HTMLSelectElement>) => {
    const next = event.target.value as DemoRole;
    if (next === role) return;
    setBusy(true);
    setError(null);
    try {
      await demoLogin(next);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Không đổi được vai trò. Hãy thử lại.");
      setBusy(false);
    }
  };

  return (
    <div className="demo-switch">
      <label>
        <span className="demo-switch__label small muted">Vai trò demo</span>
        <select value={role} onChange={(event) => void change(event)} disabled={busy} aria-describedby={error ? "demo-switch-error" : undefined}>
          {demoRoles.map((option) => (
            <option key={option} value={option}>
              {DEMO_ROLE_LABEL[option]}
            </option>
          ))}
        </select>
      </label>
      {error !== null && (
        <span id="demo-switch-error" className="small" role="alert">
          {error}
        </span>
      )}
    </div>
  );
}
