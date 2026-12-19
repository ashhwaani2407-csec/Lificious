import type {
  AnomaliesResponse,
  Asset,
  AuthSessionInfo,
  AuthStatus,
  AuthUser,
  CopilotResponse,
  CorrelationResponse,
  DashboardToday,
  ExpenseCategory,
  ExpenseItem,
  ExpenseSummary,
  FdDetails,
  FitnessLog,
  FitnessSummary,
  FoodPreset,
  HolidayItem,
  InvestmentTx,
  LoanItem,
  PlannerItem,
  PortfolioReport,
  RebalancePlanResponse,
  SellSimulationResponse,
  StockAlert,
  StockWatchlist,
  StockWatchlistItem,
  StockWatchlistsResponse,
  UserProfile,
  WishlistItem,
  WishlistResponse,
  WeeklyReview,
  WeirdEntry,
  WeirdTracker,
} from "../types";

async function apiFetch<T>(url: string, init?: RequestInit): Promise<T> {
  const token = localStorage.getItem("lifeos_auth_token");
  const authHeaders: Record<string, string> = token ? { Authorization: `Bearer ${token}` } : {};
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...authHeaders, ...(init?.headers ?? {}) },
    ...init,
  });
  if (!res.ok) {
    const errBody = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(errBody.detail || `Request failed (${res.status})`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  // Auth (integrated inside Profile)
  getAuthStatus: () => apiFetch<AuthStatus>("/api/auth/status"),
  registerAccount: (username: string, password: string, email = "") =>
    apiFetch<{ token: string; user: AuthUser }>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ username, password, email }),
    }),
  loginAccount: (username: string, password: string) =>
    apiFetch<{ token: string; user: AuthUser }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),
  logoutAccount: () => apiFetch<{ status: string }>("/api/auth/logout", { method: "POST" }),
  setAuthLock: (enabled: boolean) =>
    apiFetch<{ lock_enabled: boolean }>("/api/auth/lock", {
      method: "POST",
      body: JSON.stringify({ enabled }),
    }),
  changePassword: (current_password: string, new_password: string, revoke_other_sessions = true) =>
    apiFetch<{ status: string; revoked_other_sessions: number }>("/api/auth/change-password", {
      method: "POST",
      body: JSON.stringify({ current_password, new_password, revoke_other_sessions }),
    }),
  updateAccount: (email: string) =>
    apiFetch<{ email: string }>("/api/auth/account", {
      method: "PATCH",
      body: JSON.stringify({ email }),
    }),
  listSessions: () => apiFetch<{ sessions: AuthSessionInfo[] }>("/api/auth/sessions"),
  revokeOtherSessions: () =>
    apiFetch<{ revoked: number }>("/api/auth/sessions", { method: "DELETE" }),
  // Capture & Dashboard
  quickCapture: (text: string) =>
    apiFetch<{ module: string; action: string; record: unknown }>("/api/capture", {
      method: "POST",
      body: JSON.stringify({ text }),
    }),
  getDashboardToday: (date?: string) =>
    apiFetch<DashboardToday>(`/api/dashboard/today${date ? `?date=${encodeURIComponent(date)}` : ""}`),

  // Profile & Backup
  getProfile: () => apiFetch<UserProfile>("/api/profile"),
  updateProfile: (data: Partial<UserProfile>) =>
    apiFetch<UserProfile>("/api/profile", { method: "PUT", body: JSON.stringify(data) }),
  exportBackup: (passphrase?: string) =>
    apiFetch<Record<string, unknown>>("/api/backup/export", {
      method: "POST",
      body: JSON.stringify({ passphrase: passphrase || null }),
    }),
  restoreBackup: (bundle: Record<string, unknown>, passphrase?: string) =>
    apiFetch<{ status: string; counts: Record<string, number> }>("/api/backup/restore", {
      method: "POST",
      body: JSON.stringify({ bundle, passphrase: passphrase || null }),
    }),

  // Planner
  listPlannerItems: (start?: string, end?: string) => {
    const q = new URLSearchParams();
    if (start) q.set("start_date", start);
    if (end) q.set("end_date", end);
    const qs = q.toString();
    return apiFetch<PlannerItem[]>(`/api/planner/items${qs ? `?${qs}` : ""}`);
  },
  getPlannerToday: () => apiFetch<DashboardToday["planner"]>("/api/planner/today"),
  createPlannerItem: (data: Partial<PlannerItem>) =>
    apiFetch<PlannerItem>("/api/planner/items", { method: "POST", body: JSON.stringify(data) }),
  patchPlannerItem: (id: string, data: Partial<PlannerItem>) =>
    apiFetch<{ item: PlannerItem; next_occurrence: PlannerItem | null }>(`/api/planner/items/${id}`, {
      method: "PATCH",
      body: JSON.stringify(data),
    }),
  deletePlannerItem: (id: string) =>
    apiFetch<{ status: string }>(`/api/planner/items/${id}`, { method: "DELETE" }),
  listHolidays: (start?: string, end?: string, country?: string) => {
    const q = new URLSearchParams();
    if (start) q.set("start_date", start);
    if (end) q.set("end_date", end);
    if (country) q.set("country", country);
    const qs = q.toString();
    return apiFetch<HolidayItem[]>(`/api/planner/holidays${qs ? `?${qs}` : ""}`);
  },
  createHoliday: (data: { holiday_date: string; name: string; holiday_type: HolidayItem["holiday_type"]; notes?: string }) =>
    apiFetch<HolidayItem>("/api/planner/holidays", { method: "POST", body: JSON.stringify(data) }),
  deleteHoliday: (id: string) =>
    apiFetch<{ status: string }>(`/api/planner/holidays/${id}`, { method: "DELETE" }),

  // Fitness
  getFitnessSummary: (date?: string) =>
    apiFetch<FitnessSummary>(`/api/fitness/summary${date ? `?date=${encodeURIComponent(date)}` : ""}`),
  createFitnessLog: (data: Partial<FitnessLog>) =>
    apiFetch<FitnessLog>("/api/fitness/logs", { method: "POST", body: JSON.stringify(data) }),
  deleteFitnessLog: (id: string) =>
    apiFetch<{ status: string }>(`/api/fitness/logs/${id}`, { method: "DELETE" }),
  listFoodPresets: () => apiFetch<FoodPreset[]>("/api/fitness/presets"),
  createFoodPreset: (data: Partial<FoodPreset>) =>
    apiFetch<FoodPreset>("/api/fitness/presets", { method: "POST", body: JSON.stringify(data) }),
  logFoodPreset: (presetId: string, servings = 1) =>
    apiFetch<FitnessLog>(`/api/fitness/presets/${presetId}/log`, {
      method: "POST",
      body: JSON.stringify({ servings }),
    }),
  searchFoods: (q: string, online: boolean) =>
    apiFetch<FoodPreset[]>(`/api/fitness/food-search?q=${encodeURIComponent(q)}&online=${online}`),

  // Investments & Tax
  getPortfolio: (fiscalYear?: number, country?: string) => {
    const q = new URLSearchParams();
    if (fiscalYear) q.set("fiscal_year", String(fiscalYear));
    if (country) q.set("country", country);
    const qs = q.toString();
    return apiFetch<PortfolioReport>(`/api/investments/portfolio${qs ? `?${qs}` : ""}`);
  },
  upsertAsset: (data: Partial<Asset>) =>
    apiFetch<Asset>("/api/investments/assets", { method: "POST", body: JSON.stringify(data) }),
  updateAsset: (
    assetId: string,
    data: {
      name?: string;
      tax_category?: string;
      manual_price?: number | null;
      fd_interest_rate?: number | null;
      fd_tenure_months?: number | null;
      fd_compounding?: "quarterly" | "annually" | null;
    }
  ) =>
    apiFetch<Asset>(`/api/investments/assets/${assetId}`, { method: "PATCH", body: JSON.stringify(data) }),
  calculateFd: (principal: number, rate: number, tenureMonths: number, compounding: "quarterly" | "annually", depositDate?: string) => {
    const q = new URLSearchParams({
      principal: String(principal),
      rate: String(rate),
      tenure_months: String(tenureMonths),
      compounding,
    });
    if (depositDate) q.set("deposit_date", depositDate);
    return apiFetch<FdDetails>(`/api/investments/fd-calculate?${q.toString()}`);
  },
  refreshPrices: () =>
    apiFetch<{ updated: string[]; skipped: string[] }>("/api/investments/assets/refresh-prices", {
      method: "POST",
    }),
  listTransactions: () => apiFetch<InvestmentTx[]>("/api/investments/transactions"),
  recordTransaction: (data: Partial<InvestmentTx>) =>
    apiFetch<InvestmentTx>("/api/investments/transactions", { method: "POST", body: JSON.stringify(data) }),
  deleteTransaction: (id: string) =>
    apiFetch<{ status: string }>(`/api/investments/transactions/${id}`, { method: "DELETE" }),

  // Weird Section
  listTrackers: () => apiFetch<WeirdTracker[]>("/api/weird/trackers"),
  createTracker: (data: Partial<WeirdTracker>) =>
    apiFetch<WeirdTracker>("/api/weird/trackers", { method: "POST", body: JSON.stringify(data) }),
  listWeirdEntries: (tag?: string, q?: string) => {
    const params = new URLSearchParams();
    if (tag) params.set("tag", tag);
    if (q) params.set("q", q);
    const qs = params.toString();
    return apiFetch<WeirdEntry[]>(`/api/weird/entries${qs ? `?${qs}` : ""}`);
  },
  createWeirdEntry: (data: {
    tracker_id?: string | null;
    entry_date?: string;
    title: string;
    payload: Record<string, unknown>;
    tags: string[];
    encrypt?: boolean;
  }) => apiFetch<WeirdEntry>("/api/weird/entries", { method: "POST", body: JSON.stringify(data) }),
  deleteWeirdEntry: (id: string) =>
    apiFetch<{ status: string }>(`/api/weird/entries/${id}`, { method: "DELETE" }),

  // Intelligence & Copilot
  getCurrentWeeklyReview: () => apiFetch<WeeklyReview>("/api/intelligence/weekly-review/current"),
  saveWeeklyReflection: (id: string, reflection_notes: string) =>
    apiFetch<WeeklyReview>(`/api/intelligence/weekly-reviews/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ reflection_notes }),
    }),
  getCorrelations: (days = 30) => apiFetch<CorrelationResponse>(`/api/intelligence/correlations?days=${days}`),
  getAnomalies: (days = 90) => apiFetch<AnomaliesResponse>(`/api/intelligence/anomalies?days=${days}`),
  queryCopilot: (query: string, date?: string) =>
    apiFetch<CopilotResponse>("/api/copilot/query", {
      method: "POST",
      body: JSON.stringify({ query, date }),
    }),

  // Investments Optimizers
  simulateSell: (assetId: string, quantity: number, sellPrice: number, sellDate?: string, fees = 0) => {
    const q = new URLSearchParams({
      asset_id: assetId,
      quantity: String(quantity),
      sell_price: String(sellPrice),
      fees: String(fees),
    });
    if (sellDate) q.set("sell_date", sellDate);
    return apiFetch<SellSimulationResponse>(`/api/investments/simulate-sell?${q.toString()}`);
  },
  rebalancePlan: (targetWeights: Record<string, number>, newSurplus: number) =>
    apiFetch<RebalancePlanResponse>("/api/investments/rebalance-plan", {
      method: "POST",
      body: JSON.stringify({ target_weights: targetWeights, new_surplus: newSurplus }),
    }),

  // Expenses & Loans
  listExpenseCategories: () => apiFetch<ExpenseCategory[]>("/api/expenses/categories"),
  createExpenseCategory: (name: string, color?: string) =>
    apiFetch<ExpenseCategory>("/api/expenses/categories", { method: "POST", body: JSON.stringify({ name, color }) }),
  deleteExpenseCategory: (id: string) =>
    apiFetch<{ status: string }>(`/api/expenses/categories/${id}`, { method: "DELETE" }),
  getExpenseSummary: (timeframe: "weekly" | "monthly" | "yearly", date?: string) => {
    const q = new URLSearchParams({ timeframe });
    if (date) q.set("date", date);
    return apiFetch<ExpenseSummary>(`/api/expenses/summary?${q.toString()}`);
  },
  createExpense: (data: { spend_date?: string; amount: number; category: string; tags: string[]; notes: string }) =>
    apiFetch<ExpenseItem>("/api/expenses", { method: "POST", body: JSON.stringify(data) }),
  deleteExpense: (id: string) =>
    apiFetch<{ status: string }>(`/api/expenses/${id}`, { method: "DELETE" }),
  listLoans: () => apiFetch<LoanItem[]>("/api/expenses/loans"),
  createLoan: (data: Partial<LoanItem>) =>
    apiFetch<LoanItem>("/api/expenses/loans", { method: "POST", body: JSON.stringify(data) }),
  updateLoan: (id: string, data: Partial<LoanItem>) =>
    apiFetch<LoanItem>(`/api/expenses/loans/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  deleteLoan: (id: string) =>
    apiFetch<{ status: string }>(`/api/expenses/loans/${id}`, { method: "DELETE" }),

  // Wishlist (Purchases, Trips, Experiences, Other)
  listWishlist: (category?: string, status?: string, excludeStocks = false) => {
    const q = new URLSearchParams();
    if (category && category !== "all") q.set("category", category);
    if (status && status !== "all") q.set("status", status);
    if (excludeStocks) q.set("exclude_stocks", "true");
    const qs = q.toString();
    return apiFetch<WishlistResponse>(`/api/wishlist${qs ? `?${qs}` : ""}`);
  },
  createWish: (payload: {
    title: string;
    category: string;
    priority: string;
    estimated_cost?: number;
    saved_amount?: number;
    symbol?: string;
    target_buy_price?: number | null;
    current_market_price?: number | null;
    target_date?: string | null;
    url?: string;
    tags?: string[];
    notes?: string;
    cooling_off_days?: number;
  }) =>
    apiFetch<WishlistItem>("/api/wishlist", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateWish: (id: string, payload: Partial<WishlistItem>) =>
    apiFetch<WishlistItem>(`/api/wishlist/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  addWishSavings: (id: string, amount: number) =>
    apiFetch<WishlistItem>(`/api/wishlist/${id}/add-savings`, {
      method: "POST",
      body: JSON.stringify({ amount }),
    }),
  fulfillWish: (
    id: string,
    payload: { log_expense: boolean; expense_category: string; spend_amount?: number | null },
  ) =>
    apiFetch<{ item: WishlistItem; logged_expense: unknown }>(`/api/wishlist/${id}/fulfill`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  refreshWishStocks: () =>
    apiFetch<{ updated: string[]; skipped: string[] }>("/api/wishlist/refresh-stocks", {
      method: "POST",
    }),
  deleteWish: (id: string) =>
    apiFetch<{ status: string }>(`/api/wishlist/${id}`, {
      method: "DELETE",
    }),

  // Dedicated Stock Watchlists & Price Alerts
  listStockWatchlists: () => apiFetch<StockWatchlistsResponse>("/api/stock-watchlists"),
  createStockWatchlist: (payload: { name: string; description?: string; color?: string }) =>
    apiFetch<StockWatchlist>("/api/stock-watchlists", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteStockWatchlist: (watchlistId: string) =>
    apiFetch<{ status: string }>(`/api/stock-watchlists/${watchlistId}`, {
      method: "DELETE",
    }),
  addStockToWatchlist: (payload: {
    watchlist_id?: string;
    symbol: string;
    company_name?: string;
    current_price?: number | null;
    alert_condition?: "below" | "above";
    alert_price?: number | null;
    alert_label?: string;
    notes?: string;
    tags?: string[];
  }) =>
    apiFetch<StockWatchlistItem>("/api/stock-watchlists/stocks", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateStockWatchPrice: (stockItemId: string, currentPrice: number) =>
    apiFetch<StockWatchlistItem>(`/api/stock-watchlists/stocks/${stockItemId}/price`, {
      method: "PATCH",
      body: JSON.stringify({ current_price: currentPrice }),
    }),
  deleteStockFromWatchlist: (stockItemId: string) =>
    apiFetch<{ status: string }>(`/api/stock-watchlists/stocks/${stockItemId}`, {
      method: "DELETE",
    }),
  createStockAlert: (
    stockItemId: string,
    payload: { condition: "below" | "above"; target_price: number; label?: string },
  ) =>
    apiFetch<StockAlert>(`/api/stock-watchlists/stocks/${stockItemId}/alerts`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  toggleStockAlert: (alertId: string, isActive: boolean) =>
    apiFetch<StockAlert>(`/api/stock-watchlists/alerts/${alertId}`, {
      method: "PATCH",
      body: JSON.stringify({ is_active: isActive }),
    }),
  deleteStockAlert: (alertId: string) =>
    apiFetch<{ status: string }>(`/api/stock-watchlists/alerts/${alertId}`, {
      method: "DELETE",
    }),
  refreshAllWatchlistStocks: () =>
    apiFetch<{ updated: string[]; skipped: string[] }>("/api/stock-watchlists/refresh", {
      method: "POST",
    }),
};
