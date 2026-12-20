import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import {
  AlertTriangle,
  Calculator,
  Check,
  Download,
  Eye,
  EyeOff,
  PieChart,
  Plus,
  RefreshCw,
  RotateCcw,
  Scale,
  Trash2,
  TrendingUp,
  X,
} from "lucide-react";
import { api } from "../api/client";
import type { InvestmentTx, PortfolioReport, RebalancePlanResponse, SellSimulationResponse } from "../types";
import { getLocalTodayIso } from "../utils/date";
import { DonutAllocationChart, FdGrowthBar } from "./Infographics";

interface Props {
  refreshSignal: number;
  onChanged: () => void;
  masked: boolean;
  onToggleMask: () => void;
  localToday?: string;
}

const ASSET_CLASSES = [
  { value: "equity", label: "Equity", color: "#6366f1" },
  { value: "mutual_fund", label: "Mutual Fund", color: "#06b6d4" },
  { value: "commodity", label: "Commodity", color: "#f59e0b" },
  { value: "fd", label: "FD", color: "#10b981" },
  { value: "debt", label: "Debt", color: "#14b8a6" },
  { value: "crypto", label: "Crypto", color: "#a855f7" },
  { value: "real_estate", label: "Real Estate", color: "#ec4899" },
  { value: "other", label: "Other", color: "#94a3b8" },
] as const;

const classLabel = (val: string) => ASSET_CLASSES.find((c) => c.value === val)?.label ?? val;
const classColor = (val: string) => ASSET_CLASSES.find((c) => c.value === val)?.color ?? "#94a3b8";

