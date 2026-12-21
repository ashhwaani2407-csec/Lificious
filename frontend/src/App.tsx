import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  BarChart3,
  Bell,
  BookOpen,
  CalendarDays,
  CheckCircle2,
  Clock,
  Gift,
  LayoutDashboard,
  Lock,
  LogIn,
  Palette,
  Sparkles,
  TrendingUp,
  Wallet,
} from "lucide-react";
import { api } from "./api/client";
import { AuthModal } from "./components/AuthModal";
import { DashboardView } from "./components/DashboardView";
import { ExpenseView } from "./components/ExpenseView";
import { FitnessView } from "./components/FitnessView";
import { GuideFaqView } from "./components/GuideFaqView";
import { InsightsBackupView } from "./components/InsightsBackupView";
import { InvestmentsView } from "./components/InvestmentsView";
import { PlannerView } from "./components/PlannerView";
import { ProfileView } from "./components/ProfileView";
import { QuickCaptureBar } from "./components/QuickCaptureBar";
import { RemindersPanel, buildReminders } from "./components/RemindersPanel";
import { WeirdView } from "./components/WeirdView";
import { WishlistView } from "./components/WishlistView";
import type { AuthStatus, DashboardToday, UserProfile, WeeklyReview } from "./types";
import { formatLocalHeaderClock, getLocalTodayIso } from "./utils/date";

const DOCK_ITEMS = [
  { id: "dashboard", label: "Today", icon: LayoutDashboard },
  { id: "planner", label: "Planner", icon: CalendarDays },
  { id: "fitness", label: "Fitness", icon: Activity },
  { id: "expenses", label: "Expense", icon: Wallet },
  { id: "investments", label: "Invest", icon: TrendingUp },
  { id: "wishlist", label: "Wishlist", icon: Gift },
  { id: "weird", label: "Weird", icon: Sparkles },
  { id: "insights", label: "Insights", icon: BarChart3 },
];

const THEMES = [
  { id: "midnight", label: "Midnight" },
  { id: "daylight", label: "Daylight" },
  { id: "forest", label: "Forest" },
  { id: "sunset", label: "Sunset" },
] as const;

type ThemeId = (typeof THEMES)[number]["id"];

