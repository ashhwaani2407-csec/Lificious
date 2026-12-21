import { useEffect, useState, type ChangeEvent, type FormEvent } from "react";
import { AlertTriangle, Brain, Download, HelpCircle, Save, Send, ShieldCheck, Upload } from "lucide-react";
import { api } from "../api/client";
import type { AnomaliesResponse, CopilotResponse, CorrelationResponse, WeeklyReview } from "../types";
import { RadialGaugeRing, SpendBarChart } from "./Infographics";

interface Props {
  refreshSignal: number;
  onChanged: () => void;
}

const COPILOT_SAMPLES = [
  "weekends vs weekdays spend",
  "what is my net worth",
  "safe to spend",
  "sell 10 INFY",
  "anomalies and subscriptions",
  "calories and consistency",
];

export function InsightsBackupView({ refreshSignal, onChanged }: Props) {
  const [review, setReview] = useState<WeeklyReview | null>(null);
  const [reflection, setReflection] = useState("");
  const [correlations, setCorrelations] = useState<CorrelationResponse | null>(null);
  const [anomalies, setAnomalies] = useState<AnomaliesResponse | null>(null);
  const [copilotQ, setCopilotQ] = useState("");
  const [copilotRes, setCopilotRes] = useState<CopilotResponse | null>(null);
  const [passphrase, setPassphrase] = useState("");
  const [statusMsg, setStatusMsg] = useState("");

  async function load() {
    const [rev, corr, anom] = await Promise.all([
      api.getCurrentWeeklyReview(),
      api.getCorrelations(30),
      api.getAnomalies(90),
    ]);
    setReview(rev);
    setReflection(rev.reflection_notes || "");
    setCorrelations(corr);
    setAnomalies(anom);
  }

  useEffect(() => {
    void load();
  }, [refreshSignal]);

  async function runCopilot(queryText: string) {
    if (!queryText.trim()) return;
    const res = await api.queryCopilot(queryText.trim());
    setCopilotRes(res);
  }

  async function handleSaveReflection(e: FormEvent) {
    e.preventDefault();
    if (!review) return;
    await api.saveWeeklyReflection(review.id, reflection);
    setStatusMsg("Reflection saved.");
    await load();
  }

  async function handleExportBackup() {
    const bundle = await api.exportBackup(passphrase.trim() || undefined);
    const blob = new Blob([JSON.stringify(bundle, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = passphrase.trim() ? "lifeos-backup.lifevault.json" : "lifeos-backup.json";
    a.click();
    URL.revokeObjectURL(url);
    setStatusMsg(passphrase.trim() ? "Downloaded encrypted vault." : "Downloaded JSON backup.");
  }

  async function handleRestoreFile(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const text = await file.text();
      const bundle = JSON.parse(text) as Record<string, unknown>;
      await api.restoreBackup(bundle, passphrase.trim() || undefined);
      setStatusMsg("Backup restored.");
      await load();
      onChanged();
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Restore failed");
    }
  }

  return (
    <>
      {statusMsg && <div className="toast">{statusMsg}</div>}

      {/* Ask Your Data Copilot */}
      <div className="card card-hero">
        <div className="card-header">
          <h2><HelpCircle size={17} color="var(--cyan)" /> Ask Your Data Copilot</h2>
          <span className="badge cyan">Local Query Engine</span>
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void runCopilot(copilotQ);
          }}
          style={{ display: "grid", gridTemplateColumns: "1fr auto", gap: 10, marginBottom: 10 }}
        >
          <input
            value={copilotQ}
            onChange={(e) => setCopilotQ(e.target.value)}
            placeholder="Ask anything: 'weekends vs weekdays spend', 'sell 10 INFY', 'what is my net worth'..."
          />
          <button className="btn btn-sm" type="submit"><Send size={13} /> Ask</button>
        </form>
        <div className="form-row" style={{ marginBottom: copilotRes ? 12 : 0 }}>
          {COPILOT_SAMPLES.map((s) => (
            <button
              key={s}
              type="button"
              className="hint-chip"
              onClick={() => {
                setCopilotQ(s);
                void runCopilot(s);
              }}
            >
              ? {s}
            </button>
          ))}
        </div>

        {copilotRes && (
          <div className="cat-menu-panel" style={{ marginBottom: 0 }}>
            <div style={{ fontWeight: 700, marginBottom: 8 }}>{copilotRes.answer}</div>
            {copilotRes.metrics.length > 0 && (
              <div className="form-row" style={{ marginBottom: 10 }}>
                {copilotRes.metrics.map((m) => (
                  <span key={m.label} className="badge accent">
                    {m.label}: <strong className="mono">{m.value}</strong>
                  </span>
                ))}
              </div>
            )}
            {copilotRes.chart.length > 0 && (
              <SpendBarChart
                height={110}
                bars={copilotRes.chart.map((c) => ({ label: c.label, amount: Math.max(0, c.value) }))}
              />
            )}
          </div>
        )}
      </div>

      {/* Behavioral Leakage & Anomalies + Correlations */}
      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <h2><AlertTriangle size={16} color="var(--amber)" /> Spend Anomalies &amp; Leakage (90d)</h2>
            {anomalies && (
              <span className={`badge ${anomalies.anomalies.length > 0 ? "amber" : "green"}`}>
                {anomalies.anomalies.length} alerts
              </span>
            )}
          </div>
          <div className="list">
            {!anomalies || (anomalies.anomalies.length === 0 && anomalies.repeating_charges.length === 0) ? (
              <div className="kpi-sub">
                No abnormal spend drift, weekend leakage, or repeating drains detected across {anomalies?.tracked_expenses ?? 0} tracked expenses.
              </div>
            ) : (
              <>
                {anomalies.anomalies.map((a) => (
                  <div key={a.id} className="list-item" style={{ flexDirection: "column", alignItems: "flex-start" }}>
                    <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                      <strong>{a.title}</strong>
                      <span className={`badge ${a.severity === "high" ? "red" : "amber"}`}>{a.severity}</span>
                    </div>
                    <div className="kpi-sub">{a.detail}</div>
                  </div>
                ))}
                {anomalies.repeating_charges.map((r, i) => (
                  <div key={i} className="list-item">
                    <div>
                      <strong>{r.notes}</strong> <span className="badge">{r.category}</span>
                      <div className="kpi-sub mono">{r.occurrences}× across {r.months_count} months · Last {r.last_date}</div>
                    </div>
                    <span className="badge amber mono">{r.amount}/mo (~{r.annualized_cost}/yr)</span>
                  </div>
                ))}
              </>
            )}
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <h2><Brain size={16} color="var(--cyan)" /> Cross-Module Correlations (30d)</h2>
            {correlations && (
              <span className={`badge ${correlations.data_sufficiency === "sufficient" ? "green" : "amber"}`}>
                {correlations.tracked_days} days
              </span>
            )}
          </div>
          <div className="list">
            {!correlations || correlations.insights.length === 0 ? (
              <div className="kpi-sub">
                Log tasks, calories, and Weird tags across 5+ days to unlock pattern correlations.
              </div>
            ) : (
              correlations.insights.map((ins) => (
                <div key={ins.id} className="list-item" style={{ flexDirection: "column", alignItems: "flex-start" }}>
                  <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                    <strong>{ins.title}</strong>
                    <span className={`badge ${ins.impact === "high" ? "red" : "amber"}`}>{ins.impact}</span>
                  </div>
                  <div className="kpi-sub">{ins.detail}</div>
                </div>
              ))
            )}
          </div>
        </div>
      </div>

      {/* Weekly Review + Encrypted Vault */}
      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <div>
              <h2>Weekly Review</h2>
              {review && <span className="kpi-sub">{review.week_start} → {review.week_end}</span>}
            </div>
            {review && (
              <RadialGaugeRing
                percent={review.summary.consistency_7d_pct}
                size={76}
                strokeWidth={7}
                valueText={`${Math.round(review.summary.consistency_7d_pct)}%`}
                subLabel="7d"
              />
            )}
          </div>
          {review && (
            <>
              <div className="list" style={{ marginBottom: 12 }}>
                {review.summary.highlights.map((h, idx) => (
                  <div key={idx} className="list-item">{h}</div>
                ))}
              </div>
              <form onSubmit={handleSaveReflection} className="list">
                <div className="field">
                  <label className="field-label">Reflection</label>
                  <textarea
                    rows={3}
                    value={reflection}
                    onChange={(e) => setReflection(e.target.value)}
                    placeholder="Key wins and focus for next week..."
                  />
                </div>
                <button className="btn btn-sm" type="submit" style={{ width: "fit-content" }}>
                  <Save size={14} /> Save
                </button>
              </form>
            </>
          )}
        </div>

        <div className="card">
          <div className="card-header">
            <h3><ShieldCheck size={16} color="var(--green)" /> Encrypted Vault &amp; Bot Webhook</h3>
          </div>
          <div className="list">
            <div className="field">
              <label className="field-label">Passphrase</label>
              <input
                type="password"
                value={passphrase}
                onChange={(e) => setPassphrase(e.target.value)}
                placeholder="Optional AES-256 passphrase"
              />
            </div>
            <div className="form-row">
              <button className="btn btn-sm" type="button" onClick={handleExportBackup}>
                <Download size={14} /> Export Vault
              </button>
              <label className="btn btn-ghost btn-sm" style={{ cursor: "pointer" }}>
                <Upload size={14} /> Restore File
                <input type="file" accept=".json" style={{ display: "none" }} onChange={handleRestoreFile} />
              </label>
            </div>
            <div className="kpi-sub" style={{ marginTop: 4 }}>
              Bot webhook: <code>POST /api/ingest/bot</code> with header <code>X-Bot-Secret</code> (see Profile tab).
            </div>
          </div>
        </div>
      </div>
    </>
  );
}
