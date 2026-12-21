import { useEffect, useState, type FormEvent } from "react";
import {
  ArrowDownCircle,
  ArrowUpCircle,
  Bell,
  BellOff,
  Edit3,
  FolderPlus,
  Plus,
  RefreshCw,
  RotateCcw,
  Trash2,
  TrendingUp,
} from "lucide-react";
import { api } from "../api/client";
import type { StockWatchlistsResponse } from "../types";

interface Props {
  refreshSignal: number;
  onChanged: () => void;
  masked: boolean;
}

const WATCHLIST_COLORS = ["#10b981", "#06b6d4", "#6366f1", "#f59e0b", "#a855f7", "#f43f5e"];

function fmtPrice(val: number | null | undefined, currency: string, masked: boolean) {
  if (masked) return "******";
  if (val === null || val === undefined || !Number.isFinite(val)) return "--";
  const prefix = currency === "INR" ? "Rs " : `${currency} `;
  return `${prefix}${val.toLocaleString(undefined, { maximumFractionDigits: 2 })}`;
}

export function StockWatchlistsSection({ refreshSignal, onChanged, masked }: Props) {
  const [data, setData] = useState<StockWatchlistsResponse | null>(null);
  const [activeWlId, setActiveWlId] = useState<string>("");
  const [err, setErr] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  // New Watchlist form
  const [showNewWl, setShowNewWl] = useState(false);
  const [wlName, setWlName] = useState("");
  const [wlDesc, setWlDesc] = useState("");
  const [wlColor, setWlColor] = useState(WATCHLIST_COLORS[0]);

  // Add Stock + Initial Alert form
  const [symbol, setSymbol] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [currentPrice, setCurrentPrice] = useState("");
  const [alertCond, setAlertCond] = useState<"below" | "above">("below");
  const [alertPrice, setAlertPrice] = useState("");
  const [alertLabel, setAlertLabel] = useState("");
  const [tagsInput, setTagsInput] = useState("");
  const [notes, setNotes] = useState("");

  // Per-stock inline "+ Alert" & "Set CMP" controls
  const [alertDraftFor, setAlertDraftFor] = useState<string | null>(null);
  const [draftCond, setDraftCond] = useState<"below" | "above">("below");
  const [draftPrice, setDraftPrice] = useState("");
  const [draftLabel, setDraftLabel] = useState("");

  const [priceEditFor, setPriceEditFor] = useState<string | null>(null);
  const [priceDraft, setPriceDraft] = useState("");

  async function load() {
    try {
      const res = await api.listStockWatchlists();
      setData(res);
      setActiveWlId((prev) => {
        if (prev && res.watchlists.some((w) => w.id === prev)) return prev;
        return res.watchlists[0]?.id ?? "";
      });
      setErr(null);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to load stock watchlists");
    }
  }

  useEffect(() => {
    void load();
  }, [refreshSignal]);

  const watchlists = data?.watchlists ?? [];
  const activeWl = watchlists.find((w) => w.id === activeWlId) ?? watchlists[0] ?? null;
  const currency = data?.currency ?? "INR";

  function resetStockForm() {
    setSymbol("");
    setCompanyName("");
    setCurrentPrice("");
    setAlertCond("below");
    setAlertPrice("");
    setAlertLabel("");
    setTagsInput("");
    setNotes("");
    setErr(null);
  }

  async function handleCreateWatchlist(e: FormEvent) {
    e.preventDefault();
    if (!wlName.trim()) return;
    setErr(null);
    try {
      const created = await api.createStockWatchlist({
        name: wlName.trim(),
        description: wlDesc.trim(),
        color: wlColor,
      });
      setWlName("");
      setWlDesc("");
      setShowNewWl(false);
      setActiveWlId(created.id);
      setInfo(`Watchlist "${created.name}" created.`);
      await load();
      onChanged();
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : "Failed to create watchlist");
    }
  }

  async function handleDeleteWatchlist(id: string, name: string) {
    setErr(null);
    try {
      await api.deleteStockWatchlist(id);
      setInfo(`Watchlist "${name}" deleted.`);
      await load();
      onChanged();
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : "Could not delete watchlist");
    }
  }

  async function handleAddStock(e: FormEvent) {
    e.preventDefault();
    if (!symbol.trim()) {
      setErr("Ticker symbol is required.");
      return;
    }
    setErr(null);
    try {
      await api.addStockToWatchlist({
        watchlist_id: activeWl?.id,
        symbol: symbol.trim().toUpperCase(),
        company_name: companyName.trim() || symbol.trim().toUpperCase(),
        current_price: currentPrice ? Number(currentPrice) : null,
        alert_condition: alertCond,
        alert_price: alertPrice ? Number(alertPrice) : null,
        alert_label: alertLabel.trim(),
        tags: tagsInput
          .split(",")
          .map((t) => t.trim().replace(/^#/, ""))
          .filter(Boolean),
        notes: notes.trim(),
      });
      resetStockForm();
      setInfo(`Added to ${activeWl?.name ?? "Watchlist"}.`);
      await load();
      onChanged();
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : "Failed to add stock");
    }
  }

  async function handleRefreshPrices() {
    setRefreshing(true);
    setErr(null);
    try {
      const res = await api.refreshAllWatchlistStocks();
      setInfo(
        res.updated.length
          ? `Live prices updated: ${res.updated.join(", ")}`
          : "No tickers resolved live; use the price editor to set CMP manually.",
      );
      await load();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Price refresh failed");
    } finally {
      setRefreshing(false);
    }
  }

  async function handleSaveInlinePrice(stockId: string) {
    const val = Number(priceDraft);
    if (!Number.isFinite(val) || val <= 0) return;
    setErr(null);
    try {
      await api.updateStockWatchPrice(stockId, val);
      setPriceEditFor(null);
      setPriceDraft("");
      await load();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to update price");
    }
  }

  async function handleCreateExtraAlert(stockId: string) {
    const tgt = Number(draftPrice);
    if (!Number.isFinite(tgt) || tgt <= 0) return;
    setErr(null);
    try {
      await api.createStockAlert(stockId, {
        condition: draftCond,
        target_price: tgt,
        label: draftLabel.trim(),
      });
      setAlertDraftFor(null);
      setDraftPrice("");
      setDraftLabel("");
      await load();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to create alert");
    }
  }

  async function handleToggleAlert(alertId: string, curActive: boolean) {
    await api.toggleStockAlert(alertId, !curActive);
    await load();
  }

  async function handleDeleteAlert(alertId: string) {
    await api.deleteStockAlert(alertId);
    await load();
  }

  async function handleDeleteStock(stockId: string) {
    await api.deleteStockFromWatchlist(stockId);
    await load();
    onChanged();
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      {err && <div className="toast error">{err}</div>}
      {info && <div className="toast">{info}</div>}

      {/* Stock Watchlists Sub-Section Banner + Watchlist Manager */}
      <div className="card card-hero">
        <div className="card-header">
          <div>
            <h3>
              <TrendingUp size={17} color="var(--green)" /> Stock Watchlists &amp; Price Alerts
            </h3>
            <span className="kpi-sub">
              Dedicated equity tracker · {data?.summary.watchlist_count ?? 0} Watchlists ·{" "}
              {data?.summary.total_stocks ?? 0} Stocks · {data?.summary.total_alerts ?? 0} Alerts
            </span>
          </div>

          <div className="form-row">
            {data && data.summary.triggered_count > 0 && (
              <span className="badge green">
                <Bell size={12} /> {data.summary.triggered_count} Alert
                {data.summary.triggered_count > 1 ? "s" : ""} Triggered
              </span>
            )}
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() => setShowNewWl((s) => !s)}
            >
              <FolderPlus size={14} /> New Watchlist
            </button>
            <button
              type="button"
              className="btn btn-sm"
              onClick={handleRefreshPrices}
              disabled={refreshing}
            >
              <RefreshCw size={14} />
              {refreshing ? "Refreshing..." : "Refresh Prices"}
            </button>
          </div>
        </div>

        {/* Optional Inline Watchlist Creator */}
        {showNewWl && (
          <form onSubmit={handleCreateWatchlist} className="cat-menu-panel page-enter">
            <div className="field-grid">
              <div className="field">
                <span className="field-label">Watchlist Name</span>
                <input
                  value={wlName}
                  onChange={(e) => setWlName(e.target.value)}
                  placeholder="e.g., Core Compounders / Swings"
                  required
                />
              </div>
              <div className="field">
                <span className="field-label">Description</span>
                <input
                  value={wlDesc}
                  onChange={(e) => setWlDesc(e.target.value)}
                  placeholder="High-margin moats, Q4 targets..."
                />
              </div>
              <div className="field">
                <span className="field-label">Color</span>
                <div className="form-row" style={{ gap: 6, height: 34 }}>
                  {WATCHLIST_COLORS.map((c) => (
                    <button
                      key={c}
                      type="button"
                      onClick={() => setWlColor(c)}
                      aria-label={`Color ${c}`}
                      style={{
                        width: 22,
                        height: 22,
                        borderRadius: "50%",
                        background: c,
                        border: wlColor === c ? "2px solid var(--text)" : "1px solid transparent",
                        cursor: "pointer",
                      }}
                    />
                  ))}
                </div>
              </div>
              <div className="field">
                <span className="field-label">&nbsp;</span>
                <div className="form-row">
                  <button type="submit" className="btn btn-sm">
                    <Plus size={13} /> Create
                  </button>
                  <button
                    type="button"
                    className="btn btn-ghost btn-sm"
                    onClick={() => setShowNewWl(false)}
                  >
                    Cancel
                  </button>
                </div>
              </div>
            </div>
          </form>
        )}

        {/* Watchlist Switcher Pills */}
        <div className="form-row" style={{ gap: 8 }}>
          {watchlists.map((w) => (
            <div key={w.id} style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
              <button
                type="button"
                className={`watchlist-pill ${activeWl?.id === w.id ? "active" : ""}`}
                onClick={() => setActiveWlId(w.id)}
              >
                <span className="dot" style={{ background: w.color, width: 8, height: 8 }} />
                <span>{w.name}</span>
                <span className="badge">{w.stock_count}</span>
                {w.triggered_count > 0 && (
                  <span className="badge green">{w.triggered_count} hit</span>
                )}
              </button>
              {watchlists.length > 1 && (
                <button
                  type="button"
                  className="btn-icon"
                  style={{ width: 26, height: 26 }}
                  title={`Delete ${w.name}`}
                  onClick={() => handleDeleteWatchlist(w.id, w.name)}
                >
                  <Trash2 size={12} color="var(--muted)" />
                </button>
              )}
            </div>
          ))}
        </div>

        {/* Triggered Alerts Highlight Strip */}
        {data && data.triggered_alerts.length > 0 && (
          <div
            style={{
              display: "flex",
              flexWrap: "wrap",
              gap: 8,
              marginTop: 12,
              paddingTop: 12,
              borderTop: "1px solid var(--border)",
            }}
          >
            {data.triggered_alerts.map((ta) => (
              <button
                key={ta.alert_id}
                type="button"
                className="badge green"
                style={{ cursor: "pointer", padding: "5px 10px" }}
                onClick={() => setActiveWlId(ta.watchlist_id)}
              >
                <Bell size={12} />
                <strong>{ta.symbol}</strong>
                <span>
                  {ta.condition === "below" ? "<=" : ">="} {fmtPrice(ta.target_price, currency, masked)}
                </span>
                <span className="mono">(CMP {fmtPrice(ta.current_price, currency, masked)})</span>
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Add Stock & Alert Form + Watchlist Stocks List */}
      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <h3>
              <Plus size={16} color="var(--green)" /> Track Stock &amp; Set Alert
            </h3>
            <button type="button" className="btn btn-ghost btn-sm" onClick={resetStockForm}>
              <RotateCcw size={13} /> Reset
            </button>
          </div>

          <form onSubmit={handleAddStock} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <div className="field-grid">
              <div className="field">
                <span className="field-label">Watchlist</span>
                <select value={activeWl?.id ?? ""} onChange={(e) => setActiveWlId(e.target.value)}>
                  {watchlists.map((w) => (
                    <option key={w.id} value={w.id}>
                      {w.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <span className="field-label">Symbol</span>
                <input
                  value={symbol}
                  onChange={(e) => setSymbol(e.target.value)}
                  placeholder="INFY / TCS / AAPL"
                  required
                />
              </div>
              <div className="field">
                <span className="field-label">Company</span>
                <input
                  value={companyName}
                  onChange={(e) => setCompanyName(e.target.value)}
                  placeholder="Optional name"
                />
              </div>
              <div className="field">
                <span className="field-label">Current Price</span>
                <input
                  type="number"
                  step="0.01"
                  value={currentPrice}
                  onChange={(e) => setCurrentPrice(e.target.value)}
                  placeholder="Auto or manual"
                />
              </div>
              <div className="field">
                <span className="field-label">Alert Rule</span>
                <select
                  value={alertCond}
                  onChange={(e) => setAlertCond(e.target.value as "below" | "above")}
                >
                  <option value="below">Drop Below (&lt;=)</option>
                  <option value="above">Breakout Above (&gt;=)</option>
                </select>
              </div>
              <div className="field">
                <span className="field-label">Alert Price</span>
                <input
                  type="number"
                  step="0.01"
                  value={alertPrice}
                  onChange={(e) => setAlertPrice(e.target.value)}
                  placeholder="Target trigger"
                />
              </div>
              <div className="field">
                <span className="field-label">Alert Label</span>
                <input
                  value={alertLabel}
                  onChange={(e) => setAlertLabel(e.target.value)}
                  placeholder="Buy Dip / Breakout"
                />
              </div>
              <div className="field">
                <span className="field-label">Tags</span>
                <input
                  value={tagsInput}
                  onChange={(e) => setTagsInput(e.target.value)}
                  placeholder="moat, dividend"
                />
              </div>
              <div className="field" style={{ gridColumn: "1 / -1" }}>
                <span className="field-label">Thesis / Notes</span>
                <input
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder="Support level, PE thesis, earnings catalyst..."
                />
              </div>
            </div>

            <button type="submit" className="btn">
              <Plus size={15} /> Add Stock / Alert
            </button>
          </form>
        </div>

        <div className="card">
          <div className="card-header">
            <div>
              <h3>
                <span
                  className="dot"
                  style={{ background: activeWl?.color ?? "var(--green)", width: 10, height: 10 }}
                />
                {activeWl?.name ?? "Watchlist"} ({activeWl?.stocks.length ?? 0})
              </h3>
              {activeWl?.description && <span className="kpi-sub">{activeWl.description}</span>}
            </div>
          </div>

          <div className="list">
            {(activeWl?.stocks ?? []).map((st) => (
              <div
                key={st.id}
                className="list-item"
                style={{ flexDirection: "column", alignItems: "stretch", gap: 8 }}
              >
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "flex-start",
                    gap: 8,
                    flexWrap: "wrap",
                  }}
                >
                  <div>
                    <div style={{ display: "flex", alignItems: "center", gap: 7, flexWrap: "wrap" }}>
                      <span className="badge accent mono" style={{ fontWeight: 700 }}>
                        {st.symbol}
                      </span>
                      <strong>{st.company_name}</strong>
                      {st.triggered_count > 0 && (
                        <span className="badge green">
                          <Bell size={11} /> {st.triggered_count} Alert Hit
                        </span>
                      )}
                    </div>
                    <div className="kpi-sub" style={{ display: "flex", gap: 10, flexWrap: "wrap", marginTop: 4 }}>
                      <span className="mono">
                        CMP: <strong>{fmtPrice(st.current_price, currency, masked)}</strong>
                      </span>
                      {st.notes && <span>{st.notes}</span>}
                      {st.tags.map((t) => (
                        <span key={t} className="badge">
                          #{t}
                        </span>
                      ))}
                    </div>
                  </div>

                  <div className="form-row" style={{ gap: 5 }}>
                    <button
                      type="button"
                      className="btn btn-ghost btn-sm"
                      onClick={() => {
                        setPriceEditFor(priceEditFor === st.id ? null : st.id);
                        setPriceDraft(st.current_price !== null ? String(st.current_price) : "");
                      }}
                      title="Update CMP manually"
                    >
                      <Edit3 size={12} /> CMP
                    </button>
                    <button
                      type="button"
                      className="btn btn-ghost btn-sm"
                      onClick={() => {
                        setAlertDraftFor(alertDraftFor === st.id ? null : st.id);
                        setDraftCond("below");
                        setDraftPrice("");
                        setDraftLabel("");
                      }}
                    >
                      <Bell size={12} /> + Alert
                    </button>
                    <button
                      type="button"
                      className="btn-icon"
                      onClick={() => handleDeleteStock(st.id)}
                      title="Remove stock"
                    >
                      <Trash2 size={13} color="var(--red)" />
                    </button>
                  </div>
                </div>

                {/* Price Alerts attached to this stock */}
                {st.alerts.length > 0 && (
                  <div style={{ display: "flex", flexDirection: "column", gap: 5, paddingLeft: 4 }}>
                    {st.alerts.map((al) => (
                      <div
                        key={al.id}
                        style={{
                          display: "flex",
                          justifyContent: "space-between",
                          alignItems: "center",
                          gap: 8,
                          flexWrap: "wrap",
                          padding: "5px 9px",
                          borderRadius: 8,
                          background: al.triggered ? "var(--green-soft)" : "var(--bg-card)",
                          border: `1px solid ${al.triggered ? "var(--green)" : "var(--border)"}`,
                        }}
                      >
                        <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                          {al.condition === "below" ? (
                            <ArrowDownCircle size={13} color="var(--cyan)" />
                          ) : (
                            <ArrowUpCircle size={13} color="var(--violet)" />
                          )}
                          <span style={{ fontSize: "0.8rem", fontWeight: 600 }}>
                            {al.label || (al.condition === "below" ? "Buy Dip" : "Breakout")}
                          </span>
                          <span className="mono" style={{ fontSize: "0.8rem" }}>
                            {al.condition === "below" ? "<=" : ">="}{" "}
                            {fmtPrice(al.target_price, currency, masked)}
                          </span>
                          {al.pct_away !== null && (
                            <span className="kpi-sub mono" style={{ fontSize: "0.74rem" }}>
                              ({al.pct_away > 0 ? "+" : ""}
                              {al.pct_away}%)
                            </span>
                          )}
                          {al.triggered && <span className="badge green">TRIGGERED</span>}
                          {!al.is_active && <span className="badge">Muted</span>}
                        </div>

                        <div className="form-row" style={{ gap: 4 }}>
                          <button
                            type="button"
                            className="btn-icon"
                            style={{ width: 26, height: 26 }}
                            onClick={() => handleToggleAlert(al.id, al.is_active)}
                            title={al.is_active ? "Mute alert" : "Activate alert"}
                          >
                            {al.is_active ? <Bell size={12} /> : <BellOff size={12} />}
                          </button>
                          <button
                            type="button"
                            className="btn-icon"
                            style={{ width: 26, height: 26 }}
                            onClick={() => handleDeleteAlert(al.id)}
                            title="Delete alert"
                          >
                            <Trash2 size={12} color="var(--red)" />
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                {priceEditFor === st.id && (
                  <div className="form-row">
                    <input
                      type="number"
                      step="0.01"
                      placeholder="Current market price"
                      value={priceDraft}
                      onChange={(e) => setPriceDraft(e.target.value)}
                      style={{ maxWidth: 160 }}
                    />
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => handleSaveInlinePrice(st.id)}
                    >
                      Save Price
                    </button>
                    <button
                      type="button"
                      className="btn btn-ghost btn-sm"
                      onClick={() => setPriceEditFor(null)}
                    >
                      Cancel
                    </button>
                  </div>
                )}

                {alertDraftFor === st.id && (
                  <div className="form-row">
                    <select
                      value={draftCond}
                      onChange={(e) => setDraftCond(e.target.value as "below" | "above")}
                      style={{ width: 155 }}
                    >
                      <option value="below">Drop Below (&lt;=)</option>
                      <option value="above">Breakout (&gt;=)</option>
                    </select>
                    <input
                      type="number"
                      step="0.01"
                      placeholder="Target price"
                      value={draftPrice}
                      onChange={(e) => setDraftPrice(e.target.value)}
                      style={{ width: 120 }}
                    />
                    <input
                      placeholder="Label (opt)"
                      value={draftLabel}
                      onChange={(e) => setDraftLabel(e.target.value)}
                      style={{ width: 130 }}
                    />
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => handleCreateExtraAlert(st.id)}
                    >
                      Set Alert
                    </button>
                    <button
                      type="button"
                      className="btn btn-ghost btn-sm"
                      onClick={() => setAlertDraftFor(null)}
                    >
                      Cancel
                    </button>
                  </div>
                )}
              </div>
            ))}

            {(activeWl?.stocks.length ?? 0) === 0 && (
              <div className="kpi-sub" style={{ padding: "18px 4px" }}>
                No tickers in {activeWl?.name ?? "this watchlist"} yet. Add one on the left or capture{" "}
                <code>stock: INFY &lt;1550</code> in Quick Capture.
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
