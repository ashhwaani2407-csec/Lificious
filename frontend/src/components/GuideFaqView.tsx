import { useMemo, useState } from "react";
import {
  Activity,
  ArrowRight,
  BarChart3,
  BookOpen,
  CalendarDays,
  ChevronDown,
  ChevronRight,
  Gift,
  HelpCircle,
  LayoutDashboard,
  Search,
  Sparkles,
  TrendingUp,
  User,
  Wallet,
  Zap,
} from "lucide-react";

interface Props {
  onNavigate: (tab: string) => void;
}

const SECTIONS_GUIDE = [
  {
    tab: "dashboard",
    title: "Today",
    icon: LayoutDashboard,
    summary: "Daily command center showing Net Worth (Portfolio + Cash - Loans), Safe-to-Spend, Calorie Budget, Agenda, and 30d Consistency.",
  },
  {
    tab: "planner",
    title: "Planner & Calendar",
    icon: CalendarDays,
    summary: "Tasks with daily/weekly/monthly auto-recurrence, timed calendar events, color-coded holiday highlights, and clickable scheduled dates.",
  },
  {
    tab: "fitness",
    title: "Fitness",
    icon: Activity,
    summary: "Mifflin-St Jeor BMR/TDEE calorie & macro targets, meal & workout logs, 1-click meal presets, and live balance calculation.",
  },
  {
    tab: "expenses",
    title: "Expense & Loans",
    icon: Wallet,
    summary: "Custom categories & tags, Weekly/Monthly/Yearly charts, Top 3 spend drivers, MoM/Yearly comparisons, Safe-to-Spend velocity, and Loans.",
  },
  {
    tab: "investments",
    title: "Investments & Tax",
    icon: TrendingUp,
    summary: "FIFO lot ledger, live NSE/US pricing, FD compound calculator, Asset Allocation %, What-If Sell tax simulator, and Zero-Tax Rebalance.",
  },
  {
    tab: "wishlist",
    title: "Wishes & Stock Watchlists",
    icon: Gift,
    summary: "Separated Wishes (Purchases, Trips, Experiences with cooling-off & affordability) and Multi-Watchlist Stock Price Alerts (<= Below / >= Above).",
  },
  {
    tab: "weird",
    title: "Weird Section",
    icon: Sparkles,
    summary: "Schema-flexible custom trackers (mood, dreams, habits) with optional AES-256-GCM body encryption and searchable tags.",
  },
  {
    tab: "insights",
    title: "Insights & Vault",
    icon: BarChart3,
    summary: "Ask-Your-Data Copilot, Behavioral Anomaly & Subscription detector, Sunday Weekly Review, Correlations, and Encrypted Backups.",
  },
  {
    tab: "profile",
    title: "Profile & Login",
    icon: User,
    summary: "Account login/registration + optional app lock, avatar photo, BMI gauge, body/lifestyle goals, tax country, and bot secret.",
  },
];

const QUICK_COMMANDS = [
  { prefix: "t:", example: "t: Pay bills !high @today *monthly", desc: "Create a task with priority, date & repeat" },
  { prefix: "e:", example: "e: Dentist @today 16:30", desc: "Schedule a timed calendar event" },
  { prefix: "f:", example: "f: chicken bowl 620 kcal p42", desc: "Log food calories & macros" },
  { prefix: "wo:", example: "wo: 5k run 320 kcal 30m", desc: "Log workout burn & duration" },
  { prefix: "x:", example: "x: coffee 180 @Cafe #morning", desc: "Log an expense into a category + tags" },
  { prefix: "i:", example: "i: buy INFY 2@1100", desc: "Record an investment buy/sell/dividend" },
  { prefix: "wish:", example: "wish: Tokyo Trip 45000 @Trip !high", desc: "Add a purchase, trip, or experience goal" },
  { prefix: "stock:", example: "stock: INFY <1550 #moat", desc: "Add a stock to your Watchlist with a <= or >= price alert" },
  { prefix: "w:", example: "w: sharp focus 4/5 #deepwork", desc: "Save a Weird note with rating & tags" },
  { prefix: "?", example: "? dining weekends vs weekdays", desc: "Ask Copilot analytical questions over your data" },
];

