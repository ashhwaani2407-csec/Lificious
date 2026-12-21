import { useEffect, useMemo, useState, type FormEvent } from "react";
import {
  Bookmark,
  CheckCircle2,
  Clock,
  ExternalLink,
  Eye,
  EyeOff,
  Gift,
  PiggyBank,
  Plane,
  Plus,
  RotateCcw,
  ShoppingBag,
  Sparkles,
  Trash2,
  TrendingUp,
  X,
} from "lucide-react";
import { api } from "../api/client";
import type { ExpenseCategory, WishlistItem, WishlistResponse } from "../types";
import { DonutAllocationChart, RadialGaugeRing } from "./Infographics";
import { StockWatchlistsSection } from "./StockWatchlistsSection";

interface Props {
  refreshSignal: number;
  onChanged: () => void;
  masked: boolean;
  onToggleMask: () => void;
}

const WISH_BUCKETS = [
  { id: "purchase", label: "Purchase", color: "var(--cyan)", badge: "cyan", icon: ShoppingBag },
  { id: "trip", label: "Trip", color: "var(--accent)", badge: "accent", icon: Plane },
  { id: "experience", label: "Experience", color: "var(--violet)", badge: "violet", icon: Sparkles },
  { id: "other", label: "Other", color: "var(--amber)", badge: "amber", icon: Bookmark },
] as const;

type WishBucketId = (typeof WISH_BUCKETS)[number]["id"];

function formatMoney(n: number | null | undefined, currency: string, masked: boolean) {
  if (masked) return "******";
  if (n === null || n === undefined || !Number.isFinite(n)) return "--";
  const prefix = currency === "INR" ? "Rs " : `${currency} `;
  return `${prefix}${n.toLocaleString(undefined, { maximumFractionDigits: 2 })}`;
}

function getBucketMeta(cat: string) {
  return WISH_BUCKETS.find((b) => b.id === cat) ?? WISH_BUCKETS[3];
}

