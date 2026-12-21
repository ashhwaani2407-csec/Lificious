import { useEffect, useMemo, useState, type ChangeEvent, type FormEvent } from "react";
import {
  Activity,
  Bot,
  Camera,
  Check,
  Droplets,
  Eye,
  EyeOff,
  Footprints,
  KeyRound,
  Lock,
  LogIn,
  LogOut,
  Mail,
  MonitorSmartphone,
  Moon,
  Save,
  Shield,
  ShieldCheck,
  Trash2,
  Unlock,
  User,
  UserPlus,
  X,
} from "lucide-react";
import { api } from "../api/client";
import type { AuthSessionInfo, AuthStatus, UserProfile } from "../types";
import { evaluatePasswordStrength } from "./AuthModal";
import { RadialGaugeRing } from "./Infographics";

interface Props {
  refreshSignal: number;
  onChanged: () => void;
  onOpenAuth: (mode: "login" | "register") => void;
}

function resizeImageToDataUrl(file: File, size = 240): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const img = new Image();
      img.onload = () => {
        const canvas = document.createElement("canvas");
        canvas.width = size;
        canvas.height = size;
        const ctx = canvas.getContext("2d");
        if (!ctx) return reject(new Error("Canvas unavailable"));
        const minSide = Math.min(img.width, img.height);
        const sx = (img.width - minSide) / 2;
        const sy = (img.height - minSide) / 2;
        ctx.drawImage(img, sx, sy, minSide, minSide, 0, 0, size, size);
        resolve(canvas.toDataURL("image/jpeg", 0.85));
      };
      img.onerror = () => reject(new Error("Invalid image file"));
      img.src = String(reader.result);
    };
    reader.onerror = () => reject(new Error("Failed to read file"));
    reader.readAsDataURL(file);
  });
}