export function App() {
  const [tab, setTab] = useState("dashboard");
  const [refreshSignal, setRefreshSignal] = useState(0);
  const [localToday, setLocalToday] = useState(() => getLocalTodayIso());
  const [clockText, setClockText] = useState(() => formatLocalHeaderClock());
  const todayRef = useRef(localToday);

  const [dashboard, setDashboard] = useState<DashboardToday | null>(null);
  const [weeklyReview, setWeeklyReview] = useState<WeeklyReview | null>(null);
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [authStatus, setAuthStatus] = useState<AuthStatus | null>(null);
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [authModalMode, setAuthModalMode] = useState<"login" | "register">("login");
  const [error, setError] = useState<string | null>(null);
  const [bellOpen, setBellOpen] = useState(false);

  const [masked, setMasked] = useState<boolean>(() => localStorage.getItem("lifeos_mask_portfolio") === "true");
  const [theme, setTheme] = useState<ThemeId>(() => {
    const saved = localStorage.getItem("lifeos_theme") as ThemeId | null;
    return saved && THEMES.some((t) => t.id === saved) ? saved : "midnight";
  });

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("lifeos_theme", theme);
  }, [theme]);

  // Keep real-world local date and clock synced & auto-reset on midnight rollover
  useEffect(() => {
    const syncClock = () => {
      const now = new Date();
      setClockText(formatLocalHeaderClock(now));
      const iso = getLocalTodayIso(now);
      if (iso !== todayRef.current) {
        todayRef.current = iso;
        setLocalToday(iso);
        setRefreshSignal((s) => s + 1);
      }
    };
    const timer = window.setInterval(syncClock, 15000);
    window.addEventListener("focus", syncClock);
    document.addEventListener("visibilitychange", syncClock);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("focus", syncClock);
      document.removeEventListener("visibilitychange", syncClock);
    };
  }, []);

  const toggleMask = useCallback(() => {
    setMasked((prev) => {
      const next = !prev;
      localStorage.setItem("lifeos_mask_portfolio", String(next));
      return next;
    });
  }, []);

  const cycleTheme = () => {
    const idx = THEMES.findIndex((t) => t.id === theme);
    const next = THEMES[(idx + 1) % THEMES.length];
    setTheme(next.id);
  };

  const triggerRefresh = useCallback(() => {
    setRefreshSignal((s) => s + 1);
  }, []);

  useEffect(() => {
    let active = true;
    api
      .getAuthStatus()
      .then(async (auth) => {
        if (!active) return;
        setAuthStatus(auth);
        if (auth.lock_enabled && !auth.authenticated) {
          setDashboard(null);
          setWeeklyReview(null);
          setProfile(null);
          setError(null);
          return;
        }
        const [d, rev, prof] = await Promise.all([
          api.getDashboardToday(localToday),
          api.getCurrentWeeklyReview(),
          api.getProfile(),
        ]);
        if (!active) return;
        setDashboard(d);
        setWeeklyReview(rev);
        setProfile(prof);
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Backend not reachable");
      });
    return () => {
      active = false;
    };
  }, [refreshSignal, localToday]);

  const headerReminders = useMemo(
    () => buildReminders(dashboard?.planner, Date.now()),
    [dashboard?.planner]
  );

  const currentThemeLabel = THEMES.find((t) => t.id === theme)?.label ?? "Midnight";
  const initials = (profile?.display_name || "P").slice(0, 2).toUpperCase();

  return (
    <>
      <div className="ambient-canvas" aria-hidden="true">
        <div className="orb orb-1" />
        <div className="orb orb-2" />
        <div className="orb orb-3" />
      </div>

      <div className="app-shell">
        <header className="top-header">
          <div className="brand">
            <div className="brand-mark">
              <Sparkles size={17} />
            </div>
            <div>
              <h1>LifeOS</h1>
              <span className="mono">{clockText}</span>
            </div>
          </div>

          <nav className="iphone-dock" aria-label="Primary Navigation">
            {DOCK_ITEMS.map((item) => {
              const Icon = item.icon;
              return (
                <button
                  key={item.id}
                  type="button"
                  className={`iphone-tab ${tab === item.id ? "active" : ""}`}
                  onClick={() => setTab(item.id)}
                >
                  <Icon size={17} />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>

          <div className="header-actions">
            <button
              type="button"
              className={`ios-icon-btn ${tab === "guide" ? "active" : ""}`}
              onClick={() => setTab("guide")}
              title="Guide & FAQs"
            >
              <BookOpen size={16} />
            </button>

            <div className="reminder-bell">
              <button
                type="button"
                className="ios-icon-btn"
                onClick={() => setBellOpen((o) => !o)}
                title="Reminders"
              >
                <Bell size={16} color={headerReminders.length > 0 ? "var(--amber)" : "var(--text)"} />
              </button>
              {headerReminders.length > 0 && <span className="bell-count">{headerReminders.length}</span>}

              {bellOpen && (
                <div className="reminder-popover">
                  <div className="card-header" style={{ marginBottom: 8 }}>
                    <h3>Reminders</h3>
                    <button type="button" className="hint-chip" onClick={() => setBellOpen(false)}>Close</button>
                  </div>
                  <div className="list" style={{ maxHeight: 260, overflowY: "auto" }}>
                    {headerReminders.length === 0 ? (
                      <div className="kpi-sub">No active reminders.</div>
                    ) : (
                      headerReminders.map(({ item, kind, badgeText }) => (
                        <div key={item.id} className="list-item">
                          <div>
                            <div style={{ fontWeight: 600, fontSize: "0.84rem" }}>{item.title}</div>
                            <span className={`badge ${kind === "overdue" ? "red" : kind === "soon" ? "amber" : "cyan"}`}>
                              <Clock size={10} /> {badgeText}
                            </span>
                          </div>
                          <button
                            type="button"
                            className="btn-icon"
                            title="Done"
                            onClick={async () => {
                              await api.patchPlannerItem(item.id, { status: "done" });
                              triggerRefresh();
                            }}
                          >
                            <CheckCircle2 size={14} color="var(--green)" />
                          </button>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>

            <button type="button" className="pill-btn" onClick={cycleTheme} title="Switch theme">
              <Palette size={15} color="var(--accent)" />
              <span>{currentThemeLabel}</span>
            </button>

            {!authStatus?.authenticated && (
              <button
                type="button"
                className="pill-btn"
                onClick={() => {
                  setAuthModalMode(authStatus?.has_accounts ? "login" : "register");
                  setAuthModalOpen(true);
                }}
                title="Sign In / Account"
              >
                {authStatus?.lock_enabled ? <Lock size={14} color="var(--amber)" /> : <LogIn size={14} color="var(--accent)" />}
                <span>Sign In</span>
              </button>
            )}

            <button
              type="button"
              className={`avatar-pill ${tab === "profile" ? "active" : ""}`}
              onClick={() => setTab("profile")}
              title="Profile & Account"
            >
              <span className="avatar-circle">
                {profile?.avatar_data ? (
                  <img src={profile.avatar_data} alt={profile.display_name} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
                ) : (
                  initials
                )}
              </span>
              <span>{authStatus?.user ? `@${authStatus.user.username}` : (profile?.display_name ?? "Profile")}</span>
            </button>
          </div>
        </header>

        <div className="workspace-body">
          <aside className="left-rail">
            <QuickCaptureBar onCaptured={triggerRefresh} />
            <RemindersPanel
              planner={dashboard?.planner}
              onRefresh={triggerRefresh}
              onOpenPlanner={() => setTab("planner")}
            />
          </aside>

          <div className="main-col">
            <main className="content">
              {error && <div className="toast error">{error}</div>}
              <div key={tab} className="page-enter">
                {tab === "dashboard" && (
                  <DashboardView
                    data={dashboard}
                    weeklyReview={weeklyReview}
                    onRefresh={triggerRefresh}
                    onNavigate={setTab}
                    masked={masked}
                    onToggleMask={toggleMask}
                  />
                )}
                {tab === "planner" && (
                  <PlannerView refreshSignal={refreshSignal} onChanged={triggerRefresh} localToday={localToday} />
                )}
                {tab === "fitness" && (
                  <FitnessView refreshSignal={refreshSignal} onChanged={triggerRefresh} localToday={localToday} />
                )}
                {tab === "expenses" && (
                  <ExpenseView
                    refreshSignal={refreshSignal}
                    onChanged={triggerRefresh}
                    masked={masked}
                    onToggleMask={toggleMask}
                    localToday={localToday}
                  />
                )}
                {tab === "investments" && (
                  <InvestmentsView
                    refreshSignal={refreshSignal}
                    onChanged={triggerRefresh}
                    masked={masked}
                    onToggleMask={toggleMask}
                    localToday={localToday}
                  />
                )}
                {tab === "wishlist" && (
                  <WishlistView
                    refreshSignal={refreshSignal}
                    onChanged={triggerRefresh}
                    masked={masked}
                    onToggleMask={toggleMask}
                  />
                )}
                {tab === "weird" && <WeirdView refreshSignal={refreshSignal} onChanged={triggerRefresh} />}
                {tab === "insights" && <InsightsBackupView refreshSignal={refreshSignal} onChanged={triggerRefresh} />}
                {tab === "guide" && <GuideFaqView onNavigate={setTab} />}
                {tab === "profile" && (
                  <ProfileView
                    refreshSignal={refreshSignal}
                    onChanged={triggerRefresh}
                    onOpenAuth={(mode) => {
                      setAuthModalMode(mode);
                      setAuthModalOpen(true);
                    }}
                  />
                )}
              </div>
            </main>
          </div>
        </div>
      </div>

      <AuthModal
        open={Boolean((authStatus?.lock_enabled && !authStatus.authenticated) || authModalOpen)}
        lockedGate={Boolean(authStatus?.lock_enabled && !authStatus.authenticated)}
        authStatus={authStatus}
        initialMode={authModalMode}
        onClose={() => setAuthModalOpen(false)}
        onAuthenticated={triggerRefresh}
      />
    </>
  );
}

export default App;
