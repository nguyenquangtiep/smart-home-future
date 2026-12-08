import { useState, type FormEvent } from "react";
import { ApiError } from "../api/client";
import type { DemoRole } from "../api/types";
import { useSession } from "../auth/SessionContext";
import { Brand } from "../components/Brand";

const DEMO_CHOICES: { role: DemoRole; label: string; hint: string }[] = [
  { role: "owner", label: "Chủ nhà", hint: "Điều khiển mọi thiết bị và duyệt lệnh chờ" },
  { role: "member", label: "Thành viên", hint: "Điều khiển thiết bị; mở khóa cửa cần chủ nhà xác nhận" },
  { role: "guest", label: "Khách", hint: "Chỉ xem trạng thái, không điều khiển" },
];

export function LoginPage() {
  const { state, login, demoRoles, demoLogin } = useSession();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [demoBusy, setDemoBusy] = useState<DemoRole | null>(null);
  const notice = state.status === "anonymous" ? state.notice : null;

  // No password is typed or sent from the browser: the server signs in the chosen demo account.
  const quickLogin = async (role: DemoRole) => {
    setDemoBusy(role);
    setError(null);
    try {
      await demoLogin(role);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Không đăng nhập demo được. Hãy thử lại.");
      setDemoBusy(null);
    }
  };

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(email.trim(), password);
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught.message : "Không kết nối được máy chủ. Hãy thử lại.",
      );
    } finally {
      setBusy(false);
      setPassword("");
    }
  };

  return (
    <main className="login">
      <form className="login__card" onSubmit={submit} aria-labelledby="login-title">
        <div className="login__brand"><Brand variant="full" /></div>
        <h1 id="login-title">Đăng nhập</h1>
        <p className="muted">Bản demo chỉ dùng thiết bị giả lập. Không kết nối thiết bị trong nhà thật.</p>
        {notice !== null && <p className="page-note" role="status">{notice}</p>}
        {demoRoles.length > 0 && (
          <section className="demo-login demo-login--primary" aria-labelledby="demo-login-title">
            <h2 id="demo-login-title">Dùng thử nhanh</h2>
            <p className="small muted">Chọn một tài khoản demo có sẵn. Không cần nhập mật khẩu; chỉ điều khiển nhà mô phỏng.</p>
            <div className="demo-login__options">
              {DEMO_CHOICES.filter((choice) => demoRoles.includes(choice.role)).map((choice) => (
                <button
                  key={choice.role}
                  type="button"
                  className="demo-login__option"
                  disabled={busy || demoBusy !== null}
                  aria-busy={demoBusy === choice.role}
                  onClick={() => void quickLogin(choice.role)}
                >
                  <strong>{demoBusy === choice.role ? "Đang vào…" : choice.label}</strong>
                  <span className="small muted">{choice.hint}</span>
                </button>
              ))}
            </div>
          </section>
        )}

        {demoRoles.length > 0 && (
          <p className="login__divider" aria-hidden="true"><span>hoặc đăng nhập bằng email</span></p>
        )}
        <label className="field">
          <span>Email</span>
          <input
            type="email"
            name="email"
            autoComplete="username"
            required
            maxLength={254}
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
        </label>
        <label className="field">
          <span>Mật khẩu</span>
          <input
            type="password"
            name="password"
            autoComplete="current-password"
            required
            maxLength={1024}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </label>
        {error !== null && (
          <p className="page-note page-note--error" role="alert">
            {error}
          </p>
        )}
        <button type="submit" className="button button--primary" disabled={busy || demoBusy !== null}>
          {busy ? "Đang đăng nhập…" : "Đăng nhập"}
        </button>
      </form>
    </main>
  );
}