export function ProfileView({ refreshSignal, onChanged, onOpenAuth }: Props) {
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [authStatus, setAuthStatus] = useState<AuthStatus | null>(null);
  const [sessions, setSessions] = useState<AuthSessionInfo[]>([]);
  const [sessionsOpen, setSessionsOpen] = useState(false);

  const [pwModalOpen, setPwModalOpen] = useState(false);
  const [curPw, setCurPw] = useState("");
  const [newPw, setNewPw] = useState("");
  const [confirmPw, setConfirmPw] = useState("");
  const [showPwFields, setShowPwFields] = useState(false);
  const [revokeOthers, setRevokeOthers] = useState(true);

  const [editingEmail, setEditingEmail] = useState(false);
  const [emailDraft, setEmailDraft] = useState("");

  const [statusMsg, setStatusMsg] = useState("");
  const [errorMsg, setErrorMsg] = useState("");
  const [calTol, setCalTol] = useState(15);
  const [minTaskPct, setMinTaskPct] = useState(70);

  const newPwStrength = useMemo(() => evaluatePasswordStrength(newPw), [newPw]);

  async function load() {
    const auth = await api.getAuthStatus();
    setAuthStatus(auth);
    if (auth.user) {
      setEmailDraft(auth.user.email || "");
      try {
        const s = await api.listSessions();
        setSessions(s.sessions);
      } catch {
        setSessions([]);
      }
    } else {
      setSessions([]);
    }
    if (auth.lock_enabled && !auth.authenticated) {
      setProfile(null);
      return;
    }
    const prof = await api.getProfile();
    setProfile(prof);
    setCalTol(Number(prof.consistency_targets?.calorie_tolerance_pct ?? 15));
    setMinTaskPct(Number(prof.consistency_targets?.min_task_pct ?? 70));
  }

  useEffect(() => {
    void load();
  }, [refreshSignal]);

  useEffect(() => {
    if (!pwModalOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setPwModalOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [pwModalOpen]);

  async function handleSaveEmail() {
    setErrorMsg("");
    setStatusMsg("");
    try {
      await api.updateAccount(emailDraft);
      setEditingEmail(false);
      setStatusMsg("Account email updated.");
      await load();
      onChanged();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to update email");
    }
  }

  async function handleChangePassword(e: FormEvent) {
    e.preventDefault();
    setErrorMsg("");
    setStatusMsg("");
    if (newPw.length < 6) {
      setErrorMsg("New password must be at least 6 characters.");
      return;
    }
    if (newPw !== confirmPw) {
      setErrorMsg("New passwords do not match.");
      return;
    }
    try {
      const res = await api.changePassword(curPw, newPw, revokeOthers);
      setPwModalOpen(false);
      setCurPw("");
      setNewPw("");
      setConfirmPw("");
      setStatusMsg(
        res.revoked_other_sessions > 0
          ? `Password updated & ${res.revoked_other_sessions} other session(s) signed out.`
          : "Password updated successfully.",
      );
      await load();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Password change failed");
    }
  }

  async function handleRevokeOtherSessions() {
    setErrorMsg("");
    try {
      const res = await api.revokeOtherSessions();
      setStatusMsg(`Signed out ${res.revoked} other session(s).`);
      await load();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to revoke sessions");
    }
  }

  async function handleLogout() {
    await api.logoutAccount();
    localStorage.removeItem("lifeos_auth_token");
    setSessionsOpen(false);
    setStatusMsg("Signed out.");
    await load();
    onChanged();
  }

  async function handleToggleLock() {
    if (!authStatus) return;
    setErrorMsg("");
    try {
      const res = await api.setAuthLock(!authStatus.lock_enabled);
      setStatusMsg(res.lock_enabled ? "App Lock armed — login required on load." : "App Lock turned off.");
      await load();
      onChanged();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to toggle lock");
    }
  }

  async function handleAvatarUpload(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file || !profile) return;
    try {
      const dataUrl = await resizeImageToDataUrl(file);
      const updated = await api.updateProfile({ avatar_data: dataUrl });
      setProfile(updated);
      setStatusMsg("Photo updated.");
      onChanged();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Upload failed");
    }
  }

  async function handleRemoveAvatar() {
    if (!profile) return;
    const updated = await api.updateProfile({ avatar_data: "" });
    setProfile(updated);
    setStatusMsg("Photo removed.");
    onChanged();
  }

  async function handleSave(e: FormEvent) {
    e.preventDefault();
    if (!profile) return;
    const updated = await api.updateProfile({
      display_name: profile.display_name,
      age: profile.age,
      sex: profile.sex,
      height_cm: profile.height_cm,
      weight_kg: profile.weight_kg,
      target_weight_kg: profile.target_weight_kg,
      activity_level: profile.activity_level,
      fitness_goal: profile.fitness_goal,
      target_delta_kcal: profile.target_delta_kcal,
      currency: profile.currency,
      tax_country: profile.tax_country,
      fiscal_year_start_month: profile.fiscal_year_start_month,
      bio: profile.bio,
      occupation: profile.occupation,
      city: profile.city,
      daily_water_liters: profile.daily_water_liters,
      sleep_target_hours: profile.sleep_target_hours,
      daily_steps_goal: profile.daily_steps_goal,
      risk_profile: profile.risk_profile,
      consistency_targets: {
        calorie_tolerance_pct: calTol,
        min_task_pct: minTaskPct,
      },
      bot_secret: profile.bot_secret,
    });
    setProfile(updated);
    setStatusMsg("Profile saved.");
    onChanged();
  }

  const nt = profile?.nutrition_targets;
  const initials = (profile?.display_name || authStatus?.user?.username || "P").slice(0, 2).toUpperCase();
  const bmiPct = profile ? Math.min(100, Math.round((profile.bmi / 35) * 100)) : 0;

  return (
    <>
      {statusMsg && <div className="toast">{statusMsg}</div>}
      {errorMsg && <div className="toast error">{errorMsg}</div>}

      {/* Robust Account & Security Hub (opens Auth Pop-Up & Change Password Pop-Up) */}
      <div className="card card-hero">
        <div className="card-header" style={{ marginBottom: 12 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <div className="brand-mark" style={{ width: 34, height: 34, borderRadius: 10 }}>
              <ShieldCheck size={16} />
            </div>
            <div>
              <h3 style={{ margin: 0 }}>Account &amp; Security Hub</h3>
              <span className="kpi-sub">
                {authStatus?.authenticated && authStatus.user
                  ? `Active session · ${authStatus.active_sessions ?? sessions.length} device session(s)`
                  : authStatus?.has_accounts
                    ? "Sign in to manage lock, sessions & credentials"
                    : "Create a local account for optional App Lock"}
              </span>
            </div>
          </div>

          <div className="form-row">
            {authStatus?.authenticated && authStatus.user ? (
              <>
                <span className="badge green">@{authStatus.user.username}</span>
                <button
                  type="button"
                  className={`btn btn-sm ${authStatus.lock_enabled ? "" : "btn-ghost"}`}
                  onClick={handleToggleLock}
                  title="Require login across the app"
                >
                  {authStatus.lock_enabled ? <Lock size={13} /> : <Unlock size={13} />}
                  {authStatus.lock_enabled ? "App Lock: ON" : "App Lock: OFF"}
                </button>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  onClick={() => {
                    setCurPw("");
                    setNewPw("");
                    setConfirmPw("");
                    setPwModalOpen(true);
                  }}
                >
                  <KeyRound size={13} /> Password
                </button>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  onClick={() => setSessionsOpen((s) => !s)}
                >
                  <MonitorSmartphone size={13} /> Sessions ({sessions.length})
                </button>
                <button type="button" className="btn btn-ghost btn-sm" onClick={() => onOpenAuth("login")}>
                  Switch
                </button>
                <button type="button" className="btn btn-danger btn-sm" onClick={handleLogout}>
                  <LogOut size={13} /> Sign Out
                </button>
              </>
            ) : (
              <>
                <button type="button" className="btn btn-sm" onClick={() => onOpenAuth("login")}>
                  <LogIn size={13} /> Sign In Pop-Up
                </button>
                <button type="button" className="btn btn-ghost btn-sm" onClick={() => onOpenAuth("register")}>
                  <UserPlus size={13} /> Create Account
                </button>
              </>
            )}
          </div>
        </div>

        {authStatus?.authenticated && authStatus.user && (
          <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 14, paddingTop: 4 }}>
            <div style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
              <Mail size={14} color="var(--muted)" />
              {editingEmail ? (
                <div className="form-row" style={{ gap: 6 }}>
                  <input
                    type="email"
                    value={emailDraft}
                    onChange={(e) => setEmailDraft(e.target.value)}
                    placeholder="name@example.com"
                    style={{ width: 220, padding: "5px 9px" }}
                  />
                  <button type="button" className="btn btn-sm" onClick={handleSaveEmail}>
                    <Check size={13} />
                  </button>
                  <button type="button" className="btn btn-ghost btn-sm" onClick={() => setEditingEmail(false)}>
                    <X size={13} />
                  </button>
                </div>
              ) : (
                <span className="kpi-sub">
                  {authStatus.user.email || "No recovery email set"}{" "}
                  <button
                    type="button"
                    className="hint-chip"
                    style={{ marginLeft: 4 }}
                    onClick={() => setEditingEmail(true)}
                  >
                    Edit email
                  </button>
                </span>
              )}
            </div>
            {authStatus.session_expires_at && (
              <span className="badge">Session valid until {authStatus.session_expires_at.slice(0, 10)}</span>
            )}
          </div>
        )}

        {sessionsOpen && authStatus?.authenticated && (
          <div className="cat-menu-panel" style={{ marginTop: 12 }}>
            <div className="card-header" style={{ marginBottom: 8 }}>
              <span className="field-label">Active Sessions ({sessions.length})</span>
              {sessions.length > 1 && (
                <button type="button" className="btn btn-danger btn-sm" onClick={handleRevokeOtherSessions}>
                  Sign Out Other Devices
                </button>
              )}
            </div>
            <div className="list">
              {sessions.map((s) => (
                <div key={s.id_prefix + s.created_at} className="list-item" style={{ padding: "7px 10px" }}>
                  <span className="mono" style={{ fontSize: "0.8rem" }}>
                    {s.id_prefix}•••••••• · Created {s.created_at.slice(0, 16).replace("T", " ")} UTC
                  </span>
                  <span className={`badge ${s.is_current ? "green" : ""}`}>
                    {s.is_current ? "This Device" : `Exp ${s.expires_at.slice(0, 10)}`}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {!profile ? (
        <div className="card">
          <div className="kpi-sub">Workspace is locked. Sign in via the pop-up to view your profile.</div>
        </div>
      ) : (
        <>
          <div className="card card-hero" style={{ display: "flex", flexWrap: "wrap", gap: 20, alignItems: "center", justifyContent: "space-between" }}>
            <div style={{ display: "flex", alignItems: "center", gap: 18, flexWrap: "wrap" }}>
              <div className="profile-avatar-lg">
                {profile.avatar_data ? (
                  <img src={profile.avatar_data} alt={profile.display_name} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
                ) : (
                  initials
                )}
              </div>
              <div>
                <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                  <h2 style={{ margin: 0 }}>{profile.display_name}</h2>
                  {profile.occupation && <span className="badge accent">{profile.occupation}</span>}
                  {profile.city && <span className="badge">{profile.city}</span>}
                  <span className="badge green"><Shield size={11} /> {profile.risk_profile}</span>
                </div>
                <div className="kpi-sub" style={{ marginTop: 4 }}>
                  {profile.bio || "Personal focus & motto"}
                </div>
                <div className="form-row" style={{ marginTop: 10 }}>
                  <label className="btn btn-ghost btn-sm" style={{ cursor: "pointer" }}>
                    <Camera size={13} /> Photo
                    <input type="file" accept="image/*" style={{ display: "none" }} onChange={handleAvatarUpload} />
                  </label>
                  {profile.avatar_data && (
                    <button type="button" className="btn btn-danger btn-sm" onClick={handleRemoveAvatar}>
                      <Trash2 size={13} /> Clear
                    </button>
                  )}
                </div>
              </div>
            </div>

            <div style={{ display: "flex", alignItems: "center", gap: 16, flexWrap: "wrap" }}>
              <RadialGaugeRing
                percent={bmiPct}
                size={84}
                strokeWidth={8}
                valueText={String(profile.bmi)}
                subLabel={profile.bmi_category}
                colorStart="var(--green)"
                colorEnd="var(--cyan)"
              />
              <div className="list" style={{ gap: 6 }}>
                <span className="badge cyan"><Moon size={12} /> Sleep {profile.sleep_target_hours}h</span>
                <span className="badge teal"><Droplets size={12} /> Water {profile.daily_water_liters}L</span>
                <span className="badge accent"><Footprints size={12} /> Steps {profile.daily_steps_goal.toLocaleString()}</span>
              </div>
            </div>
          </div>

          {nt && (
            <div className="grid-4">
              <div className="card card-hover">
                <div className="kpi-label">BMR</div>
                <div className="kpi-val">{nt.bmr}</div>
                <div className="kpi-sub">kcal resting</div>
              </div>
              <div className="card card-hover">
                <div className="kpi-label">TDEE</div>
                <div className="kpi-val">{nt.tdee}</div>
                <div className="kpi-sub">{profile.activity_level}</div>
              </div>
              <div className="card card-hover">
                <div className="kpi-label">Target Kcal</div>
                <div className="kpi-val" style={{ color: "var(--accent-text)" }}>{nt.required_calories}</div>
                <div className="kpi-sub">{nt.goal} ({nt.delta_kcal >= 0 ? `+${nt.delta_kcal}` : nt.delta_kcal})</div>
              </div>
              <div className="card card-hover">
                <div className="kpi-label">Macros</div>
                <div className="kpi-val">{nt.protein_target_g}g P</div>
                <div className="kpi-sub">C {nt.carbs_target_g}g · F {nt.fat_target_g}g</div>
              </div>
            </div>
          )}

          <form onSubmit={handleSave} className="grid-2">
            <div className="card">
              <div className="card-header">
                <h2><User size={16} color="var(--accent)" /> Identity &amp; Body</h2>
              </div>
              <div className="list">
                <div className="field-grid">
                  <div className="field">
                    <label className="field-label">Name</label>
                    <input value={profile.display_name} onChange={(e) => setProfile({ ...profile, display_name: e.target.value })} />
                  </div>
                  <div className="field">
                    <label className="field-label">Role</label>
                    <input value={profile.occupation} onChange={(e) => setProfile({ ...profile, occupation: e.target.value })} placeholder="Developer" />
                  </div>
                  <div className="field">
                    <label className="field-label">City</label>
                    <input value={profile.city} onChange={(e) => setProfile({ ...profile, city: e.target.value })} placeholder="Bengaluru" />
                  </div>
                </div>

                <div className="field">
                  <label className="field-label">Bio / Motto</label>
                  <input value={profile.bio} onChange={(e) => setProfile({ ...profile, bio: e.target.value })} placeholder="Daily consistency" />
                </div>

                <div className="field-grid">
                  <div className="field">
                    <label className="field-label">Weight (kg)</label>
                    <input type="number" step="0.1" value={profile.weight_kg} onChange={(e) => setProfile({ ...profile, weight_kg: Number(e.target.value) })} />
                  </div>
                  <div className="field">
                    <label className="field-label">Goal Weight</label>
                    <input
                      type="number"
                      step="0.1"
                      value={profile.target_weight_kg ?? ""}
                      onChange={(e) => setProfile({ ...profile, target_weight_kg: e.target.value ? Number(e.target.value) : null })}
                      placeholder="Optional"
                    />
                  </div>
                  <div className="field">
                    <label className="field-label">Height (cm)</label>
                    <input type="number" step="0.5" value={profile.height_cm} onChange={(e) => setProfile({ ...profile, height_cm: Number(e.target.value) })} />
                  </div>
                  <div className="field">
                    <label className="field-label">Age</label>
                    <input type="number" value={profile.age} onChange={(e) => setProfile({ ...profile, age: Number(e.target.value) })} />
                  </div>
                  <div className="field">
                    <label className="field-label">Sex</label>
                    <select value={profile.sex} onChange={(e) => setProfile({ ...profile, sex: e.target.value })}>
                      <option value="male">Male</option>
                      <option value="female">Female</option>
                      <option value="other">Other</option>
                    </select>
                  </div>
                </div>

                <div className="field-grid">
                  <div className="field">
                    <label className="field-label">Activity</label>
                    <select value={profile.activity_level} onChange={(e) => setProfile({ ...profile, activity_level: e.target.value })}>
                      <option value="sedentary">Sedentary</option>
                      <option value="light">Light</option>
                      <option value="moderate">Moderate</option>
                      <option value="active">Active</option>
                      <option value="very_active">Very Active</option>
                    </select>
                  </div>
                  <div className="field">
                    <label className="field-label">Goal</label>
                    <select value={profile.fitness_goal} onChange={(e) => setProfile({ ...profile, fitness_goal: e.target.value })}>
                      <option value="cut">Cut (-450)</option>
                      <option value="maintain">Maintain</option>
                      <option value="bulk">Bulk (+350)</option>
                    </select>
                  </div>
                  <div className="field">
                    <label className="field-label">Kcal Offset</label>
                    <input type="number" value={profile.target_delta_kcal} onChange={(e) => setProfile({ ...profile, target_delta_kcal: Number(e.target.value) })} />
                  </div>
                </div>
              </div>
            </div>

            <div className="card">
              <div className="card-header">
                <h2><Activity size={16} color="var(--cyan)" /> Habits, Finance &amp; Bot</h2>
              </div>
              <div className="list">
                <div className="field-grid">
                  <div className="field">
                    <label className="field-label">Sleep (hrs)</label>
                    <input type="number" step="0.5" value={profile.sleep_target_hours} onChange={(e) => setProfile({ ...profile, sleep_target_hours: Number(e.target.value) })} />
                  </div>
                  <div className="field">
                    <label className="field-label">Water (L)</label>
                    <input type="number" step="0.25" value={profile.daily_water_liters} onChange={(e) => setProfile({ ...profile, daily_water_liters: Number(e.target.value) })} />
                  </div>
                  <div className="field">
                    <label className="field-label">Steps Goal</label>
                    <input type="number" step="500" value={profile.daily_steps_goal} onChange={(e) => setProfile({ ...profile, daily_steps_goal: Number(e.target.value) })} />
                  </div>
                </div>

                <div className="field-grid">
                  <div className="field">
                    <label className="field-label">Risk</label>
                    <select value={profile.risk_profile} onChange={(e) => setProfile({ ...profile, risk_profile: e.target.value })}>
                      <option value="conservative">Conservative</option>
                      <option value="moderate">Moderate</option>
                      <option value="aggressive">Aggressive</option>
                    </select>
                  </div>
                  <div className="field">
                    <label className="field-label">Currency</label>
                    <input value={profile.currency} onChange={(e) => setProfile({ ...profile, currency: e.target.value.toUpperCase() })} />
                  </div>
                  <div className="field">
                    <label className="field-label">Country</label>
                    <select
                      value={profile.tax_country}
                      onChange={(e) =>
                        setProfile({
                          ...profile,
                          tax_country: e.target.value,
                          fiscal_year_start_month: e.target.value === "IN" ? 4 : 1,
                        })
                      }
                    >
                      <option value="IN">IN</option>
                      <option value="US">US</option>
                    </select>
                  </div>
                </div>

                <div className="field-grid">
                  <div className="field">
                    <label className="field-label">FY Month</label>
                    <input type="number" min={1} max={12} value={profile.fiscal_year_start_month} onChange={(e) => setProfile({ ...profile, fiscal_year_start_month: Number(e.target.value) })} />
                  </div>
                  <div className="field">
                    <label className="field-label">Kcal Tol %</label>
                    <input type="number" min={1} max={50} value={calTol} onChange={(e) => setCalTol(Number(e.target.value))} />
                  </div>
                  <div className="field">
                    <label className="field-label">Task Goal %</label>
                    <input type="number" min={10} max={100} value={minTaskPct} onChange={(e) => setMinTaskPct(Number(e.target.value))} />
                  </div>
                </div>

                <div className="field">
                  <label className="field-label"><Bot size={11} /> Bot Secret</label>
                  <input value={profile.bot_secret} onChange={(e) => setProfile({ ...profile, bot_secret: e.target.value })} placeholder="Secret token" />
                </div>

                <button className="btn" type="submit" style={{ width: "fit-content" }}>
                  <Save size={15} /> Save Profile
                </button>
              </div>
            </div>
          </form>
        </>
      )}

      {/* Change Password Modal */}
      {pwModalOpen && (
        <div className="modal-backdrop" onClick={() => setPwModalOpen(false)}>
          <div className="modal-card" style={{ maxWidth: 420 }} onClick={(e) => e.stopPropagation()}>
            <div className="card-header">
              <h3><KeyRound size={16} color="var(--accent)" /> Change Password</h3>
              <button type="button" className="btn-icon" onClick={() => setPwModalOpen(false)} aria-label="Close">
                <X size={15} />
              </button>
            </div>

            <form onSubmit={handleChangePassword} className="list" style={{ gap: 12 }}>
              <div className="field">
                <label className="field-label">Current Password</label>
                <div style={{ position: "relative", display: "flex", alignItems: "center" }}>
                  <input
                    type={showPwFields ? "text" : "password"}
                    value={curPw}
                    onChange={(e) => setCurPw(e.target.value)}
                    placeholder="Current password"
                    style={{ paddingRight: 36 }}
                    required
                  />
                  <button
                    type="button"
                    onClick={() => setShowPwFields((s) => !s)}
                    style={{ position: "absolute", right: 8, background: "transparent", border: "none", color: "var(--muted)", cursor: "pointer" }}
                  >
                    {showPwFields ? <EyeOff size={14} /> : <Eye size={14} />}
                  </button>
                </div>
              </div>

              <div className="field">
                <label className="field-label">New Password</label>
                <input
                  type={showPwFields ? "text" : "password"}
                  value={newPw}
                  onChange={(e) => setNewPw(e.target.value)}
                  placeholder="Min 6 characters"
                  required
                />
                {newPw.length > 0 && (
                  <div style={{ display: "flex", flexDirection: "column", gap: 3, marginTop: 3 }}>
                    <div className="progress-track" style={{ height: 5 }}>
                      <div className="progress-fill" style={{ width: `${newPwStrength.pct}%`, background: newPwStrength.color }} />
                    </div>
                    <span className="kpi-sub" style={{ fontSize: "0.73rem", color: newPwStrength.color }}>
                      Strength: {newPwStrength.label}
                    </span>
                  </div>
                )}
              </div>

              <div className="field">
                <label className="field-label">Confirm Password</label>
                <input
                  type={showPwFields ? "text" : "password"}
                  value={confirmPw}
                  onChange={(e) => setConfirmPw(e.target.value)}
                  placeholder="Re-enter new password"
                  required
                />
              </div>

              <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: "0.82rem", cursor: "pointer" }}>
                <input type="checkbox" checked={revokeOthers} onChange={(e) => setRevokeOthers(e.target.checked)} />
                <span>Sign out all other active sessions</span>
              </label>

              <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
                <button type="button" className="btn btn-ghost btn-sm" onClick={() => setPwModalOpen(false)}>
                  Cancel
                </button>
                <button type="submit" className="btn btn-sm">
                  Update Password
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </>
  );
}