export function WishlistView({ refreshSignal, onChanged, masked, onToggleMask }: Props) {
  const [subView, setSubView] = useState<"both" | "wishes" | "stocks">("both");
  const [data, setData] = useState<WishlistResponse | null>(null);
  const [expenseCats, setExpenseCats] = useState<ExpenseCategory[]>([]);
  const [filterCat, setFilterCat] = useState<string>("all");
  const [filterStatus, setFilterStatus] = useState<string>("all");
  const [search, setSearch] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);

  // Add Wish form state (non-stock items only)
  const [title, setTitle] = useState("");
  const [category, setCategory] = useState<WishBucketId>("purchase");
  const [priority, setPriority] = useState<"low" | "medium" | "high">("medium");
  const [estimatedCost, setEstimatedCost] = useState("");
  const [savedAmount, setSavedAmount] = useState("");
  const [targetDate, setTargetDate] = useState("");
  const [coolingOffDays, setCoolingOffDays] = useState("7");
  const [tagsInput, setTagsInput] = useState("");
  const [url, setUrl] = useState("");
  const [notes, setNotes] = useState("");

  // Per-item top-up & fulfill modal state
  const [topUpId, setTopUpId] = useState<string | null>(null);
  const [topUpAmt, setTopUpAmt] = useState("");
  const [fulfillTarget, setFulfillTarget] = useState<WishlistItem | null>(null);
  const [fulfillLogExpense, setFulfillLogExpense] = useState(true);
  const [fulfillCategory, setFulfillCategory] = useState("Wishlist");
  const [fulfillAmount, setFulfillAmount] = useState("");

  async function load() {
    try {
      const [wl, cats] = await Promise.all([
        api.listWishlist(filterCat, filterStatus, true),
        api.listExpenseCategories().catch(() => [] as ExpenseCategory[]),
      ]);
      setData(wl);
      setExpenseCats(cats);
      setErr(null);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to load wishlist");
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [refreshSignal, filterCat, filterStatus]);

  useEffect(() => {
    if (!fulfillTarget) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setFulfillTarget(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [fulfillTarget]);

  function resetForm() {
    setTitle("");
    setCategory("purchase");
    setPriority("medium");
    setEstimatedCost("");
    setSavedAmount("");
    setTargetDate("");
    setCoolingOffDays("7");
    setTagsInput("");
    setUrl("");
    setNotes("");
    setErr(null);
    setInfo(null);
  }

  async function handleAddWish(e: FormEvent) {
    e.preventDefault();
    if (!title.trim()) {
      setErr("Title is required.");
      return;
    }
    try {
      await api.createWish({
        title: title.trim(),
        category,
        priority,
        estimated_cost: Number(estimatedCost) || 0,
        saved_amount: Number(savedAmount) || 0,
        target_date: targetDate || null,
        url: url.trim(),
        tags: tagsInput
          .split(",")
          .map((t) => t.trim().replace(/^#/, ""))
          .filter(Boolean),
        notes: notes.trim(),
        cooling_off_days: category === "purchase" ? Math.max(0, Number(coolingOffDays) || 0) : 0,
      });
      resetForm();
      setInfo("Added to Wishes.");
      onChanged();
      await load();
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : "Failed to save wish");
    }
  }

  async function handleTopUp(id: string) {
    const amt = Number(topUpAmt);
    if (!Number.isFinite(amt) || amt <= 0) return;
    try {
      await api.addWishSavings(id, amt);
      setTopUpId(null);
      setTopUpAmt("");
      onChanged();
      await load();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Top-up failed");
    }
  }

  function openFulfillModal(item: WishlistItem) {
    setFulfillTarget(item);
    setFulfillLogExpense(item.estimated_cost > 0);
    setFulfillAmount(item.estimated_cost > 0 ? String(item.estimated_cost) : "");
    setFulfillCategory(expenseCats[0]?.name ?? "Wishlist");
  }

  async function handleConfirmFulfill(e: FormEvent) {
    e.preventDefault();
    if (!fulfillTarget) return;
    try {
      await api.fulfillWish(fulfillTarget.id, {
        log_expense: fulfillLogExpense,
        expense_category: fulfillCategory || "Wishlist",
        spend_amount: fulfillAmount ? Number(fulfillAmount) : null,
      });
      const wasExpense = fulfillLogExpense;
      setFulfillTarget(null);
      setInfo(wasExpense ? "Wish fulfilled & logged in Expense." : "Wish marked fulfilled.");
      onChanged();
      await load();
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : "Failed to fulfill wish");
    }
  }

  async function handleDelete(id: string) {
    try {
      await api.deleteWish(id);
      onChanged();
      await load();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Delete failed");
    }
  }

  const currency = data?.currency ?? "INR";

  const filteredItems = useMemo(() => {
    const list = (data?.items ?? []).filter((it) => it.category !== "stock");
    const q = search.trim().toLowerCase().replace(/^#/, "");
    if (!q) return list;
    return list.filter(
      (it) =>
        it.title.toLowerCase().includes(q) ||
        it.notes.toLowerCase().includes(q) ||
        it.tags.some((t) => t.toLowerCase().includes(q)),
    );
  }, [data?.items, search]);

  const donutSlices = useMemo(() => {
    const rows = (data?.summary.by_category ?? []).filter((r) => r.category !== "stock");
    const total = rows.reduce((s, r) => s + r.cost, 0);
    if (total <= 0) return [];
    return rows
      .filter((r) => r.cost > 0)
      .map((r) => {
        const meta = getBucketMeta(r.category);
        return {
          key: r.category,
          label: `${meta.label} (${r.count})`,
          pct: Math.round((r.cost / total) * 1000) / 10,
          valueText: formatMoney(r.cost, currency, masked),
          color: meta.color,
        };
      });
  }, [data?.summary.by_category, currency, masked]);

  return (
    <>
      {err && <div className="toast error">{err}</div>}
      {info && <div className="toast">{info}</div>}

      {/* Top Sub-Section Navigation Switch */}
      <div className="card" style={{ padding: "12px 16px" }}>
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: 12,
            flexWrap: "wrap",
          }}
        >
          <div>
            <h2 style={{ margin: 0, fontSize: "1.05rem" }}>Wishes &amp; Watchlists</h2>
            <span className="kpi-sub">
              Separated into General Wishes and dedicated Multi-Watchlist Stock Alerts
            </span>
          </div>

          <div className="form-row">
            <div className="seg-switch" style={{ width: "auto" }}>
              <button
                type="button"
                className={`seg-btn ${subView === "both" ? "active" : ""}`}
                onClick={() => setSubView("both")}
              >
                All Sub-sections
              </button>
              <button
                type="button"
                className={`seg-btn ${subView === "wishes" ? "active" : ""}`}
                onClick={() => setSubView("wishes")}
              >
                <Gift size={13} /> Wishes
              </button>
              <button
                type="button"
                className={`seg-btn ${subView === "stocks" ? "active" : ""}`}
                onClick={() => setSubView("stocks")}
              >
                <TrendingUp size={13} /> Stock Watchlists
              </button>
            </div>

            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={onToggleMask}
              title={masked ? "Show amounts" : "Mask amounts"}
            >
              {masked ? <Eye size={14} /> : <EyeOff size={14} />}
              {masked ? "Show" : "Mask"}
            </button>
          </div>
        </div>
      </div>

      {/* SUB-SECTION 1: GENERAL WISHES (Purchases, Trips, Experiences, Other) */}
      {(subView === "both" || subView === "wishes") && (
        <>
          <div className="grid-3">
            <div className="card card-hero" style={{ display: "flex", alignItems: "center", gap: 16 }}>
              <RadialGaugeRing
                percent={data?.summary.overall_funded_pct ?? 0}
                size={92}
                strokeWidth={8}
                valueText={`${Math.round(data?.summary.overall_funded_pct ?? 0)}%`}
                subLabel="Funded"
              />
              <div>
                <div className="kpi-label">Wishes Pool</div>
                <div className="kpi-val" style={{ fontSize: "1.3rem" }}>
                  {formatMoney(data?.summary.total_saved ?? 0, currency, masked)}
                </div>
                <div className="kpi-sub">
                  Target: {formatMoney(data?.summary.total_target_cost ?? 0, currency, masked)}
                </div>
              </div>
            </div>

            <div className="card">
              <div className="kpi-label">Purchasing Power</div>
              <div className="kpi-val">{formatMoney(data?.cash_balance ?? 0, currency, masked)}</div>
              <div className="kpi-sub">
                Monthly Surplus: {formatMoney(data?.monthly_surplus ?? 0, currency, masked)}
              </div>
            </div>

            <div className="card">
              <div className="kpi-label">Wishes Progress</div>
              <div className="kpi-val" style={{ fontSize: "1.4rem" }}>
                {data?.summary.active_count ?? 0} Active · {data?.summary.fulfilled_count ?? 0} Done
              </div>
              <div className="kpi-sub">Cooling-off &amp; affordability tracked</div>
            </div>
          </div>

          <div className="grid-2">
            <div className="card">
              <div className="card-header">
                <h3>
                  <PiggyBank size={16} color="var(--accent)" /> Bucket Allocation
                </h3>
              </div>
              {donutSlices.length > 0 ? (
                <DonutAllocationChart
                  slices={donutSlices}
                  centerLabel="Active Cost"
                  centerValue={formatMoney(data?.summary.total_target_cost ?? 0, currency, masked)}
                  size={146}
                />
              ) : (
                <div className="kpi-sub" style={{ padding: "24px 0" }}>
                  Add priced wishes, trips, or experiences to visualize bucket allocation.
                </div>
              )}
            </div>

            <div className="card">
              <div className="card-header">
                <h3>
                  <Gift size={16} color="var(--cyan)" /> Filter Wishes
                </h3>
              </div>

              <div className="form-row" style={{ marginBottom: 12 }}>
                <button
                  type="button"
                  className={`btn btn-sm ${filterCat === "all" ? "" : "btn-ghost"}`}
                  onClick={() => setFilterCat("all")}
                >
                  All
                </button>
                {WISH_BUCKETS.map((b) => {
                  const Icon = b.icon;
                  return (
                    <button
                      key={b.id}
                      type="button"
                      className={`btn btn-sm ${filterCat === b.id ? "" : "btn-ghost"}`}
                      onClick={() => setFilterCat(b.id)}
                    >
                      <Icon size={13} /> {b.label}
                    </button>
                  );
                })}
              </div>

              <div className="field-grid">
                <div className="field">
                  <span className="field-label">Status</span>
                  <select value={filterStatus} onChange={(e) => setFilterStatus(e.target.value)}>
                    <option value="all">All Statuses</option>
                    <option value="active">Active</option>
                    <option value="ready">Ready</option>
                    <option value="fulfilled">Fulfilled</option>
                  </select>
                </div>
                <div className="field">
                  <span className="field-label">Search</span>
                  <input
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    placeholder="Title or #tag..."
                  />
                </div>
              </div>
            </div>
          </div>

          <div className="grid-2">
            <div className="card">
              <div className="card-header">
                <h3>
                  <Plus size={16} color="var(--accent)" /> Add Wish
                </h3>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  onClick={resetForm}
                  title="Reset form"
                >
                  <RotateCcw size={13} /> Reset
                </button>
              </div>

              <form onSubmit={handleAddWish} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                <div className="field-grid">
                  <div className="field" style={{ gridColumn: "1 / -1" }}>
                    <span className="field-label">Title</span>
                    <input
                      value={title}
                      onChange={(e) => setTitle(e.target.value)}
                      placeholder="Linen Jacket / Ladakh Trip / Concert"
                    />
                  </div>

                  <div className="field">
                    <span className="field-label">Bucket</span>
                    <select value={category} onChange={(e) => setCategory(e.target.value as WishBucketId)}>
                      {WISH_BUCKETS.map((b) => (
                        <option key={b.id} value={b.id}>
                          {b.label}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="field">
                    <span className="field-label">Priority</span>
                    <select
                      value={priority}
                      onChange={(e) => setPriority(e.target.value as "low" | "medium" | "high")}
                    >
                      <option value="high">High</option>
                      <option value="medium">Medium</option>
                      <option value="low">Low</option>
                    </select>
                  </div>

                  <div className="field">
                    <span className="field-label">Cost</span>
                    <input
                      type="number"
                      step="0.01"
                      value={estimatedCost}
                      onChange={(e) => setEstimatedCost(e.target.value)}
                      placeholder="0"
                    />
                  </div>

                  <div className="field">
                    <span className="field-label">Saved</span>
                    <input
                      type="number"
                      step="0.01"
                      value={savedAmount}
                      onChange={(e) => setSavedAmount(e.target.value)}
                      placeholder="0"
                    />
                  </div>

                  <div className="field">
                    <span className="field-label">Target Date</span>
                    <input
                      type="date"
                      value={targetDate}
                      onChange={(e) => setTargetDate(e.target.value)}
                    />
                  </div>

                  {category === "purchase" && (
                    <div className="field">
                      <span className="field-label">Cool Days</span>
                      <input
                        type="number"
                        min="0"
                        max="90"
                        value={coolingOffDays}
                        onChange={(e) => setCoolingOffDays(e.target.value)}
                      />
                    </div>
                  )}

                  <div className="field">
                    <span className="field-label">Tags</span>
                    <input
                      value={tagsInput}
                      onChange={(e) => setTagsInput(e.target.value)}
                      placeholder="wardrobe, travel"
                    />
                  </div>

                  <div className="field" style={{ gridColumn: "1 / -1" }}>
                    <span className="field-label">Link / URL</span>
                    <input
                      value={url}
                      onChange={(e) => setUrl(e.target.value)}
                      placeholder="https://..."
                    />
                  </div>

                  <div className="field" style={{ gridColumn: "1 / -1" }}>
                    <span className="field-label">Notes</span>
                    <input
                      value={notes}
                      onChange={(e) => setNotes(e.target.value)}
                      placeholder="Size, itinerary, preference..."
                    />
                  </div>
                </div>

                <button type="submit" className="btn">
                  <Plus size={15} /> Save Wish
                </button>
              </form>
            </div>

            <div className="card">
              <div className="card-header">
                <h3>Wishes ({filteredItems.length})</h3>
                <span className="kpi-sub">Purchases, Trips &amp; Experiences</span>
              </div>

              <div className="list">
                {filteredItems.map((it) => {
                  const meta = getBucketMeta(it.category);
                  const BucketIcon = meta.icon;
                  return (
                    <div
                      key={it.id}
                      className="list-item"
                      style={{ flexDirection: "column", alignItems: "stretch", gap: 10 }}
                    >
                      <div
                        style={{
                          display: "flex",
                          justifyContent: "space-between",
                          alignItems: "flex-start",
                          gap: 10,
                          flexWrap: "wrap",
                        }}
                      >
                        <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                          <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                            <span className={`badge ${meta.badge}`}>
                              <BucketIcon size={12} /> {meta.label}
                            </span>
                            <strong>{it.title}</strong>
                            <span
                              className={`badge ${
                                it.priority === "high"
                                  ? "red"
                                  : it.priority === "medium"
                                    ? "amber"
                                    : ""
                              }`}
                            >
                              {it.priority}
                            </span>
                            {it.status === "ready" && <span className="badge green">Funded</span>}
                            {it.status === "fulfilled" && <span className="badge violet">Fulfilled</span>}
                            {it.cooling_days_left > 0 && (
                              <span className="badge amber">
                                <Clock size={11} /> {it.cooling_days_left}d wait
                              </span>
                            )}
                          </div>

                          <div className="kpi-sub" style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
                            {it.estimated_cost > 0 && (
                              <span className="mono">
                                Saved {formatMoney(it.saved_amount, currency, masked)} /{" "}
                                {formatMoney(it.estimated_cost, currency, masked)} ({it.funded_pct}%)
                              </span>
                            )}
                            {it.target_date && <span>Target: {it.target_date}</span>}
                            {it.status !== "fulfilled" && it.estimated_cost > 0 && (
                              <span>
                                {it.affordable_now ? (
                                  <span style={{ color: "var(--green-text)" }}>Affordable now</span>
                                ) : it.months_to_fund !== null ? (
                                  <span>~{it.months_to_fund} mo surplus</span>
                                ) : null}
                              </span>
                            )}
                          </div>

                          {(it.notes || it.tags.length > 0 || it.url) && (
                            <div className="kpi-sub" style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                              {it.notes && <span>{it.notes}</span>}
                              {it.tags.map((t) => (
                                <span key={t} className="badge">
                                  #{t}
                                </span>
                              ))}
                              {it.url && (
                                <a
                                  href={it.url}
                                  target="_blank"
                                  rel="noreferrer"
                                  className="badge cyan"
                                  style={{ textDecoration: "none" }}
                                >
                                  Link <ExternalLink size={11} />
                                </a>
                              )}
                            </div>
                          )}
                        </div>

                        <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                          {it.status !== "fulfilled" && (
                            <>
                              <button
                                type="button"
                                className="btn btn-ghost btn-sm"
                                onClick={() => {
                                  setTopUpId(topUpId === it.id ? null : it.id);
                                  setTopUpAmt("");
                                }}
                              >
                                + Save
                              </button>
                              <button
                                type="button"
                                className="btn btn-ghost btn-sm"
                                onClick={() => openFulfillModal(it)}
                              >
                                <CheckCircle2 size={13} /> Fulfill
                              </button>
                            </>
                          )}
                          <button
                            type="button"
                            className="btn-icon"
                            onClick={() => handleDelete(it.id)}
                            title="Delete wish"
                          >
                            <Trash2 size={13} color="var(--red)" />
                          </button>
                        </div>
                      </div>

                      {it.estimated_cost > 0 && (
                        <div className="progress-track">
                          <div
                            className="progress-fill"
                            style={{
                              width: `${Math.min(100, it.funded_pct)}%`,
                              background: meta.color,
                            }}
                          />
                        </div>
                      )}

                      {topUpId === it.id && (
                        <div className="form-row">
                          <input
                            type="number"
                            step="0.01"
                            placeholder="Add savings amount..."
                            value={topUpAmt}
                            onChange={(e) => setTopUpAmt(e.target.value)}
                            style={{ maxWidth: 190 }}
                          />
                          <button type="button" className="btn btn-sm" onClick={() => handleTopUp(it.id)}>
                            Apply
                          </button>
                          <button
                            type="button"
                            className="btn btn-ghost btn-sm"
                            onClick={() => setTopUpId(null)}
                          >
                            Cancel
                          </button>
                        </div>
                      )}
                    </div>
                  );
                })}

                {filteredItems.length === 0 && (
                  <div className="kpi-sub" style={{ padding: "18px 4px" }}>
                    No wishes yet matching these filters. Add purchases, trips, or experiences on
                    the left, or capture <code>wish:</code> in Quick Capture.
                  </div>
                )}
              </div>
            </div>
          </div>
        </>
      )}

      {/* SUB-SECTION 2: DEDICATED STOCK WATCHLISTS & PRICE ALERTS (COMPLETELY SEPARATED) */}
      {(subView === "both" || subView === "stocks") && (
        <StockWatchlistsSection
          refreshSignal={refreshSignal}
          onChanged={onChanged}
          masked={masked}
        />
      )}

      {/* Fulfill Modal */}
      {fulfillTarget && (
        <div className="modal-backdrop" onClick={() => setFulfillTarget(null)}>
          <div
            className="modal-card"
            style={{ maxWidth: 460 }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="card-header">
              <h3>
                <CheckCircle2 size={16} color="var(--green)" /> Fulfill Wish
              </h3>
              <button
                type="button"
                className="btn-icon"
                onClick={() => setFulfillTarget(null)}
                aria-label="Close"
              >
                <X size={15} />
              </button>
            </div>

            <form
              onSubmit={handleConfirmFulfill}
              style={{ display: "flex", flexDirection: "column", gap: 12 }}
            >
              <div>
                <strong>{fulfillTarget.title}</strong>
                {fulfillTarget.cooling_days_left > 0 && (
                  <div className="kpi-sub" style={{ color: "var(--amber-text)", marginTop: 4 }}>
                    Heads up: {fulfillTarget.cooling_days_left} day(s) left in your cooling-off window.
                  </div>
                )}
              </div>

              <label style={{ display: "flex", alignItems: "center", gap: 8, cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={fulfillLogExpense}
                  onChange={(e) => setFulfillLogExpense(e.target.checked)}
                />
                <span>Also log this spend in Expense</span>
              </label>

              {fulfillLogExpense && (
                <div className="field-grid">
                  <div className="field">
                    <span className="field-label">Category</span>
                    {expenseCats.length > 0 ? (
                      <select
                        value={fulfillCategory}
                        onChange={(e) => setFulfillCategory(e.target.value)}
                      >
                        <option value="Wishlist">Wishlist</option>
                        {expenseCats.map((c) => (
                          <option key={c.id} value={c.name}>
                            {c.name}
                          </option>
                        ))}
                      </select>
                    ) : (
                      <input
                        value={fulfillCategory}
                        onChange={(e) => setFulfillCategory(e.target.value)}
                      />
                    )}
                  </div>
                  <div className="field">
                    <span className="field-label">Spend</span>
                    <input
                      type="number"
                      step="0.01"
                      value={fulfillAmount}
                      onChange={(e) => setFulfillAmount(e.target.value)}
                    />
                  </div>
                </div>
              )}

              <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  onClick={() => setFulfillTarget(null)}
                >
                  Cancel
                </button>
                <button type="submit" className="btn btn-sm">
                  Confirm Fulfilled
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </>
  );
}
