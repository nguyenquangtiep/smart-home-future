import { useState, type FormEvent } from "react";
import { ApiError } from "../api/client";
import { useSession } from "../auth/SessionContext";
import { Brand } from "../components/Brand";

export function LoginPage() {
  const { state, login } = useSession();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const notice = state.status === "anonymous" ? state.notice : null;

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
        <button type="submit" className="button button--primary" disabled={busy}>
          {busy ? "Đang đăng nhập…" : "Đăng nhập"}
        </button>
      </form>
    </main>
  );
}
