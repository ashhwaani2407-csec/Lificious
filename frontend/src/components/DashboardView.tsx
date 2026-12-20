import { CheckCircle2, Circle, Eye, EyeOff, Flame, ListChecks, Sparkles, TrendingUp, Wallet } from "lucide-react";
import { api } from "../api/client";
import type { DashboardToday, WeeklyReview } from "../types";
import { RadialGaugeRing, SparklineAreaChart } from "./Infographics";

interface Props {
  data: DashboardToday | null;
  weeklyReview: WeeklyReview | null;
  onRefresh: () => void;
  onNavigate: (tab: string) => void;
  masked: boolean;
  onToggleMask: () => void;
}

export function DashboardView({ data, weeklyReview, onRefresh, onNavigate, masked, onToggleMask }: Props) {
  if (!data) return <div className="card">Loading command center...</div>;

  const doneCount = data.planner.tasks_today.filter((t) => t.status === "done").length;
  const totalCount = data.planner.tasks_today.length;
  const taskPct = totalCount > 0 ? Math.round((doneCount / totalCount) * 100) : 100;
  const calPct = data.fitness.required_calories
    ? Math.min(100, Math.round((data.fitness.calories_in / data.fitness.required_calories) * 100))
    : 0;

  const mVal = (val: number) => (masked ? "******" : val.toLocaleString());

  async function toggleTask(id: string, current: string) {
    await api.patchPlannerItem(id, { status: current === "done" ? "pending" : "done" });
    onRefresh();
  }

  return (
    <>
      <div className="grid-4">
        <div className="card card-hover card-hero" onClick={() => onNavigate("fitness")} style={{ cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
          <div>
            <div className="kpi-label">Calorie Budget</div>
            <div className="kpi-val">{data.fitness.remaining_calories}</div>
            <div className="kpi-sub">
              In {data.fitness.calories_in} · Burn {data.fitness.calories_burned}
            </div>
            <div className="kpi-sub">Target {data.fitness.required_calories} kcal</div>
          </div>
          <RadialGaugeRing
            percent={calPct}
            size={82}
            strokeWidth={8}
            valueText={`${calPct}%`}
            subLabel="Intake"
            colorStart="var(--amber)"
            colorEnd="var(--green)"
          />
        </div>

        <div className="card card-hover" onClick={() => onNavigate("planner")} style={{ cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
          <div>
            <div className="kpi-label">Agenda Today</div>
            <div className="kpi-val">{doneCount} / {totalCount}</div>
            <div className="kpi-sub">{data.planner.events_today.length} events</div>
            {data.planner.overdue.length > 0 && (
              <span className="badge red" style={{ marginTop: 4 }}>{data.planner.overdue.length} overdue</span>
            )}
          </div>
          <RadialGaugeRing
            percent={taskPct}
            size={82}
            strokeWidth={8}
            valueText={`${taskPct}%`}
            subLabel="Done"
            colorStart="var(--cyan)"
            colorEnd="var(--accent)"
          />
        </div>

        <div className="card card-hover" onClick={() => onNavigate("investments")} style={{ cursor: "pointer" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <div className="kpi-label">Net Worth</div>
            <button
              type="button"
              className="btn-icon"
              title={masked ? "Show values" : "Mask with '*'"}
              onClick={(e) => {
                e.stopPropagation();
                onToggleMask();
              }}
            >
              {masked ? <Eye size={13} /> : <EyeOff size={13} />}
            </button>
          </div>
          <div className="kpi-val" style={{ color: data.wealth.net_worth >= 0 ? "var(--green-text)" : "var(--red-text)" }}>
            {data.currency} {mVal(data.wealth.net_worth)}
          </div>
          <div className="kpi-sub mono">
            Inv {mVal(data.wealth.portfolio_value)} + Cash {mVal(data.wealth.cash_balance)} − Loans {mVal(data.wealth.total_loans)}
          </div>
        </div>

        <div className="card card-hover" onClick={() => onNavigate("expenses")} style={{ cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
          <div>
            <div className="kpi-label"><Wallet size={11} /> Spends</div>
            <div className="kpi-val">{data.currency} {mVal(data.expenses.month_spent)}</div>
            <div className="kpi-sub">Today: {mVal(data.expenses.today_spent)}</div>
            {data.expenses.velocity?.configured ? (
              <span className={`badge ${data.expenses.velocity.pace_status === "over_budget" ? "red" : data.expenses.velocity.pace_status === "caution" ? "amber" : "green"}`} style={{ marginTop: 4 }}>
                Safe today: {data.currency} {mVal(data.expenses.velocity.safe_today)}
              </span>
            ) : (
              <div className="kpi-sub">Set limit in Expense</div>
            )}
          </div>
          <RadialGaugeRing
            percent={data.expenses.month_limit > 0 ? data.expenses.month_limit_pct : 0}
            size={82}
            strokeWidth={8}
            valueText={data.expenses.month_limit > 0 ? `${Math.round(data.expenses.month_limit_pct)}%` : "--"}
            subLabel="Limit"
            colorStart="var(--cyan)"
            colorEnd={data.expenses.month_limit_pct > 90 ? "var(--red)" : "var(--accent)"}
          />
        </div>
      </div>

      {/* Consistency Trend Sparkline + 30-day Matrix */}
      <div className="card">
        <div className="card-header">
          <h3><TrendingUp size={16} color="var(--accent)" /> 30-Day Consistency ({data.consistency_30d.overall_consistency_pct}%)</h3>
          <div className="form-row">
            <span className="badge accent">Fit {data.consistency_30d.fitness_consistency_pct}%</span>
            <span className="badge cyan">Tasks {data.consistency_30d.planner_consistency_pct}%</span>
          </div>
        </div>
        <div className="grid-2" style={{ alignItems: "center" }}>
          <SparklineAreaChart
            points={data.consistency_30d.daily_series.map((d) => ({
              label: d.date.slice(5),
              value: d.score,
            }))}
          />
          <div>
            <div className="kpi-sub" style={{ marginBottom: 6 }}>Daily Hit Matrix ({data.consistency_30d.active_days} active days)</div>
            <div className="heatmap">
              {data.consistency_30d.daily_series.map((d) => {
                const cls =
                  d.score === null
                    ? ""
                    : d.score >= 80
                      ? "hit"
                      : d.score >= 40
                        ? "partial"
                        : "miss";
                return <div key={d.date} className={`heat-cell ${cls}`} title={`${d.date}: ${d.score ?? "no logs"}`} />;
              })}
            </div>
          </div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card card-hover">
          <div className="card-header">
            <h3><ListChecks size={16} color="var(--cyan)" /> Today&apos;s Tasks &amp; Events</h3>
            <button className="btn btn-ghost btn-sm" onClick={() => onNavigate("planner")}>Open Planner</button>
          </div>
          <div className="list">
            {data.planner.events_today.map((ev) => (
              <div key={ev.id} className="list-item">
                <span><span className="badge cyan">Event</span> {ev.title}</span>
                <span className="mono kpi-sub">{ev.start_at ? ev.start_at.slice(11, 16) : "All day"}</span>
              </div>
            ))}
            {data.planner.tasks_today.length === 0 && data.planner.events_today.length === 0 && (
              <div className="kpi-sub">Clear schedule today. Use Quick Capture on the left to add items.</div>
            )}
            {data.planner.tasks_today.map((t) => (
              <div key={t.id} className="list-item">
                <button
                  type="button"
                  onClick={() => toggleTask(t.id, t.status)}
                  style={{ background: "none", border: "none", color: "inherit", display: "flex", alignItems: "center", gap: 8, cursor: "pointer", padding: 0 }}
                >
                  {t.status === "done" ? <CheckCircle2 size={17} color="var(--green)" /> : <Circle size={17} color="var(--muted)" />}
                  <span style={{ textDecoration: t.status === "done" ? "line-through" : "none" }}>{t.title}</span>
                </button>
                <span className={`badge ${t.priority === "high" ? "red" : t.priority === "medium" ? "amber" : ""}`}>
                  {t.priority}
                </span>
              </div>
            ))}
          </div>
        </div>

        <div className="card card-hover">
          <div className="card-header">
            <h3><Flame size={16} color="var(--amber)" /> Weekly Digest &amp; Weird Pulse</h3>
            <button className="btn btn-ghost btn-sm" onClick={() => onNavigate("insights")}>Insights</button>
          </div>
          {weeklyReview && (
            <div className="list" style={{ marginBottom: 14 }}>
              <div className="kpi-sub">
                {weeklyReview.week_start} → {weeklyReview.week_end}
              </div>
              {weeklyReview.summary.highlights.map((h, i) => (
                <div key={i} className="list-item" style={{ fontSize: "0.84rem" }}>{h}</div>
              ))}
            </div>
          )}
          <div className="card-header" style={{ marginTop: 10 }}>
            <h3><Sparkles size={15} color="var(--accent)" /> Weird Today</h3>
            <button className="btn btn-ghost btn-sm" onClick={() => onNavigate("weird")}>Open Weird</button>
          </div>
          <div className="list">
            {data.weird.today_entries.length === 0 ? (
              <div className="kpi-sub">No entries yet today.</div>
            ) : (
              data.weird.today_entries.slice(0, 4).map((w) => (
                <div key={w.id} className="list-item">
                  <span>{w.title || "Note"}</span>
                  <div className="form-row">
                    {w.tags.map((tag) => (
                      <span key={tag} className="badge accent">#{tag}</span>
                    ))}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </>
  );
}
