import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  ArrowDownRight,
  ArrowUpRight,
  BarChart3,
  Check,
  ChevronDown,
  ChevronRight,
  CreditCard,
  Eye,
  EyeOff,
  Flame,
  FolderOpen,
  Landmark,
  PieChart,
  Plus,
  RotateCcw,
  Save,
  Target,
  Trash2,
  TrendingUp,
  Wallet,
  Zap,
} from "lucide-react";
import { api } from "../api/client";
import type { ExpenseCategory, ExpenseSummary, LoanItem } from "../types";
import { getLocalTodayIso } from "../utils/date";
import { DonutAllocationChart, RadialGaugeRing, SpendBarChart } from "./Infographics";

interface Props {
  refreshSignal: number;
  onChanged: () => void;
  masked: boolean;
  onToggleMask: () => void;
  localToday?: string;
}

export function ExpenseView({ refreshSignal, onChanged, masked, onToggleMask, localToday }: Props) {
  const today = localToday || getLocalTodayIso();
  const [timeframe, setTimeframe] = useState<"weekly" | "monthly" | "yearly">("monthly");
  const [anchorDate, setAnchorDate] = useState(today);
  const [summary, setSummary] = useState<ExpenseSummary | null>(null);
  const [categories, setCategories] = useState<ExpenseCategory[]>([]);
  const [loans, setLoans] = useState<LoanItem[]>([]);
  const [statusMsg, setStatusMsg] = useState("");

  // Expense form
  const [amount, setAmount] = useState("");
  const [categoryInput, setCategoryInput] = useState("");
  const [spendDate, setSpendDate] = useState(today);
  const prevTodayRef = useRef(today);

  useEffect(() => {
    if (prevTodayRef.current !== today) {
      prevTodayRef.current = today;
      setAnchorDate(today);
      setSpendDate(today);
    }
  }, [today]);
  const [tagsText, setTagsText] = useState("");
  const [notes, setNotes] = useState("");

  // Category creator + collapsible menu
  const [newCatName, setNewCatName] = useState("");
  const [newCatColor, setNewCatColor] = useState("#6366f1");
  const [catMenuOpen, setCatMenuOpen] = useState(false);

  // Filter
  const [filterCat, setFilterCat] = useState("");
  const [filterTag, setFilterTag] = useState("");

  // Collapsible sub-sections (closed by default)
  const [targetsOpen, setTargetsOpen] = useState(false);
  const [loansOpen, setLoansOpen] = useState(false);

  // Targets & cash form
  const [income, setIncome] = useState("0");
  const [cash, setCash] = useState("0");
  const [limitVal, setLimitVal] = useState("0");
  const [savingsVal, setSavingsVal] = useState("0");
  const [investVal, setInvestVal] = useState("0");

  // Loan form
  const [loanName, setLoanName] = useState("");
  const [lender, setLender] = useState("");
  const [loanPrincipal, setLoanPrincipal] = useState("");
  const [loanOutstanding, setLoanOutstanding] = useState("");
  const [loanRate, setLoanRate] = useState("");
  const [loanEmi, setLoanEmi] = useState("");
  const [loanDue, setLoanDue] = useState("");
  const [loanDrafts, setLoanDrafts] = useState<Record<string, string>>({});

  const mStr = (val: string | number) => (masked ? "******" : typeof val === "number" ? val.toLocaleString() : val);

  async function load() {
    const [sum, cats, loanList] = await Promise.all([
      api.getExpenseSummary(timeframe, anchorDate),
      api.listExpenseCategories(),
      api.listLoans(),
    ]);
    setSummary(sum);
    setCategories(cats);
    setLoans(loanList);

    setIncome(String(sum.targets.monthly_income));
    setCash(String(sum.targets.cash_balance));
    setLimitVal(String(sum.targets.expense_limit));
    setSavingsVal(String(sum.targets.savings_target));
    setInvestVal(String(sum.targets.investment_target));

    if (cats.length > 0 && (!categoryInput || !cats.some((c) => c.name === categoryInput))) {
      setCategoryInput(cats[0].name);
    }
    const drafts: Record<string, string> = {};
    loanList.forEach((l) => {
      drafts[l.id] = String(l.outstanding_amount);
    });
    setLoanDrafts(drafts);
  }

  useEffect(() => {
    void load();
  }, [timeframe, anchorDate, refreshSignal]);

  async function handleAddCategory(e: FormEvent) {
    e.preventDefault();
    if (!newCatName.trim()) return;
    const created = await api.createExpenseCategory(newCatName.trim(), newCatColor);
    setNewCatName("");
    setCategoryInput(created.name);
    setStatusMsg(`Category "${created.name}" created.`);
    await load();
  }

  async function handleAddExpense(e: FormEvent) {
    e.preventDefault();
    if (!amount || !categoryInput.trim()) return;
    const tags = tagsText
      .split(",")
      .map((t) => t.trim().replace(/^#/, ""))
      .filter(Boolean);
    await api.createExpense({
      spend_date: spendDate,
      amount: Number(amount),
      category: categoryInput.trim(),
      tags,
      notes: notes.trim(),
    });
    setAmount("");
    setTagsText("");
    setNotes("");
    setStatusMsg("Expense logged.");
    await load();
    onChanged();
  }

  async function handleSaveTargets(e: FormEvent) {
    e.preventDefault();
    await api.updateProfile({
      monthly_income: Number(income || 0),
      cash_balance: Number(cash || 0),
      expense_limit: Number(limitVal || 0),
      savings_target: Number(savingsVal || 0),
      investment_target: Number(investVal || 0),
    });
    setStatusMsg("Targets & cash updated.");
    await load();
    onChanged();
  }

  async function handleAddLoan(e: FormEvent) {
    e.preventDefault();
    if (!loanName.trim() || !loanOutstanding) return;
    await api.createLoan({
      name: loanName.trim(),
      lender: lender.trim(),
      principal_amount: Number(loanPrincipal || loanOutstanding),
      outstanding_amount: Number(loanOutstanding),
      interest_rate: Number(loanRate || 0),
      emi_amount: Number(loanEmi || 0),
      due_date: loanDue || null,
    });
    setLoanName("");
    setLender("");
    setLoanPrincipal("");
    setLoanOutstanding("");
    setLoanRate("");
    setLoanEmi("");
    setLoanDue("");
    setStatusMsg("Loan added.");
    await load();
    onChanged();
  }

  async function handleUpdateLoanBalance(loanId: string) {
    const val = Number(loanDrafts[loanId]);
    if (Number.isNaN(val) || val < 0) return;
    await api.updateLoan(loanId, { outstanding_amount: val });
    setStatusMsg("Loan balance updated.");
    await load();
    onChanged();
  }

  if (!summary) return <div className="card">Loading expenses...</div>;

  const { targets } = summary;
  const filteredExpenses = summary.expenses.filter((ex) => {
    if (filterCat && ex.category.toLowerCase() !== filterCat.toLowerCase()) return false;
    if (filterTag && !ex.tags.some((t) => t.toLowerCase() === filterTag.toLowerCase())) return false;
    return true;
  });

  const userUsedTags = Array.from(new Set(summary.by_tag.map((t) => t.tag)));

  return (
    <>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10 }}>
        <div className="form-row">
          <div className="header-nav">
            {(["weekly", "monthly", "yearly"] as const).map((tf) => (
              <button
                key={tf}
                type="button"
                className={`nav-btn ${timeframe === tf ? "active" : ""}`}
                onClick={() => setTimeframe(tf)}
              >
                {tf.charAt(0).toUpperCase() + tf.slice(1)}
              </button>
            ))}
          </div>
          <div className="field" style={{ width: 145 }}>
            <input type="date" value={anchorDate} onChange={(e) => setAnchorDate(e.target.value)} />
          </div>
          <span className="kpi-sub mono">{summary.period_start} → {summary.period_end}</span>
        </div>

        <div className="form-row">
          {statusMsg && <span className="toast">{statusMsg}</span>}
          <button type="button" className="pill-btn" onClick={onToggleMask}>
            {masked ? <Eye size={14} /> : <EyeOff size={14} />}
            {masked ? "Show" : "Mask (*)"}
          </button>
        </div>
      </div>

      {/* KPI & Targets Strip */}
      <div className="grid-4">
        <div className="card card-hover card-hero">
          <div className="kpi-label">Total Spent ({timeframe})</div>
          <div className="kpi-val">{mStr(summary.total_spent)}</div>
          <div className="kpi-sub">
            {summary.expense_count} txns · Avg {mStr(summary.avg_per_day)}/day
          </div>
        </div>

        <div className="card card-hover" style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10 }}>
          <div>
            <div className="kpi-label">Spend Limit</div>
            <div className="kpi-val" style={{ color: targets.limit_used_pct > 100 ? "var(--red-text)" : undefined }}>
              {targets.period_limit > 0 ? mStr(targets.period_limit) : "Not set"}
            </div>
            <div className="kpi-sub">
              {targets.period_limit > 0 ? `Left ${mStr(targets.limit_remaining)}` : "Click Targets below"}
            </div>
          </div>
          <RadialGaugeRing
            percent={targets.limit_used_pct}
            size={76}
            strokeWidth={7}
            valueText={`${Math.round(targets.limit_used_pct)}%`}
            subLabel="Used"
            colorStart={targets.limit_used_pct > 90 ? "var(--red)" : "var(--cyan)"}
            colorEnd={targets.limit_used_pct > 90 ? "var(--amber)" : "var(--accent)"}
          />
        </div>

        <div className="card card-hover" style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10 }}>
          <div>
            <div className="kpi-label">Invest Target</div>
            <div className="kpi-val">{mStr(targets.period_invested)}</div>
            <div className="kpi-sub">Goal {mStr(targets.period_investment_target)}</div>
          </div>
          <RadialGaugeRing
            percent={targets.investment_progress_pct}
            size={76}
            strokeWidth={7}
            valueText={`${Math.round(targets.investment_progress_pct)}%`}
            subLabel="Invest"
            colorStart="var(--accent)"
            colorEnd="var(--green)"
          />
        </div>

        <div className="card card-hover">
          <div className="kpi-label">Savings &amp; Loans</div>
          <div className="kpi-val" style={{ color: targets.total_loans_outstanding > 0 ? "var(--amber-text)" : "var(--green-text)" }}>
            {targets.monthly_income > 0 ? mStr(targets.estimated_savings) : mStr(targets.total_loans_outstanding)}
          </div>
          <div className="kpi-sub">
            {targets.monthly_income > 0
              ? `Goal ${mStr(targets.period_savings_target)} · Loans -${mStr(targets.total_loans_outstanding)}`
              : `Loans: ${mStr(targets.total_loans_outstanding)}`}
          </div>
        </div>
      </div>

      {/* Safe-to-Spend Velocity Bar */}
      {summary.velocity && (
        <div className="card">
          <div className="card-header" style={{ marginBottom: 10 }}>
            <h3><Zap size={16} color="var(--cyan)" /> Safe-to-Spend Velocity</h3>
            <span
              className={`badge ${
                summary.velocity.pace_status === "over_budget"
                  ? "red"
                  : summary.velocity.pace_status === "caution"
                    ? "amber"
                    : summary.velocity.pace_status === "on_track"
                      ? "green"
                      : ""
              }`}
            >
              {summary.velocity.pace_status.replace("_", " ")}
            </span>
          </div>
          {!summary.velocity.configured ? (
            <div className="kpi-sub">
              Set a monthly Spend Limit (or Income + Savings/Invest targets) in Monthly Targets below to unlock daily Safe-to-Spend velocity.
            </div>
          ) : (
            <div className="grid-4">
              <div>
                <div className="kpi-label">Safe Today ({summary.velocity.is_weekend_today ? "Weekend" : "Weekday"})</div>
                <div className="kpi-val" style={{ fontSize: "1.4rem", color: "var(--cyan-text)" }}>
                  {mStr(summary.velocity.safe_today)}
                </div>
                <div className="kpi-sub">Weekend weight: ×{summary.velocity.weekend_weight}</div>
              </div>
              <div>
                <div className="kpi-label">Remaining Headroom</div>
                <div className="kpi-val" style={{ fontSize: "1.4rem" }}>{mStr(summary.velocity.headroom)}</div>
                <div className="kpi-sub">{summary.velocity.days_remaining} days left in month</div>
              </div>
              <div>
                <div className="kpi-label">EMIs Reserved</div>
                <div className="kpi-val" style={{ fontSize: "1.4rem" }}>{mStr(summary.velocity.upcoming_emis)}</div>
                <div className="kpi-sub">{summary.velocity.upcoming_emi_items.length} upcoming EMI(s)</div>
              </div>
              <div>
                <div className="kpi-label">Base Flat Daily</div>
                <div className="kpi-val" style={{ fontSize: "1.4rem" }}>{mStr(summary.velocity.base_daily_safe)}</div>
                <div className="kpi-sub">
                  Hist avg: WD {mStr(summary.velocity.avg_weekday_hist)} · WE {mStr(summary.velocity.avg_weekend_hist)}
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Category Donut & Timeframe Trend Bar Infographics */}
      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <h3><PieChart size={16} color="var(--accent)" /> Spend by Category</h3>
            <span className="kpi-sub">{summary.by_category.length} categories</span>
          </div>
          {summary.by_category.length === 0 ? (
            <div className="kpi-sub">Log expenses in this {timeframe} window to see category breakdown.</div>
          ) : (
            <DonutAllocationChart
              centerLabel={timeframe}
              centerValue={mStr(summary.total_spent)}
              slices={summary.by_category.map((c) => ({
                key: c.category,
                label: c.category,
                pct: c.share_pct,
                valueText: mStr(c.total_amount),
                color: c.color,
              }))}
            />
          )}
        </div>

        <div className="card">
          <div className="card-header">
            <h3><BarChart3 size={16} color="var(--cyan)" /> {timeframe.charAt(0).toUpperCase() + timeframe.slice(1)} Trend</h3>
            <span className="badge cyan">{summary.trend_series.length} buckets</span>
          </div>
          <SpendBarChart bars={summary.trend_series} masked={masked} />

          {summary.by_tag.length > 0 && (
            <div style={{ marginTop: 14, paddingTop: 10, borderTop: "1px solid var(--border)" }}>
              <div className="field-label" style={{ marginBottom: 6 }}>Tags</div>
              <div className="form-row">
                {summary.by_tag.map((t) => (
                  <button
                    key={t.tag}
                    type="button"
                    className="hint-chip"
                    onClick={() => setFilterTag((prev) => (prev === t.tag ? "" : t.tag))}
                  >
                    #{t.tag} · {mStr(t.total_amount)}
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Top 3 Spend Drivers + Previous Month & Yearly Comparison */}
      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <h3><Flame size={16} color="var(--amber)" /> Top Spend Drivers (Top 3)</h3>
            <span className="badge amber">{timeframe}</span>
          </div>

          {summary.top_categories.length === 0 ? (
            <div className="kpi-sub">Log expenses to identify your top spend drivers.</div>
          ) : (
            <div className="list" style={{ marginBottom: 14 }}>
              <div className="field-label">Top Categories</div>
              {summary.top_categories.map((tc, idx) => (
                <div key={tc.category} className="list-item" style={{ flexDirection: "column", alignItems: "stretch", gap: 6 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                    <span style={{ display: "inline-flex", alignItems: "center", gap: 8, fontWeight: 700 }}>
                      <span className="badge accent">#{idx + 1}</span>
                      <span className="dot" style={{ background: tc.color }} />
                      {tc.category}
                    </span>
                    <div className="form-row">
                      <strong className="mono">{mStr(tc.total_amount)}</strong>
                      <span className="badge">{tc.share_pct}%</span>
                    </div>
                  </div>
                  <div className="progress-track">
                    <div className="progress-fill" style={{ width: `${tc.share_pct}%`, background: tc.color }} />
                  </div>
                  <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 8 }} className="kpi-sub mono">
                    <span>
                      Prev Month: {mStr(tc.prev_month_amount)}
                      {tc.mom_pct !== null && (
                        <span style={{ color: tc.mom_delta > 0 ? "var(--red-text)" : "var(--green-text)", marginLeft: 5 }}>
                          ({tc.mom_delta > 0 ? `+${tc.mom_pct}%` : `${tc.mom_pct}%`})
                        </span>
                      )}
                    </span>
                    <span>Year Total: {mStr(tc.yearly_amount)}</span>
                  </div>
                </div>
              ))}
            </div>
          )}

          {summary.top_expenses.length > 0 && (
            <div className="list">
              <div className="field-label">Largest Single Spends</div>
              {summary.top_expenses.map((ex, idx) => (
                <div key={ex.id} className="list-item" style={{ padding: "7px 10px" }}>
                  <span>
                    <span className="badge">#{idx + 1}</span> <strong>{ex.category}</strong>
                    {ex.notes ? ` · ${ex.notes}` : ""} <span className="mono kpi-sub">({ex.spend_date})</span>
                  </span>
                  <strong className="mono">{mStr(ex.amount)}</strong>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="card">
          <div className="card-header">
            <h3><TrendingUp size={16} color="var(--cyan)" /> Previous Month &amp; Yearly Comparison</h3>
          </div>
          {(() => {
            const c = summary.comparisons;
            const maxMonth = Math.max(1, c.current_month_total, c.previous_month_total);
            const maxYear = Math.max(1, c.current_year_total, c.previous_year_total);
            return (
              <div className="list">
                <div className="list-item" style={{ flexDirection: "column", alignItems: "stretch", gap: 8 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <strong>Month-over-Month ({c.current_month_label} vs {c.previous_month_label})</strong>
                    {c.mom_delta_pct !== null ? (
                      <span className={`badge ${c.mom_delta > 0 ? "red" : "green"}`}>
                        {c.mom_delta > 0 ? <ArrowUpRight size={12} /> : <ArrowDownRight size={12} />}
                        {c.mom_delta > 0 ? `+${c.mom_delta_pct}%` : `${c.mom_delta_pct}%`}
                      </span>
                    ) : (
                      <span className="badge">No prior month</span>
                    )}
                  </div>
                  <div className="kpi-sub mono" style={{ display: "flex", justifyContent: "space-between" }}>
                    <span>{c.current_month_label}: {mStr(c.current_month_total)}</span>
                    <span>{c.previous_month_label}: {mStr(c.previous_month_total)}</span>
                  </div>
                  <div className="progress-track">
                    <div className="progress-fill" style={{ width: `${Math.round((c.current_month_total / maxMonth) * 100)}%` }} />
                  </div>
                  <div className="progress-track">
                    <div className="progress-fill" style={{ width: `${Math.round((c.previous_month_total / maxMonth) * 100)}%`, background: "var(--muted)" }} />
                  </div>
                </div>

                <div className="list-item" style={{ flexDirection: "column", alignItems: "stretch", gap: 8 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <strong>Year-over-Year ({c.current_year} vs {c.previous_year})</strong>
                    {c.yoy_delta_pct !== null ? (
                      <span className={`badge ${c.yoy_delta > 0 ? "red" : "green"}`}>
                        {c.yoy_delta > 0 ? <ArrowUpRight size={12} /> : <ArrowDownRight size={12} />}
                        {c.yoy_delta > 0 ? `+${c.yoy_delta_pct}%` : `${c.yoy_delta_pct}%`}
                      </span>
                    ) : (
                      <span className="badge">No {c.previous_year} data</span>
                    )}
                  </div>
                  <div className="kpi-sub mono" style={{ display: "flex", justifyContent: "space-between" }}>
                    <span>{c.current_year}: {mStr(c.current_year_total)}</span>
                    <span>{c.previous_year}: {mStr(c.previous_year_total)}</span>
                  </div>
                  <div className="progress-track">
                    <div className="progress-fill" style={{ width: `${Math.round((c.current_year_total / maxYear) * 100)}%`, background: "var(--cyan)" }} />
                  </div>
                  <div className="progress-track">
                    <div className="progress-fill" style={{ width: `${Math.round((c.previous_year_total / maxYear) * 100)}%`, background: "var(--muted)" }} />
                  </div>
                </div>

                <div className="list-item">
                  <div>
                    <strong>{c.current_month_label} vs {c.current_year} Monthly Avg</strong>
                    <div className="mono kpi-sub">Yearly Monthly Avg: {mStr(c.year_monthly_avg)}</div>
                  </div>
                  {c.month_vs_year_avg_pct !== null ? (
                    <span className={`badge ${c.month_vs_year_avg_delta > 0 ? "amber" : "green"}`}>
                      {c.month_vs_year_avg_delta > 0 ? `+${c.month_vs_year_avg_pct}%` : `${c.month_vs_year_avg_pct}%`}
                    </span>
                  ) : (
                    <span className="badge">--</span>
                  )}
                </div>
              </div>
            );
          })()}
        </div>
      </div>

      {/* Log Expense + Categories on left, Spends Feed on right */}
      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <h3><Wallet size={16} color="var(--accent)" /> Log Expense</h3>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() => {
                setAmount("");
                setTagsText("");
                setNotes("");
                setSpendDate(today);
              }}
            >
              <RotateCcw size={13} /> Reset
            </button>
          </div>
          <form onSubmit={handleAddExpense} className="list">
            <div className="field-grid">
              <div className="field">
                <label className="field-label">Amount</label>
                <input type="number" step="any" value={amount} onChange={(e) => setAmount(e.target.value)} placeholder="250" />
              </div>
              <div className="field">
                <label className="field-label">Category</label>
                <select value={categoryInput} onChange={(e) => setCategoryInput(e.target.value)}>
                  {categories.length === 0 ? (
                    <option value="">Create category below</option>
                  ) : (
                    categories.map((c) => (
                      <option key={c.id} value={c.name}>{c.name}</option>
                    ))
                  )}
                </select>
              </div>
              <div className="field">
                <label className="field-label">Date</label>
                <input type="date" value={spendDate} onChange={(e) => setSpendDate(e.target.value)} />
              </div>
            </div>

            <div className="field-grid">
              <div className="field">
                <label className="field-label">Tags</label>
                <input
                  value={tagsText}
                  onChange={(e) => setTagsText(e.target.value)}
                  placeholder="Custom tags (comma-sep)"
                />
              </div>
              <div className="field">
                <label className="field-label">Notes</label>
                <input value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Memo" />
              </div>
              <div className="field">
                <label className="field-label">&nbsp;</label>
                <button className="btn btn-sm" type="submit" disabled={categories.length === 0}>
                  <Plus size={14} /> Add
                </button>
              </div>
            </div>

            {userUsedTags.length > 0 && (
              <div className="form-row">
                <span className="kpi-sub">Quick tag:</span>
                {userUsedTags.slice(0, 8).map((tag) => (
                  <button
                    key={tag}
                    type="button"
                    className="hint-chip"
                    onClick={() =>
                      setTagsText((prev) =>
                        prev
                          .split(",")
                          .map((x) => x.trim())
                          .filter(Boolean)
                          .includes(tag)
                          ? prev
                          : prev.trim()
                            ? `${prev.trim()}, ${tag}`
                            : tag
                      )
                    }
                  >
                    +{tag}
                  </button>
                ))}
              </div>
            )}
          </form>

          {/* Categories Creator (Category + Color + Create on ONE line) + In-Flow Menu */}
          <div style={{ marginTop: 20, paddingTop: 14, borderTop: "1px solid var(--border)" }}>
            <div className="card-header" style={{ marginBottom: 10 }}>
              <h3>Categories</h3>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => setCatMenuOpen((o) => !o)}
              >
                <FolderOpen size={13} /> Categories ({categories.length})
                {catMenuOpen ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
              </button>
            </div>

            {catMenuOpen && (
              <div className="cat-menu-panel">
                <div className="field-label" style={{ marginBottom: 8 }}>Created Categories</div>
                {categories.length === 0 ? (
                  <div className="kpi-sub">None created yet.</div>
                ) : (
                  <div className="list" style={{ gap: 6, maxHeight: 190, overflowY: "auto" }}>
                    {categories.map((c) => (
                      <div key={c.id} className="list-item" style={{ padding: "6px 10px" }}>
                        <span
                          style={{ display: "inline-flex", alignItems: "center", gap: 7, cursor: "pointer", fontSize: "0.84rem" }}
                          onClick={() => {
                            setCategoryInput(c.name);
                            setCatMenuOpen(false);
                          }}
                        >
                          <span className="dot" style={{ background: c.color }} />
                          {c.name}
                        </span>
                        <button
                          type="button"
                          className="btn-icon"
                          style={{ width: 22, height: 22 }}
                          onClick={() => api.deleteExpenseCategory(c.id).then(() => { void load(); })}
                          title="Delete category"
                        >
                          ×
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            <form
              onSubmit={handleAddCategory}
              style={{ display: "grid", gridTemplateColumns: "1fr 64px auto", gap: 10, alignItems: "end" }}
            >
              <div className="field">
                <label className="field-label">Category</label>
                <input value={newCatName} onChange={(e) => setNewCatName(e.target.value)} placeholder="New category..." />
              </div>
              <div className="field">
                <label className="field-label">Color</label>
                <input type="color" value={newCatColor} onChange={(e) => setNewCatColor(e.target.value)} style={{ height: 36, padding: 3 }} />
              </div>
              <button className="btn btn-ghost btn-sm" type="submit" style={{ height: 36 }}>
                <Plus size={14} /> Create
              </button>
            </form>
          </div>
        </div>

        {/* Spends Feed with cleanly aligned header filters */}
        <div className="card">
          <div className="card-header" style={{ alignItems: "flex-end" }}>
            <h3 style={{ alignSelf: "center" }}>Spends ({filteredExpenses.length})</h3>
            <div style={{ display: "grid", gridTemplateColumns: "130px 130px", gap: 8, alignItems: "end" }}>
              <div className="field">
                <label className="field-label">Category</label>
                <select value={filterCat} onChange={(e) => setFilterCat(e.target.value)}>
                  <option value="">All</option>
                  {categories.map((c) => (
                    <option key={c.id} value={c.name}>{c.name}</option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label className="field-label">Tag</label>
                <input value={filterTag} onChange={(e) => setFilterTag(e.target.value)} placeholder="Filter tag" />
              </div>
            </div>
          </div>

          <div className="list" style={{ maxHeight: 380, overflowY: "auto" }}>
            {filteredExpenses.length === 0 ? (
              <div className="kpi-sub">No expenses recorded in this period.</div>
            ) : (
              filteredExpenses.map((ex) => (
                <div key={ex.id} className="list-item">
                  <div>
                    <div>
                      <strong className="mono">{mStr(ex.amount)}</strong> ·{" "}
                      <span className="badge accent">{ex.category}</span>{" "}
                      <span className="mono kpi-sub">{ex.spend_date}</span>
                    </div>
                    {(ex.notes || ex.tags.length > 0) && (
                      <div className="form-row" style={{ marginTop: 4 }}>
                        {ex.notes && <span className="kpi-sub">{ex.notes}</span>}
                        {ex.tags.map((t) => (
                          <span key={t} className="badge">#{t}</span>
                        ))}
                      </div>
                    )}
                  </div>
                  <button
                    className="btn btn-danger btn-sm"
                    onClick={() => api.deleteExpense(ex.id).then(() => { void load(); onChanged(); })}
                  >
                    <Trash2 size={13} />
                  </button>
                </div>
              ))
            )}
          </div>
        </div>
      </div>

      {/* Collapsible Monthly Targets & Outstanding Loans (closed by default, click symbol/header to open) */}
      <div className="grid-2" style={{ alignItems: "start" }}>
        <div className="card">
          <div
            className="card-header"
            style={{ marginBottom: targetsOpen ? 14 : 0, cursor: "pointer" }}
            onClick={() => setTargetsOpen((o) => !o)}
          >
            <h3>
              <Target size={16} color="var(--green)" /> Monthly Targets &amp; Cash
            </h3>
            <div className="form-row">
              <span className="badge">
                Limit {mStr(targets.expense_limit)} · Cash {mStr(targets.cash_balance)}
              </span>
              <span className="btn-icon" aria-label="Toggle targets">
                {targetsOpen ? <ChevronDown size={15} /> : <Plus size={15} />}
              </span>
            </div>
          </div>

          {targetsOpen && (
            <form onSubmit={handleSaveTargets} className="list page-enter">
              <div className="field-grid">
                <div className="field">
                  <label className="field-label">Income</label>
                  <input type="number" step="any" value={income} onChange={(e) => setIncome(e.target.value)} />
                </div>
                <div className="field">
                  <label className="field-label">Cash</label>
                  <input type="number" step="any" value={cash} onChange={(e) => setCash(e.target.value)} />
                </div>
                <div className="field">
                  <label className="field-label">Limit</label>
                  <input type="number" step="any" value={limitVal} onChange={(e) => setLimitVal(e.target.value)} />
                </div>
              </div>
              <div className="field-grid">
                <div className="field">
                  <label className="field-label">Savings</label>
                  <input type="number" step="any" value={savingsVal} onChange={(e) => setSavingsVal(e.target.value)} />
                </div>
                <div className="field">
                  <label className="field-label">Invest</label>
                  <input type="number" step="any" value={investVal} onChange={(e) => setInvestVal(e.target.value)} />
                </div>
                <div className="field">
                  <label className="field-label">&nbsp;</label>
                  <button className="btn btn-sm" type="submit"><Save size={14} /> Save</button>
                </div>
              </div>
              <div className="kpi-sub">
                Cash balance &amp; loans feed into your <strong>Net Worth</strong> on the Today page.
              </div>
            </form>
          )}
        </div>

        <div className="card">
          <div
            className="card-header"
            style={{ marginBottom: loansOpen ? 14 : 0, cursor: "pointer" }}
            onClick={() => setLoansOpen((o) => !o)}
          >
            <h3>
              <Landmark size={16} color="var(--red)" /> Outstanding Loans
            </h3>
            <div className="form-row">
              <span className="badge red">Total: {mStr(targets.total_loans_outstanding)}</span>
              <span className="btn-icon" aria-label="Toggle loans">
                {loansOpen ? <ChevronDown size={15} /> : <Plus size={15} />}
              </span>
            </div>
          </div>

          {loansOpen && (
            <div className="page-enter">
              <form onSubmit={handleAddLoan} className="list" style={{ marginBottom: 14 }}>
                <div className="field-grid">
                  <div className="field">
                    <label className="field-label">Loan</label>
                    <input value={loanName} onChange={(e) => setLoanName(e.target.value)} placeholder="Home Loan" />
                  </div>
                  <div className="field">
                    <label className="field-label">Lender</label>
                    <input value={lender} onChange={(e) => setLender(e.target.value)} placeholder="HDFC" />
                  </div>
                  <div className="field">
                    <label className="field-label">Balance</label>
                    <input type="number" step="any" value={loanOutstanding} onChange={(e) => setLoanOutstanding(e.target.value)} placeholder="250000" />
                  </div>
                  <div className="field">
                    <label className="field-label">Principal</label>
                    <input type="number" step="any" value={loanPrincipal} onChange={(e) => setLoanPrincipal(e.target.value)} placeholder="Opt" />
                  </div>
                </div>
                <div className="field-grid">
                  <div className="field">
                    <label className="field-label">Rate %</label>
                    <input type="number" step="0.01" value={loanRate} onChange={(e) => setLoanRate(e.target.value)} placeholder="8.5" />
                  </div>
                  <div className="field">
                    <label className="field-label">EMI</label>
                    <input type="number" step="any" value={loanEmi} onChange={(e) => setLoanEmi(e.target.value)} placeholder="0" />
                  </div>
                  <div className="field">
                    <label className="field-label">Due</label>
                    <input type="date" value={loanDue} onChange={(e) => setLoanDue(e.target.value)} />
                  </div>
                  <div className="field">
                    <label className="field-label">&nbsp;</label>
                    <button className="btn btn-sm" type="submit"><CreditCard size={14} /> Add</button>
                  </div>
                </div>
              </form>

              <div className="list" style={{ maxHeight: 210, overflowY: "auto" }}>
                {loans.length === 0 ? (
                  <div className="kpi-sub">No outstanding loans recorded.</div>
                ) : (
                  loans.map((loan) => (
                    <div key={loan.id} className="list-item">
                      <div>
                        <strong>{loan.name}</strong> {loan.lender && <span className="badge">{loan.lender}</span>}
                        <div className="mono kpi-sub">
                          {loan.interest_rate}% · EMI {mStr(loan.emi_amount)} {loan.due_date ? `· Due ${loan.due_date}` : ""}
                        </div>
                      </div>
                      <div className="form-row" style={{ flexWrap: "nowrap" }}>
                        {masked ? (
                          <strong className="mono">******</strong>
                        ) : (
                          <>
                            <input
                              type="number"
                              step="any"
                              style={{ width: 95 }}
                              value={loanDrafts[loan.id] ?? String(loan.outstanding_amount)}
                              onChange={(e) => setLoanDrafts((p) => ({ ...p, [loan.id]: e.target.value }))}
                            />
                            <button type="button" className="btn btn-sm" onClick={() => handleUpdateLoanBalance(loan.id)} title="Save balance">
                              <Check size={13} />
                            </button>
                          </>
                        )}
                        <button
                          type="button"
                          className="btn btn-danger btn-sm"
                          onClick={() => api.deleteLoan(loan.id).then(() => { void load(); onChanged(); })}
                        >
                          <Trash2 size={13} />
                        </button>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </>
  );
}
