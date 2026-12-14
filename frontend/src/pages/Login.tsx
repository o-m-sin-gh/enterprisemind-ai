import { useState } from "react";
import { useAuth } from "../auth";
import { ErrorNote } from "../components/ui";

export function LoginPage() {
  const { login } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  return (
    <div className="flex min-h-screen items-center justify-center p-4">
      <form
        className="card w-full max-w-sm space-y-4"
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          setError(null);
          try {
            await login(username, password);
          } catch (err) {
            setError(err);
            setPassword("");
          } finally {
            setBusy(false);
          }
        }}
      >
        <div>
          <h1 className="text-lg font-semibold">EnterpriseMind AI</h1>
          <p className="text-sm text-slate-600">Orbitra Solutions (fictional company, synthetic data)</p>
        </div>
        <label className="block text-sm">
          Work email or employee id
          <input className="input mt-1" autoComplete="username" value={username} required
            onChange={(e) => setUsername(e.target.value)} placeholder="EMP-010" />
        </label>
        <label className="block text-sm">
          Password
          <input className="input mt-1" type="password" autoComplete="current-password" value={password} required
            onChange={(e) => setPassword(e.target.value)} />
        </label>
        <ErrorNote error={error} />
        <button className="btn-primary w-full justify-center" type="submit" disabled={busy}>
          {busy ? "Signing in…" : "Sign in"}
        </button>
        <p className="text-xs text-slate-500">
          Demo users: EMP-010 (employee), EMP-002 (manager), EMP-003 (HR manager), EMP-004 (IT admin), EMP-120
          (system admin). The password is the EM_DEMO_PASSWORD you set when seeding.
        </p>
      </form>
    </div>
  );
}