const FAQS = [
  {
    cat: "Wealth & Tax",
    q: "How is Net Worth calculated on the Today page?",
    a: "Net Worth = (Portfolio Market Value + Cash Balance) - Outstanding Loans. Portfolio sums live NSE/market prices, manual NAV overrides, and accrued FD formula values; Cash comes from Monthly Targets & Cash; Loans sums every active loan's balance.",
  },
  {
    cat: "Wealth & Tax",
    q: "How does the What-If Sell Tax Simulator work?",
    a: "It walks your open FIFO buy lots chronologically up to your chosen sell date, checks holding days against your country's LTCG threshold (e.g. 366 days for Indian equity) and remaining annual LTCG exemption, and shows exact STCG/LTCG tax today vs. holding until LTCG unlocks.",
  },
  {
    cat: "Wealth & Tax",
    q: "How does the FD Compound Interest formula calculate returns?",
    a: "It uses A = P * (1 + r/n)^(n*t), where n = 4 for Quarterly compounding and n = 1 for Annually. For open FD holdings, market value updates automatically to today's accrued value from your deposit date, alongside maturity date and maturity total.",
  },
  {
    cat: "Wealth & Tax",
    q: "Why do Indian stocks need live refresh while Mutual Funds ask for price?",
    a: "NSE/BSE tickers (e.g., INFY -> INFY.NS, HDFCBANK -> HDFCBANK.NS) resolve automatically via Yahoo Finance in INR. Mutual funds, physical commodities, and unconfigured assets don't share universal ticker symbols, so the app prompts you to enter their current NAV/value inline.",
  },
  {
    cat: "Expenses",
    q: "How is 'Safe-to-Spend Today' calculated?",
    a: "Safe-to-Spend starts with your Monthly Spend Limit, subtracts everything spent so far this month and any upcoming Loan EMIs due before month-end, and divides across remaining days—weighted by your trailing 60-day weekend vs. weekday spending ratio.",
  },
  {
    cat: "Expenses",
    q: "How do Spend Anomalies and Subscription Audits work?",
    a: "The anomaly engine compares your last 30 days per category against your prior 60-day monthly baseline (with weekly Z-scores), detects repeating identical charges across 2+ months as subscriptions, and flags weekend or Weird-tag spend spikes.",
  },
  {
    cat: "Planner & Fitness",
    q: "How does Rolling 30-Day Consistency % avoid brittle streaks?",
    a: "Instead of resetting to zero over one missed day, Rolling Consistency scores the percentage of active logged days where you stayed within calorie tolerance and completed your daily task threshold.",
  },
  {
    cat: "Privacy & Security",
    q: "What does 'Encrypt' on the Weird page do, and how does Login Lock work?",
    a: "Checking Encrypt on a Weird entry encrypts its body JSON with AES-256-GCM before storing it in SQLite (decrypted automatically when you view it), while title, date, and tags stay searchable. In Profile -> Account & Login, you can create credentials and toggle Lock: ON to require a Bearer session login across the app.",
  },
];

const FAQ_CATS = ["All", "Wealth & Tax", "Expenses", "Planner & Fitness", "Privacy & Security"];

