import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Eye, EyeOff, KeyRound, Lock, LogIn, ShieldCheck, UserPlus, X } from "lucide-react";
import { api } from "../api/client";
import type { AuthStatus } from "../types";

interface Props {
  open: boolean;
  lockedGate: boolean;
  authStatus: AuthStatus | null;
  initialMode?: "login" | "register";
  onClose: () => void;
  onAuthenticated: () => void;
}

export function evaluatePasswordStrength(pw: string) {
  let score = 0;
  if (pw.length >= 6) score += 1;
  if (pw.length >= 10) score += 1;
  if (/[A-Z]/.test(pw) && /[a-z]/.test(pw)) score += 1;
  if (/\d/.test(pw) && /[^A-Za-z0-9]/.test(pw)) score += 1;

  if (!pw) return { score: 0, pct: 0, label: "", color: "var(--muted)" };
  if (score <= 1) return { score, pct: 25, label: "Weak", color: "var(--red)" };
  if (score === 2) return { score, pct: 55, label: "Fair", color: "var(--amber)" };
  if (score === 3) return { score, pct: 80, label: "Good", color: "var(--cyan)" };
  return { score, pct: 100, label: "Strong", color: "var(--green)" };
}

export function AuthModal({
  open,
  lockedGate,
  authStatus,
  initialMode = "login",
  onClose,
  onAuthenticated,
}: Props) {
  const [mode, setMode] = useState<"login" | "register">(initialMode);
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPw, setConfirmPw] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  useEffect(() => {
    if (!open) return;
    setErr("");
    setPassword("");
    setConfirmPw("");
    setMode(authStatus?.has_accounts === false ? "register" : initialMode);
  }, [open, initialMode, authStatus?.has_accounts]);

  useEffect(() => {
    if (!open || lockedGate) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, lockedGate, onClose]);

  const strength = useMemo(() => evaluatePasswordStrength(password), [password]);

  if (!open) return null;

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setErr("");
    const uname = username.trim();
    if (!uname) {
      setErr(mode === "login" ? "Enter your username or email." : "Choose a username.");
      return;
    }
    if (mode === "register") {
      if (uname.length < 2 || /\s/.test(uname)) {
        setErr("Username must be at least 2 characters with no spaces.");
        return;
      }
      if (password.length < 6) {
        setErr("Use at least 6 characters for your password.");
        return;
      }
      if (password !== confirmPw) {
        setErr("Passwords do not match.");
        return;
      }
    }

    setBusy(true);
    try {
      const res =
        mode === "register"
          ? await api.registerAccount(uname, password, email.trim())
          : await api.loginAccount(uname, password);
      localStorage.setItem("lifeos_auth_token", res.token);
      setPassword("");
      setConfirmPw("");
      onAuthenticated();
      if (!lockedGate) onClose();
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : "Authentication failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div
      className="modal-backdrop"
      onClick={() => {
        if (!lockedGate) onClose();
      }}
    >
      <div
        className="modal-card"
        style={{ maxWidth: 440 }}
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-label="Account authentication"
      >
        <div className="card-header" style={{ alignItems: "flex-start" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <div
              className="brand-mark"
              style={{ width: 40, height: 40, borderRadius: 12, flexShrink: 0 }}
            >
              {lockedGate ? <Lock size={18} /> : <ShieldCheck size={18} />}
            </div>
            <div>
              <h2 style={{ margin: 0, fontSize: "1.12rem" }}>
                {lockedGate
                  ? "Workspace Locked"
                  : mode === "login"
                    ? "Sign In to LifeOS"
                    : "Create LifeOS Account"}
              </h2>
              <span className="kpi-sub">
                {lockedGate
                  ? "App Lock is armed. Sign in to unlock your local workspace."
                  : mode === "login"
                    ? "Access your profile, sessions & encrypted backups"
                    : "Salted PBKDF2-SHA256 local credentials"}
              </span>
            </div>
          </div>

          {!lockedGate && (
            <button type="button" className="btn-icon" onClick={onClose} aria-label="Close">
              <X size={16} />
            </button>
          )}
        </div>

        {/* Segmented Mode Switch */}
        <div className="seg-switch" style={{ marginBottom: 16 }}>
          <button
            type="button"
            className={`seg-btn ${mode === "login" ? "active" : ""}`}
            onClick={() => {
              setMode("login");
              setErr("");
            }}
          >
            <LogIn size={14} /> Sign In
          </button>
          <button
            type="button"
            className={`seg-btn ${mode === "register" ? "active" : ""}`}
            onClick={() => {
              setMode("register");
              setErr("");
            }}
          >
            <UserPlus size={14} /> Create Account
          </button>
        </div>

        {err && (
          <div className="toast error" style={{ marginBottom: 12 }}>
            {err}
          </div>
        )}

        <form onSubmit={handleSubmit} className="list" style={{ gap: 12 }}>
          <div className="field">
            <label className="field-label">
              {mode === "login" ? "Username or Email" : "Username"}
            </label>
            <input
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder={mode === "login" ? "e.g., aswan or name@domain.com" : "e.g., aswan"}
              autoComplete="username"
              autoFocus
              required
            />
          </div>

          {mode === "register" && (
            <div className="field">
              <label className="field-label">Email (Optional)</label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="name@example.com (for sign-in)"
                autoComplete="email"
              />
            </div>
          )}

          <div className="field">
            <label className="field-label">Password</label>
            <div style={{ position: "relative", display: "flex", alignItems: "center" }}>
              <input
                type={showPw ? "text" : "password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={mode === "register" ? "Min 6 characters" : "Enter password"}
                autoComplete={mode === "login" ? "current-password" : "new-password"}
                style={{ paddingRight: 38 }}
                required
              />
              <button
                type="button"
                onClick={() => setShowPw((s) => !s)}
                aria-label={showPw ? "Hide password" : "Show password"}
                style={{
                  position: "absolute",
                  right: 8,
                  background: "transparent",
                  border: "none",
                  color: "var(--muted)",
                  cursor: "pointer",
                  padding: 4,
                  display: "inline-flex",
                }}
              >
                {showPw ? <EyeOff size={15} /> : <Eye size={15} />}
              </button>
            </div>
            {mode === "register" && password.length > 0 && (
              <div style={{ display: "flex", flexDirection: "column", gap: 4, marginTop: 4 }}>
                <div className="progress-track" style={{ height: 5 }}>
                  <div
                    className="progress-fill"
                    style={{ width: `${strength.pct}%`, background: strength.color }}
                  />
                </div>
                <span className="kpi-sub" style={{ fontSize: "0.74rem", color: strength.color }}>
                  Strength: {strength.label}
                </span>
              </div>
            )}
          </div>

          {mode === "register" && (
            <div className="field">
              <label className="field-label">Confirm Password</label>
              <input
                type={showPw ? "text" : "password"}
                value={confirmPw}
                onChange={(e) => setConfirmPw(e.target.value)}
                placeholder="Re-enter password"
                autoComplete="new-password"
                required
              />
              {confirmPw.length > 0 && confirmPw !== password && (
                <span className="kpi-sub" style={{ color: "var(--red-text)", fontSize: "0.74rem" }}>
                  Passwords do not match
                </span>
              )}
            </div>
          )}

          <button type="submit" className="btn" disabled={busy} style={{ justifyContent: "center", marginTop: 4 }}>
            <KeyRound size={15} />
            {busy
              ? mode === "register"
                ? "Creating Account..."
                : "Signing In..."
              : mode === "register"
                ? "Create Account & Enter"
                : lockedGate
                  ? "Unlock Workspace"
                  : "Sign In"}
          </button>
        </form>
      </div>
    </div>
  );
}