export function InvestmentsView({ refreshSignal, onChanged, masked, onToggleMask, localToday }: Props) {
  const today = localToday || getLocalTodayIso();
  const prevTodayRef = useRef(today);
  const [report, setReport] = useState<PortfolioReport | null>(null);
  const [txs, setTxs] = useState<InvestmentTx[]>([]);
  const [fiscalYear, setFiscalYear] = useState<number>(2026);
  const [country, setCountry] = useState<string>("IN");
  const [priceDrafts, setPriceDrafts] = useState<Record<string, string>>({});
  const [statusMsg, setStatusMsg] = useState<string>("");
  const [refreshing, setRefreshing] = useState(false);

  const [symbol, setSymbol] = useState("");
  const [assetName, setAssetName] = useState("");
  const [taxCategory, setTaxCategory] = useState("equity");
  const [manualPrice, setManualPrice] = useState("");
  const [fdRateAsset, setFdRateAsset] = useState("7.25");
  const [fdMonthsAsset, setFdMonthsAsset] = useState("12");
  const [fdCompAsset, setFdCompAsset] = useState<"quarterly" | "annually">("quarterly");

  const [txAssetId, setTxAssetId] = useState("");
  const [txType, setTxType] = useState<"buy" | "sell" | "dividend" | "interest">("buy");
  const [qty, setQty] = useState("");
  const [unitPrice, setUnitPrice] = useState("");
  const [fees, setFees] = useState("");
  const [tds, setTds] = useState("");
  const [txDate, setTxDate] = useState(today);

  const [calcName, setCalcName] = useState("SBI-FD");
  const [calcPrincipal, setCalcPrincipal] = useState("100000");
  const [calcRate, setCalcRate] = useState("7.5");
  const [calcMonths, setCalcMonths] = useState("24");
  const [calcComp, setCalcComp] = useState<"quarterly" | "annually">("quarterly");
  const [calcStartDate, setCalcStartDate] = useState(today);

  // What-If Sell Simulator
  const [simAssetId, setSimAssetId] = useState("");
  const [simQty, setSimQty] = useState("1");
  const [simPrice, setSimPrice] = useState("");
  const [simDate, setSimDate] = useState(today);

  useEffect(() => {
    if (prevTodayRef.current !== today) {
      prevTodayRef.current = today;
      setTxDate(today);
      setCalcStartDate(today);
      setSimDate(today);
    }
  }, [today]);
  const [simResult, setSimResult] = useState<SellSimulationResponse | null>(null);
  const [simError, setSimError] = useState("");

  // Zero-Tax Rebalance Optimizer
  const [tgtEquity, setTgtEquity] = useState("50");
  const [tgtMf, setTgtMf] = useState("25");
  const [tgtFd, setTgtFd] = useState("15");
  const [tgtComm, setTgtComm] = useState("10");
  const [rebSurplus, setRebSurplus] = useState("25000");
  const [rebResult, setRebResult] = useState<RebalancePlanResponse | null>(null);
  const [rebModalOpen, setRebModalOpen] = useState(false);

  const mStr = (val: string | number) => (masked ? "******" : typeof val === "number" ? val.toLocaleString() : val);

  const fdPreview = useMemo(() => {
    const p = Math.max(0, Number(calcPrincipal || 0));
    const r = Math.max(0, Number(calcRate || 0)) / 100;
    const months = Math.max(1, Number(calcMonths || 12));
    const n = calcComp === "quarterly" ? 4 : 1;
    const t = months / 12;
    const maturityAmount = Math.round(p * Math.pow(1 + r / n, n * t) * 100) / 100;
    const totalInterest = Math.round((maturityAmount - p) * 100) / 100;
    return { p, rPct: Number(calcRate || 0), months, n, t, maturityAmount, totalInterest };
  }, [calcPrincipal, calcRate, calcMonths, calcComp]);

  async function load() {
    const [rep, txList] = await Promise.all([
      api.getPortfolio(fiscalYear, country),
      api.listTransactions(),
    ]);
    setReport(rep);
    setTxs(txList);
    if (!txAssetId && rep.assets.length > 0) {
      setTxAssetId(rep.assets[0].id);
    }
    if (!simAssetId && rep.portfolio.holdings.length > 0) {
      const first = rep.portfolio.holdings[0];
      setSimAssetId(first.asset_id);
      setSimPrice(String(first.current_price));
    }
    const drafts: Record<string, string> = {};
    rep.portfolio.holdings.forEach((h) => {
      drafts[h.asset_id] = String(h.current_price);
    });
    setPriceDrafts(drafts);
  }

  useEffect(() => {
    void load();
  }, [fiscalYear, country, refreshSignal]);

  useEffect(() => {
    if (!rebModalOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setRebModalOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [rebModalOpen]);

  async function handleSaveAsset(e: FormEvent) {
    e.preventDefault();
    if (!symbol.trim()) return;
    const isFd = taxCategory === "fd";
    const saved = await api.upsertAsset({
      symbol: symbol.trim().toUpperCase(),
      name: assetName.trim() || symbol.trim().toUpperCase(),
      tax_category: taxCategory,
      manual_price: manualPrice ? Number(manualPrice) : null,
      fd_interest_rate: isFd ? Number(fdRateAsset || 0) : null,
      fd_tenure_months: isFd ? Number(fdMonthsAsset || 12) : null,
      fd_compounding: isFd ? fdCompAsset : null,
    });
    setSymbol("");
    setAssetName("");
    setManualPrice("");
    setTxAssetId(saved.id);
    setStatusMsg(`Saved ${saved.symbol} (${classLabel(saved.tax_category)}).`);
    await load();
    onChanged();
  }

  async function handleSaveFdFromCalculator(e: FormEvent) {
    e.preventDefault();
    if (!calcName.trim() || !calcPrincipal) return;
    const sym = calcName.trim().toUpperCase();
    const asset = await api.upsertAsset({
      symbol: sym,
      name: `${sym} (${calcRate}% ${calcComp})`,
      tax_category: "fd",
      fd_interest_rate: Number(calcRate),
      fd_tenure_months: Number(calcMonths),
      fd_compounding: calcComp,
    });
    await api.recordTransaction({
      asset_id: asset.id,
      tx_type: "buy",
      quantity: 1,
      unit_price: Number(calcPrincipal),
      fees: 0,
      tx_date: calcStartDate,
      notes: `FD @ ${calcRate}% (${calcComp})`,
    });
    setStatusMsg(`Added FD ${sym} with ${calcComp} compounding.`);
    await load();
    onChanged();
  }

  async function handleRecordTx(e: FormEvent) {
    e.preventDefault();
    if (!txAssetId || !qty || !unitPrice) return;
    await api.recordTransaction({
      asset_id: txAssetId,
      tx_type: txType,
      quantity: Number(qty),
      unit_price: Number(unitPrice),
      fees: Number(fees || 0),
      tds_withheld: Number(tds || 0),
      tx_date: txDate,
    });
    setQty("");
    setUnitPrice("");
    setFees("");
    setTds("");
    setStatusMsg("Transaction recorded.");
    await load();
    onChanged();
  }

  async function handleRefreshLivePrices() {
    setRefreshing(true);
    try {
      const res = await api.refreshPrices();
      const parts: string[] = [];
      if (res.updated.length) parts.push(`Live: ${res.updated.join(", ")}`);
      if (res.skipped.length) parts.push(`Manual/FD: ${res.skipped.join(", ")}`);
      setStatusMsg(parts.join(" · ") || "Checked.");
      await load();
      onChanged();
    } finally {
      setRefreshing(false);
    }
  }

  async function handleSaveInlinePrice(assetId: string, symbolCode: string) {
    const raw = priceDrafts[assetId];
    const parsed = Number(raw);
    if (!raw || Number.isNaN(parsed) || parsed < 0) return;
    await api.updateAsset(assetId, { manual_price: parsed });
    setStatusMsg(`Updated ${symbolCode} price.`);
    await load();
    onChanged();
  }

  async function handleClearManualPrice(assetId: string, symbolCode: string) {
    await api.updateAsset(assetId, { manual_price: null });
    setStatusMsg(`Reset ${symbolCode} to auto pricing.`);
    await load();
    onChanged();
  }

  async function handleChangeAssetClass(assetId: string, symbolCode: string, nextCategory: string) {
    await api.updateAsset(assetId, { tax_category: nextCategory });
    setStatusMsg(`Updated ${symbolCode} -> ${classLabel(nextCategory)}.`);
    await load();
    onChanged();
  }

  async function handleRunSellSim(e: FormEvent) {
    e.preventDefault();
    if (!simAssetId || !simQty || !simPrice) return;
    setSimError("");
    try {
      const res = await api.simulateSell(simAssetId, Number(simQty), Number(simPrice), simDate);
      setSimResult(res);
    } catch (err) {
      setSimResult(null);
      setSimError(err instanceof Error ? err.message : "Simulation failed");
    }
  }

  async function handleRunRebalance(e: FormEvent) {
    e.preventDefault();
    const res = await api.rebalancePlan(
      {
        equity: Number(tgtEquity || 0),
        mutual_fund: Number(tgtMf || 0),
        fd: Number(tgtFd || 0),
        commodity: Number(tgtComm || 0),
      },
      Number(rebSurplus || 0)
    );
    setRebResult(res);
    setRebModalOpen(true);
  }

  function resetFdCalc() {
    setCalcName("");
    setCalcPrincipal("");
    setCalcRate("");
    setCalcMonths("12");
    setCalcComp("quarterly");
    setCalcStartDate(today);
  }

  function resetSellSim() {
    setSimQty("");
    setSimPrice("");
    setSimDate(today);
    setSimResult(null);
    setSimError("");
  }

  function resetRebalance() {
    setTgtEquity("0");
    setTgtMf("0");
    setTgtFd("0");
    setTgtComm("0");
    setRebSurplus("0");
    setRebResult(null);
    setRebModalOpen(false);
  }

  function resetAddAsset() {
    setSymbol("");
    setAssetName("");
    setTaxCategory("equity");
    setManualPrice("");
    setFdRateAsset("7.25");
    setFdMonthsAsset("12");
    setFdCompAsset("quarterly");
  }

  function resetLogTrade() {
    setTxType("buy");
    setTxDate(today);
    setQty("");
    setUnitPrice("");
    setFees("");
    setTds("");
  }

  if (!report) return <div className="card">Loading portfolio &amp; tax engine...</div>;

  const { portfolio, tax_summary } = report;

  return (
    <>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10 }}>
        <div>{statusMsg && <span className="toast">{statusMsg}</span>}</div>
        <button type="button" className="pill-btn" onClick={onToggleMask} title="Hide or show values">
          {masked ? <Eye size={14} /> : <EyeOff size={14} />}
          {masked ? "Show Values" : "Mask (*)"}
        </button>
      </div>

      <div className="grid-4">
        <div className="card card-hover card-hero">
          <div className="kpi-label">Net Value</div>
          <div className="kpi-val">{mStr(portfolio.total_market_value)}</div>
          <div className="kpi-sub">Cost {mStr(portfolio.total_cost_basis)}</div>
        </div>
        <div className="card card-hover">
          <div className="kpi-label">Unrealized P&amp;L</div>
          <div className="kpi-val" style={{ color: portfolio.total_unrealized_pnl >= 0 ? "var(--green-text)" : "var(--red-text)" }}>
            {masked
              ? "******"
              : `${portfolio.total_unrealized_pnl >= 0 ? "+" : ""}${portfolio.total_unrealized_pnl.toLocaleString()}`}
          </div>
          <div className="kpi-sub">{portfolio.holdings.length} holdings</div>
        </div>
        <div className="card card-hover">
          <div className="kpi-label">FY {report.fiscal_year} Gains</div>
          <div className="kpi-val">{mStr(tax_summary.realized_stcg + tax_summary.realized_ltcg)}</div>
          <div className="kpi-sub">
            STCG {mStr(tax_summary.realized_stcg)} · LTCG {mStr(tax_summary.realized_ltcg)}
          </div>
        </div>
        <div className="card card-hover">
          <div className="kpi-label">Est. Tax</div>
          <div className="kpi-val" style={{ color: "var(--amber-text)" }}>{mStr(tax_summary.net_estimated_tax)}</div>
          <div className="kpi-sub">
            Income {mStr(tax_summary.dividend_and_interest)} · TDS {masked ? "***" : `-${tax_summary.tds_withheld}`}
          </div>
        </div>
      </div>

      {portfolio.prices_needed.length > 0 && (
        <div className="card" style={{ borderColor: "var(--cyan)" }}>
          <div className="card-header" style={{ marginBottom: 4 }}>
            <h3>Price Needed: {portfolio.prices_needed.join(", ")}</h3>
          </div>
          <div className="kpi-sub">
            Enter current NAV/price directly in the Holdings table below (or add FD rate/tenure for automatic accrual).
          </div>
        </div>
      )}

      {portfolio.harvesting_alerts.length > 0 && (
        <div className="card" style={{ borderColor: "var(--amber)" }}>
          <div className="card-header" style={{ marginBottom: 8 }}>
            <h3><AlertTriangle size={16} color="var(--amber)" /> Tax-Loss Harvesting</h3>
          </div>
          <div className="form-row">
            {portfolio.harvesting_alerts.map((al) => (
              <span key={al.symbol} className="badge amber">
                {al.symbol} ({classLabel(al.tax_category)}): -{mStr(al.unrealized_loss)}
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Interactive Donut Chart Infographic */}
      <div className="card">
        <div className="card-header">
          <h3><PieChart size={16} color="var(--accent)" /> Asset Allocation</h3>
          <span className="mono kpi-sub">Total {mStr(portfolio.total_market_value)}</span>
        </div>
        {portfolio.allocation_by_class.length === 0 ? (
          <div className="kpi-sub">Add open holdings to view asset class allocation.</div>
        ) : (
          <DonutAllocationChart
            centerLabel="Portfolio"
            centerValue={mStr(portfolio.total_market_value)}
            slices={portfolio.allocation_by_class.map((c) => ({
              key: c.tax_category,
              label: classLabel(c.tax_category),
              pct: c.allocation_pct,
              valueText: mStr(c.market_value),
              color: classColor(c.tax_category),
            }))}
          />
        )}
      </div>

      {/* Holdings Table */}
      <div className="card">
        <div className="card-header">
          <h3><TrendingUp size={16} color="var(--cyan)" /> Holdings</h3>
          <button className="btn btn-ghost btn-sm" onClick={handleRefreshLivePrices} disabled={refreshing}>
            <RefreshCw size={13} /> {refreshing ? "Fetching..." : "Refresh Live"}
          </button>
        </div>
        <div style={{ overflowX: "auto" }}>
          <table>
            <thead>
              <tr>
                <th>Symbol</th>
                <th>Class</th>
                <th>Qty</th>
                <th>Avg Cost</th>
                <th>Price</th>
                <th>Value</th>
                <th>P&amp;L</th>
              </tr>
            </thead>
            <tbody>
              {portfolio.holdings.length === 0 ? (
                <tr><td colSpan={7} className="kpi-sub">No open holdings yet.</td></tr>
              ) : (
                portfolio.holdings.map((h) => (
                  <tr key={h.asset_id}>
                    <td>
                      <strong>{h.symbol}</strong>
                      <div className="kpi-sub">{h.name}</div>
                      {h.fd_details && (
                        <div className="kpi-sub" style={{ color: "var(--green-text)" }}>
                          {h.fd_details.interest_rate_pct}% {h.fd_details.compounding} · Mat {h.fd_details.maturity_date} ({mStr(h.fd_details.maturity_amount)})
                        </div>
                      )}
                    </td>
                    <td>
                      <select
                        value={h.tax_category}
                        onChange={(e) => handleChangeAssetClass(h.asset_id, h.symbol, e.target.value)}
                        style={{ minWidth: 130 }}
                      >
                        {ASSET_CLASSES.map((c) => (
                          <option key={c.value} value={c.value}>{c.label}</option>
                        ))}
                      </select>
                    </td>
                    <td className="mono">{masked ? "****" : h.quantity}</td>
                    <td className="mono">{mStr(h.avg_cost)}</td>
                    <td>
                      {masked ? (
                        <strong className="mono">******</strong>
                      ) : (
                        <div className="form-row" style={{ flexWrap: "nowrap", gap: 4 }}>
                          <input
                            type="number"
                            step="any"
                            style={{ width: 92 }}
                            value={priceDrafts[h.asset_id] ?? String(h.current_price)}
                            onChange={(e) => setPriceDrafts((p) => ({ ...p, [h.asset_id]: e.target.value }))}
                          />
                          <button type="button" className="btn btn-sm" onClick={() => handleSaveInlinePrice(h.asset_id, h.symbol)}>
                            <Check size={13} />
                          </button>
                          {h.price_source === "manual" && (
                            <button type="button" className="btn-icon" onClick={() => handleClearManualPrice(h.asset_id, h.symbol)}>
                              <RotateCcw size={12} />
                            </button>
                          )}
                        </div>
                      )}
                      <span
                        className={`badge ${
                          h.price_source === "live" || h.price_source === "fd_formula"
                            ? "green"
                            : h.price_source === "manual"
                              ? "accent"
                              : "amber"
                        }`}
                        style={{ marginTop: 4 }}
                      >
                        {h.price_source === "live"
                          ? "Live"
                          : h.price_source === "fd_formula"
                            ? "FD Formula"
                            : h.price_source === "manual"
                              ? "Manual"
                              : "Needs Price"}
                      </span>
                    </td>
                    <td className="mono"><strong>{mStr(h.market_value)}</strong></td>
                    <td className="mono" style={{ color: h.unrealized_pnl >= 0 ? "var(--green-text)" : "var(--red-text)" }}>
                      {masked
                        ? "******"
                        : `${h.unrealized_pnl >= 0 ? "+" : ""}${h.unrealized_pnl.toLocaleString()} (${h.unrealized_pnl_pct}%)`}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* FD Return Calculator + Visual Growth Bar */}
      <div className="card">
        <div className="card-header">
          <h3><Calculator size={16} color="var(--green)" /> FD Return Calculator · A = P(1 + r/n)^(nt)</h3>
          <div className="form-row">
            <span className="badge green">Maturity: {mStr(fdPreview.maturityAmount)}</span>
            <button type="button" className="btn btn-ghost btn-sm" onClick={resetFdCalc}>
              <RotateCcw size={13} /> Reset
            </button>
          </div>
        </div>
        <form onSubmit={handleSaveFdFromCalculator} className="list">
          <div className="field-grid">
            <div className="field">
              <label className="field-label">FD Name</label>
              <input value={calcName} onChange={(e) => setCalcName(e.target.value)} placeholder="SBI-FD" />
            </div>
            <div className="field">
              <label className="field-label">Principal</label>
              <input type="number" step="any" value={calcPrincipal} onChange={(e) => setCalcPrincipal(e.target.value)} />
            </div>
            <div className="field">
              <label className="field-label">Rate %</label>
              <input type="number" step="0.01" value={calcRate} onChange={(e) => setCalcRate(e.target.value)} />
            </div>
            <div className="field">
              <label className="field-label">Months</label>
              <input type="number" min={1} value={calcMonths} onChange={(e) => setCalcMonths(e.target.value)} />
            </div>
            <div className="field">
              <label className="field-label">Compound</label>
              <select value={calcComp} onChange={(e) => setCalcComp(e.target.value as "quarterly" | "annually")}>
                <option value="quarterly">Quarterly</option>
                <option value="annually">Annually</option>
              </select>
            </div>
            <div className="field">
              <label className="field-label">Start Date</label>
              <input type="date" value={calcStartDate} onChange={(e) => setCalcStartDate(e.target.value)} />
            </div>
          </div>

          <div className="list-item" style={{ flexDirection: "column", alignItems: "stretch", gap: 10 }}>
            <FdGrowthBar
              principal={fdPreview.p}
              interest={fdPreview.totalInterest}
              principalText={mStr(fdPreview.p)}
              interestText={mStr(fdPreview.totalInterest)}
            />
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
              <span className="mono kpi-sub">
                {mStr(fdPreview.p)} × (1 + {fdPreview.rPct}%/{fdPreview.n})^({fdPreview.n}×{fdPreview.t.toFixed(2)}y)
              </span>
              <button className="btn btn-sm" type="submit"><Plus size={14} /> Add FD</button>
            </div>
          </div>
        </form>
      </div>

      {/* What-If Sell Tax Simulator & Zero-Tax Rebalance Optimizer */}
      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <h3><Scale size={16} color="var(--amber)" /> What-If Sell Tax Simulator</h3>
            <button type="button" className="btn btn-ghost btn-sm" onClick={resetSellSim}>
              <RotateCcw size={13} /> Reset
            </button>
          </div>
          <form onSubmit={handleRunSellSim} className="list">
            <div className="field-grid">
              <div className="field">
                <label className="field-label">Holding</label>
                <select
                  value={simAssetId}
                  onChange={(e) => {
                    const id = e.target.value;
                    setSimAssetId(id);
                    const found = portfolio.holdings.find((h) => h.asset_id === id);
                    if (found) setSimPrice(String(found.current_price));
                  }}
                >
                  <option value="">Select...</option>
                  {portfolio.holdings.map((h) => (
                    <option key={h.asset_id} value={h.asset_id}>{h.symbol} ({h.quantity})</option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label className="field-label">Qty</label>
                <input type="number" step="any" value={simQty} onChange={(e) => setSimQty(e.target.value)} />
              </div>
              <div className="field">
                <label className="field-label">Sell Price</label>
                <input type="number" step="any" value={simPrice} onChange={(e) => setSimPrice(e.target.value)} />
              </div>
              <div className="field">
                <label className="field-label">Sell Date</label>
                <input type="date" value={simDate} onChange={(e) => setSimDate(e.target.value)} />
              </div>
              <div className="field">
                <label className="field-label">&nbsp;</label>
                <button className="btn btn-sm" type="submit">Simulate</button>
              </div>
            </div>
            {simError && <div className="toast error">{simError}</div>}
            {simResult && (
              <div className="list" style={{ marginTop: 6 }}>
                <div className="form-row">
                  <span className="badge">Gain: <strong className="mono">{mStr(simResult.total_gain)}</strong></span>
                  <span className="badge amber">Tax Today: <strong className="mono">{mStr(simResult.estimated_tax_today)}</strong></span>
                  <span className="badge green">If Held (LTCG): <strong className="mono">{mStr(simResult.estimated_tax_if_waited)}</strong></span>
                </div>
                {simResult.tax_savings_if_waited > 0 && simResult.recommended_wait_date && (
                  <div className="toast">
                    Wait {simResult.days_to_wait}d until {simResult.recommended_wait_date} to convert STCG → LTCG and save{" "}
                    <strong>{mStr(simResult.tax_savings_if_waited)}</strong>!
                  </div>
                )}
                {simResult.lots.map((lot, idx) => (
                  <div key={idx} className="list-item" style={{ padding: "7px 10px" }}>
                    <span className="mono kpi-sub">
                      Lot {lot.buy_date} · {lot.quantity} @ {mStr(lot.unit_cost)} ({lot.holding_days}d)
                    </span>
                    <span className={`badge ${lot.gain_type === "LTCG" ? "green" : "amber"}`}>
                      {lot.gain_type} · {mStr(lot.gain)}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </form>
        </div>

        <div className="card">
          <div className="card-header">
            <h3><PieChart size={16} color="var(--cyan)" /> Zero-Tax Allocation Drift &amp; Rebalance</h3>
            <div className="form-row">
              {rebResult && (
                <button type="button" className="hint-chip" onClick={() => setRebModalOpen(true)}>
                  View Explanation
                </button>
              )}
              <button type="button" className="btn btn-ghost btn-sm" onClick={resetRebalance}>
                <RotateCcw size={13} /> Reset
              </button>
            </div>
          </div>
          <form onSubmit={handleRunRebalance} className="list">
            <div className="field-grid">
              <div className="field">
                <label className="field-label">Equity %</label>
                <input type="number" value={tgtEquity} onChange={(e) => setTgtEquity(e.target.value)} />
              </div>
              <div className="field">
                <label className="field-label">MF %</label>
                <input type="number" value={tgtMf} onChange={(e) => setTgtMf(e.target.value)} />
              </div>
              <div className="field">
                <label className="field-label">FD %</label>
                <input type="number" value={tgtFd} onChange={(e) => setTgtFd(e.target.value)} />
              </div>
              <div className="field">
                <label className="field-label">Comm %</label>
                <input type="number" value={tgtComm} onChange={(e) => setTgtComm(e.target.value)} />
              </div>
              <div className="field">
                <label className="field-label">Surplus</label>
                <input type="number" value={rebSurplus} onChange={(e) => setRebSurplus(e.target.value)} />
              </div>
              <div className="field">
                <label className="field-label">&nbsp;</label>
                <button className="btn btn-sm" type="submit">Plan</button>
              </div>
            </div>
            {rebResult && (
              <div className="list" style={{ marginTop: 6 }}>
                {rebResult.rows.map((r) => (
                  <div key={r.tax_category} className="list-item" style={{ padding: "7px 10px" }}>
                    <div>
                      <strong>{classLabel(r.tax_category)}</strong>{" "}
                      <span className="mono kpi-sub">
                        {r.current_pct}% → Target {r.target_pct}% (Drift {r.drift_pct > 0 ? `+${r.drift_pct}%` : `${r.drift_pct}%`})
                      </span>
                    </div>
                    <span className={`badge ${r.recommended_buy > 0 ? "green" : ""}`}>
                      Buy: <strong className="mono">{mStr(r.recommended_buy)}</strong>
                    </span>
                  </div>
                ))}
              </div>
            )}
          </form>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <h3>Add Asset</h3>
            <button type="button" className="btn btn-ghost btn-sm" onClick={resetAddAsset}>
              <RotateCcw size={13} /> Reset
            </button>
          </div>
          <form onSubmit={handleSaveAsset} className="list" style={{ marginBottom: 18 }}>
            <div className="field-grid">
              <div className="field">
                <label className="field-label">Symbol</label>
                <input value={symbol} onChange={(e) => setSymbol(e.target.value)} placeholder="INFY" />
              </div>
              <div className="field">
                <label className="field-label">Name</label>
                <input value={assetName} onChange={(e) => setAssetName(e.target.value)} placeholder="Infosys" />
              </div>
              <div className="field">
                <label className="field-label">Class</label>
                <select value={taxCategory} onChange={(e) => setTaxCategory(e.target.value)}>
                  {ASSET_CLASSES.map((c) => (
                    <option key={c.value} value={c.value}>{c.label}</option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label className="field-label">Price</label>
                <input type="number" step="0.01" value={manualPrice} onChange={(e) => setManualPrice(e.target.value)} placeholder="Auto" />
              </div>
            </div>

            {taxCategory === "fd" && (
              <div className="field-grid">
                <div className="field">
                  <label className="field-label">Rate %</label>
                  <input type="number" step="0.01" value={fdRateAsset} onChange={(e) => setFdRateAsset(e.target.value)} />
                </div>
                <div className="field">
                  <label className="field-label">Months</label>
                  <input type="number" min={1} value={fdMonthsAsset} onChange={(e) => setFdMonthsAsset(e.target.value)} />
                </div>
                <div className="field">
                  <label className="field-label">Compound</label>
                  <select value={fdCompAsset} onChange={(e) => setFdCompAsset(e.target.value as "quarterly" | "annually")}>
                    <option value="quarterly">Quarterly</option>
                    <option value="annually">Annually</option>
                  </select>
                </div>
              </div>
            )}

            <button className="btn btn-sm" type="submit" style={{ width: "fit-content" }}><Plus size={14} /> Save Asset</button>
          </form>

          <div className="card-header">
            <h3>Log Trade</h3>
            <button type="button" className="btn btn-ghost btn-sm" onClick={resetLogTrade}>
              <RotateCcw size={13} /> Reset
            </button>
          </div>
          <form onSubmit={handleRecordTx} className="list">
            <div className="field-grid">
              <div className="field">
                <label className="field-label">Asset</label>
                <select value={txAssetId} onChange={(e) => setTxAssetId(e.target.value)}>
                  <option value="">Select...</option>
                  {report.assets.map((a) => (
                    <option key={a.id} value={a.id}>{a.symbol} · {classLabel(a.tax_category)}</option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label className="field-label">Action</label>
                <select value={txType} onChange={(e) => setTxType(e.target.value as "buy" | "sell" | "dividend" | "interest")}>
                  <option value="buy">Buy</option>
                  <option value="sell">Sell</option>
                  <option value="dividend">Dividend</option>
                  <option value="interest">Interest</option>
                </select>
              </div>
              <div className="field">
                <label className="field-label">Date</label>
                <input type="date" value={txDate} onChange={(e) => setTxDate(e.target.value)} />
              </div>
            </div>
            <div className="field-grid">
              <div className="field">
                <label className="field-label">Qty</label>
                <input type="number" step="any" value={qty} onChange={(e) => setQty(e.target.value)} placeholder="1" />
              </div>
              <div className="field">
                <label className="field-label">Price</label>
                <input type="number" step="any" value={unitPrice} onChange={(e) => setUnitPrice(e.target.value)} placeholder="0" />
              </div>
              <div className="field">
                <label className="field-label">Fees</label>
                <input type="number" step="any" value={fees} onChange={(e) => setFees(e.target.value)} placeholder="0" />
              </div>
              <div className="field">
                <label className="field-label">TDS</label>
                <input type="number" step="any" value={tds} onChange={(e) => setTds(e.target.value)} placeholder="0" />
              </div>
              <div className="field">
                <label className="field-label">&nbsp;</label>
                <button className="btn btn-sm" type="submit"><Plus size={14} /> Add</button>
              </div>
            </div>
          </form>
        </div>

        <div className="card">
          <div className="card-header">
            <h3>Tax Summary ({report.fy_start} → {report.fy_end})</h3>
            <div className="form-row">
              <div className="field" style={{ width: 110 }}>
                <label className="field-label">Region</label>
                <select value={country} onChange={(e) => setCountry(e.target.value)}>
                  <option value="IN">IN</option>
                  <option value="US">US</option>
                </select>
              </div>
              <div className="field" style={{ width: 85 }}>
                <label className="field-label">FY</label>
                <input type="number" value={fiscalYear} onChange={(e) => setFiscalYear(Number(e.target.value))} />
              </div>
              <div className="field">
                <label className="field-label">&nbsp;</label>
                <a className="btn btn-sm" href={`/api/investments/tax-export.csv?fiscal_year=${fiscalYear}&country=${country}`} download>
                  <Download size={13} /> CSV
                </a>
              </div>
            </div>
          </div>
          <div className="kpi-sub" style={{ marginBottom: 10 }}>{tax_summary.disclaimer}</div>
          <div className="list" style={{ marginBottom: 18 }}>
            <div className="list-item"><span>STCG Tax</span><strong className="mono">{mStr(tax_summary.estimated_stcg_tax)}</strong></div>
            <div className="list-item"><span>LTCG Tax</span><strong className="mono">{mStr(tax_summary.estimated_ltcg_tax)}</strong></div>
            <div className="list-item"><span>Dividend Tax</span><strong className="mono">{mStr(tax_summary.estimated_income_tax)}</strong></div>
            <div className="list-item"><span>TDS Credit</span><strong className="mono">{masked ? "***" : `-${tax_summary.tds_withheld}`}</strong></div>
          </div>

          <div className="card-header"><h3>Ledger</h3></div>
          <div className="list" style={{ maxHeight: 220, overflowY: "auto" }}>
            {txs.map((tx) => (
              <div key={tx.id} className="list-item">
                <div>
                  <span className={`badge ${tx.tx_type === "buy" ? "accent" : tx.tx_type === "sell" ? "amber" : "green"}`}>
                    {tx.tx_type.toUpperCase()}
                  </span>{" "}
                  <strong>{tx.symbol}</strong> <span className="badge">{classLabel(tx.tax_category)}</span>{" "}
                  · <span className="mono">{masked ? "**** @ ******" : `${tx.quantity} @ ${tx.unit_price}`}</span>
                  <div className="kpi-sub">{tx.tx_date} · fees {masked ? "***" : tx.fees}</div>
                </div>
                <button className="btn btn-danger btn-sm" onClick={() => api.deleteTransaction(tx.id).then(() => { void load(); onChanged(); })}>
                  <Trash2 size={13} />
                </button>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Explainable Rebalance Plan Pop-Up Modal */}
      {rebModalOpen && rebResult && (
        <div className="modal-backdrop" onClick={() => setRebModalOpen(false)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="card-header">
              <div>
                <h2 style={{ margin: 0 }}><PieChart size={17} color="var(--cyan)" /> Zero-Tax Rebalance Plan Explained</h2>
                <span className="kpi-sub">Deploy new cash to underweight classes without selling (₹0 STCG/LTCG tax)</span>
              </div>
              <button type="button" className="btn-icon" onClick={() => setRebModalOpen(false)} aria-label="Close">
                <X size={16} />
              </button>
            </div>

            <div className="grid-3" style={{ marginBottom: 14 }}>
              <div className="list-item" style={{ flexDirection: "column", alignItems: "flex-start" }}>
                <span className="kpi-label">Current Portfolio</span>
                <strong className="mono">{mStr(rebResult.current_total)}</strong>
              </div>
              <div className="list-item" style={{ flexDirection: "column", alignItems: "flex-start" }}>
                <span className="kpi-label">+ New Surplus</span>
                <strong className="mono" style={{ color: "var(--cyan-text)" }}>{mStr(rebResult.new_surplus)}</strong>
              </div>
              <div className="list-item" style={{ flexDirection: "column", alignItems: "flex-start" }}>
                <span className="kpi-label">= Projected Total</span>
                <strong className="mono" style={{ color: "var(--green-text)" }}>{mStr(rebResult.projected_total)}</strong>
              </div>
            </div>

            <div className="cat-menu-panel" style={{ marginBottom: 14 }}>
              <div className="field-label" style={{ marginBottom: 4 }}>How This Was Calculated</div>
              <div className="kpi-sub">
                1. For each asset class, Target Value = Projected Total × Target %.<br />
                2. Classes below target have a Shortfall; overweight classes stay untouched (no taxable selling).<br />
                3. Your surplus ({mStr(rebResult.new_surplus)}) is split proportionally across shortfall classes to minimize drift.
              </div>
            </div>

            <div className="list" style={{ marginBottom: 16 }}>
              {rebResult.rows.map((r) => (
                <div key={r.tax_category} className="list-item" style={{ flexDirection: "column", alignItems: "stretch", gap: 6 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
                    <span style={{ display: "inline-flex", alignItems: "center", gap: 7, fontWeight: 700 }}>
                      <span className="dot" style={{ background: classColor(r.tax_category) }} />
                      {classLabel(r.tax_category)}
                      <span className={`badge ${r.status === "underweight" ? "amber" : r.status === "overweight" ? "red" : "green"}`}>
                        {r.status.replace("_", " ")}
                      </span>
                    </span>
                    <span className={`badge ${r.recommended_buy > 0 ? "green" : ""}`}>
                      Recommended Buy: <strong className="mono">{mStr(r.recommended_buy)}</strong>
                    </span>
                  </div>
                  <div className="mono kpi-sub" style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 8 }}>
                    <span>Before: {r.current_pct}% ({mStr(r.current_value)})</span>
                    <span>After: {r.post_rebalance_pct}% (Target {r.target_pct}%)</span>
                  </div>
                  <div className="progress-track">
                    <div
                      className="progress-fill"
                      style={{ width: `${Math.min(100, r.post_rebalance_pct)}%`, background: classColor(r.tax_category) }}
                    />
                  </div>
                </div>
              ))}
            </div>

            <div style={{ display: "flex", justifyContent: "flex-end" }}>
              <button type="button" className="btn btn-sm" onClick={() => setRebModalOpen(false)}>
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