export function GuideFaqView({ onNavigate }: Props) {
  const [faqQuery, setFaqQuery] = useState("");
  const [faqCat, setFaqCat] = useState("All");
  const [openIdx, setOpenIdx] = useState<number | null>(0);

  const filteredFaqs = useMemo(() => {
    const needle = faqQuery.trim().toLowerCase();
    return FAQS.filter((item) => {
      if (faqCat !== "All" && item.cat !== faqCat) return false;
      if (!needle) return true;
      return item.q.toLowerCase().includes(needle) || item.a.toLowerCase().includes(needle);
    });
  }, [faqQuery, faqCat]);

  return (
    <>
      <div className="card card-hero">
        <div className="card-header" style={{ marginBottom: 6 }}>
          <h2><BookOpen size={18} color="var(--accent)" /> LifeOS Navigation Guide &amp; FAQs</h2>
          <span className="badge accent">8 Modules · Ctrl+K Copilot</span>
        </div>
        <div className="kpi-sub">
          Jump straight into any module below, test Quick Capture / Ask Copilot commands from the left rail, or browse FAQs.
        </div>
      </div>

      {/* Interactive App Navigation Tour */}
      <div className="grid-4">
        {SECTIONS_GUIDE.map((sec) => {
          const Icon = sec.icon;
          return (
            <div
              key={sec.tab}
              className="card card-hover"
              style={{ display: "flex", flexDirection: "column", justifyContent: "space-between", gap: 10 }}
            >
              <div>
                <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 6 }}>
                  <Icon size={16} color="var(--accent)" />
                  <strong>{sec.title}</strong>
                </div>
                <div className="kpi-sub">{sec.summary}</div>
              </div>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                style={{ width: "fit-content" }}
                onClick={() => onNavigate(sec.tab)}
              >
                Open {sec.title} <ArrowRight size={13} />
              </button>
            </div>
          );
        })}
      </div>

      {/* Quick Capture & Ask Copilot Reference */}
      <div className="card">
        <div className="card-header">
          <h3><Zap size={16} color="var(--amber)" /> Quick Capture &amp; Copilot Syntax</h3>
        </div>
        <div className="grid-2">
          {QUICK_COMMANDS.map((cmd) => (
            <div key={cmd.prefix} className="list-item">
              <div>
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <span className="badge accent mono">{cmd.prefix}</span>
                  <strong className="mono" style={{ fontSize: "0.82rem" }}>{cmd.example}</strong>
                </div>
                <div className="kpi-sub" style={{ marginTop: 3 }}>{cmd.desc}</div>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Searchable FAQs Accordion */}
      <div className="card">
        <div className="card-header">
          <h3><HelpCircle size={16} color="var(--cyan)" /> Frequently Asked Questions</h3>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
            <div className="field" style={{ width: 200 }}>
              <input
                value={faqQuery}
                onChange={(e) => setFaqQuery(e.target.value)}
                placeholder="Search FAQs..."
              />
            </div>
          </div>
        </div>

        <div className="form-row" style={{ marginBottom: 14 }}>
          {FAQ_CATS.map((c) => (
            <button
              key={c}
              type="button"
              className={faqCat === c ? "btn btn-sm" : "hint-chip"}
              onClick={() => setFaqCat(c)}
            >
              {c}
            </button>
          ))}
        </div>

        <div className="list">
          {filteredFaqs.length === 0 ? (
            <div className="kpi-sub"><Search size={12} /> No matching FAQs found.</div>
          ) : (
            filteredFaqs.map((item, idx) => {
              const isOpen = openIdx === idx;
              return (
                <div key={item.q} className="list-item" style={{ flexDirection: "column", alignItems: "stretch" }}>
                  <div
                    style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, cursor: "pointer" }}
                    onClick={() => setOpenIdx(isOpen ? null : idx)}
                  >
                    <span style={{ display: "inline-flex", alignItems: "center", gap: 8, fontWeight: 700 }}>
                      <span className="badge">{item.cat}</span>
                      {item.q}
                    </span>
                    {isOpen ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
                  </div>
                  {isOpen && (
                    <div className="kpi-sub" style={{ paddingTop: 6, borderTop: "1px solid var(--border)" }}>
                      {item.a}
                    </div>
                  )}
                </div>
              );
            })
          )}
        </div>
      </div>
    </>
  );
}
