export interface NutritionTargets {
  bmr: number;
  tdee: number;
  goal: string;
  delta_kcal: number;
  required_calories: number;
  protein_target_g: number;
  fat_target_g: number;
  carbs_target_g: number;
}

export interface UserProfile {
  id: string;
  display_name: string;
  age: number;
  sex: string;
  height_cm: number;
  weight_kg: number;
  activity_level: string;
  fitness_goal: string;
  target_delta_kcal: number;
  currency: string;
  tax_country: string;
  fiscal_year_start_month: number;
  consistency_targets: {
    calorie_tolerance_pct?: number;
    min_task_pct?: number;
  };
  bot_secret: string;
  avatar_data: string;
  bio: string;
  occupation: string;
  city: string;
  target_weight_kg: number | null;
  daily_water_liters: number;
  sleep_target_hours: number;
  daily_steps_goal: number;
  risk_profile: string;
  monthly_income: number;
  cash_balance: number;
  expense_limit: number;
  savings_target: number;
  investment_target: number;
  auth_lock_enabled?: number | boolean;
  bmi: number;
  bmi_category: string;
  nutrition_targets: NutritionTargets;
}

export interface AuthUser {
  id: string;
  username: string;
  email: string;
  created_at?: string;
}

export interface AuthSessionInfo {
  id_prefix: string;
  created_at: string;
  expires_at: string;
  is_current: boolean;
}

export interface AuthStatus {
  has_accounts: boolean;
  lock_enabled: boolean;
  authenticated: boolean;
  user: AuthUser | null;
  session_expires_at?: string | null;
  active_sessions?: number;
}

export interface PlannerItem {
  id: string;
  title: string;
  notes: string;
  status: "pending" | "done" | "snoozed";
  priority: "low" | "medium" | "high";
  due_date: string | null;
  start_at: string | null;
  end_at: string | null;
  is_event: boolean;
  recurrence_rule: "daily" | "weekly" | "monthly" | null;
  tags: string[];
  billable: boolean;
  completed_at: string | null;
}

export interface HolidayItem {
  id: string;
  holiday_date: string;
  name: string;
  holiday_type: "national" | "festival" | "observance" | "personal";
  notes: string;
  source: "builtin" | "custom";
}

export interface WeirdFieldDef {
  key: string;
  label: string;
  type: "text" | "number" | "rating" | "boolean";
}

export interface WeirdTracker {
  id: string;
  name: string;
  description: string;
  icon: string;
  fields_schema: WeirdFieldDef[];
  encrypt_entries: boolean;
  pinned: boolean;
}

export interface WeirdEntry {
  id: string;
  tracker_id: string | null;
  entry_date: string;
  title: string;
  payload: Record<string, unknown>;
  is_encrypted: boolean;
  tags: string[];
  created_at: string;
}

export interface FitnessLog {
  id: string;
  log_date: string;
  log_type: "intake" | "workout";
  name: string;
  calories: number;
  protein_g: number;
  carbs_g: number;
  fat_g: number;
  duration_min: number;
  notes: string;
}

export interface FoodPreset {
  id: string;
  name: string;
  calories: number;
  protein_g: number;
  carbs_g: number;
  fat_g: number;
  serving_label: string;
  source?: string;
}

export interface FitnessSummary {
  date: string;
  targets: NutritionTargets;
  calories_in: number;
  calories_burned: number;
  net_calories: number;
  remaining_calories: number;
  on_target: boolean;
  macros_in: {
    protein_g: number;
    carbs_g: number;
    fat_g: number;
  };
  intake_logs: FitnessLog[];
  workout_logs: FitnessLog[];
}

export interface Asset {
  id: string;
  symbol: string;
  name: string;
  tax_category: string;
  currency: string;
  manual_price: number | null;
  last_price: number | null;
  fd_interest_rate?: number | null;
  fd_tenure_months?: number | null;
  fd_compounding?: "quarterly" | "annually" | null;
}

export interface FdDetails {
  principal: number;
  interest_rate_pct: number;
  tenure_months: number;
  compounding: "quarterly" | "annually";
  compounding_n: number;
  deposit_date: string;
  maturity_date: string;
  accrued_amount: number;
  accrued_interest: number;
  maturity_amount: number;
  maturity_interest: number;
}

export interface Holding {
  asset_id: string;
  symbol: string;
  name: string;
  tax_category: string;
  quantity: number;
  avg_cost: number;
  cost_basis: number;
  current_price: number;
  price_source: "manual" | "live" | "last_tx" | "fd_formula";
  last_price_at: string | null;
  needs_price_update: boolean;
  fd_details?: FdDetails | null;
  fd_interest_rate?: number | null;
  fd_tenure_months?: number | null;
  fd_compounding?: "quarterly" | "annually" | null;
  market_value: number;
  unrealized_pnl: number;
  unrealized_pnl_pct: number;
}

export interface ClassAllocation {
  tax_category: string;
  market_value: number;
  cost_basis: number;
  unrealized_pnl: number;
  holdings_count: number;
  allocation_pct: number;
}

export interface HarvestingAlert {
  symbol: string;
  tax_category: string;
  quantity: number;
  avg_cost: number;
  current_price: number;
  unrealized_loss: number;
}

export interface PortfolioReport {
  fiscal_year: number;
  fy_start: string;
  fy_end: string;
  country_code: string;
  assets: Asset[];
  portfolio: {
    total_market_value: number;
    total_cost_basis: number;
    total_unrealized_pnl: number;
    holdings: Holding[];
    allocation_by_class: ClassAllocation[];
    harvesting_alerts: HarvestingAlert[];
    prices_needed: string[];
  };
  tax_summary: {
    disclaimer: string;
    realized_stcg: number;
    realized_ltcg: number;
    dividend_and_interest: number;
    tds_withheld: number;
    estimated_stcg_tax: number;
    estimated_ltcg_tax: number;
    estimated_income_tax: number;
    net_estimated_tax: number;
    realized_events: Array<{
      symbol: string;
      tax_category: string;
      buy_date: string;
      sell_date: string;
      holding_days: number;
      gain_type: string;
      quantity: number;
      cost_basis: number;
      proceeds: number;
      gain: number;
    }>;
  };
}

export interface WishlistItem {
  id: string;
  title: string;
  category: "purchase" | "trip" | "stock" | "experience" | "other";
  priority: "low" | "medium" | "high";
  status: "active" | "ready" | "fulfilled";
  estimated_cost: number;
  saved_amount: number;
  symbol: string;
  target_buy_price: number | null;
  current_market_price: number | null;
  last_price_at: string | null;
  target_date: string | null;
  url: string;
  tags: string[];
  notes: string;
  cooling_off_days: number;
  remaining_needed: number;
  funded_pct: number;
  cooling_days_left: number;
  affordable_now: boolean;
  months_to_fund: number | null;
  pct_away_from_target: number | null;
  buy_zone_hit: boolean;
  created_at: string;
}

export interface WishlistResponse {
  currency: string;
  cash_balance: number;
  monthly_surplus: number;
  items: WishlistItem[];
  summary: {
    active_count: number;
    fulfilled_count: number;
    buy_zone_alerts: number;
    total_target_cost: number;
    total_saved: number;
    overall_funded_pct: number;
    by_category: Array<{
      category: string;
      count: number;
      cost: number;
      saved: number;
    }>;
  };
}

export interface StockAlert {
  id: string;
  stock_item_id: string;
  condition: "below" | "above";
  target_price: number;
  label: string;
  is_active: boolean;
  triggered: boolean;
  pct_away: number | null;
  triggered_at: string | null;
  created_at: string;
}

export interface StockWatchlistItem {
  id: string;
  watchlist_id: string;
  symbol: string;
  company_name: string;
  current_price: number | null;
  last_price_at: string | null;
  target_buy_price: number | null;
  notes: string;
  tags: string[];
  alerts: StockAlert[];
  triggered_count: number;
  created_at: string;
}

export interface StockWatchlist {
  id: string;
  name: string;
  description: string;
  color: string;
  stocks: StockWatchlistItem[];
  stock_count: number;
  triggered_count: number;
  created_at: string;
}

export interface TriggeredStockAlert {
  alert_id: string;
  watchlist_id: string;
  symbol: string;
  company_name: string;
  condition: "below" | "above";
  target_price: number;
  current_price: number | null;
  label: string;
  pct_away: number | null;
}

export interface StockWatchlistsResponse {
  currency: string;
  watchlists: StockWatchlist[];
  triggered_alerts: TriggeredStockAlert[];
  summary: {
    watchlist_count: number;
    total_stocks: number;
    total_alerts: number;
    triggered_count: number;
  };
}


export interface InvestmentTx {
  id: string;
  asset_id: string;
  symbol: string;
  tax_category: string;
  tx_type: "buy" | "sell" | "dividend" | "interest";
  quantity: number;
  unit_price: number;
  fees: number;
  tds_withheld: number;
  tx_date: string;
  notes: string;
}

export interface ConsistencyReport {
  window_days: number;
  overall_consistency_pct: number;
  active_days: number;
  fitness_consistency_pct: number;
  fitness_hit_days: number;
  fitness_logged_days: number;
  planner_consistency_pct: number;
  planner_hit_days: number;
  planner_active_days: number;
  daily_series: Array<{
    date: string;
    score: number | null;
    fitness_hit: boolean | null;
    planner_hit: boolean | null;
    weird_count?: number;
  }>;
}

export interface DashboardToday {
  date: string;
  currency: string;
  fitness: {
    required_calories: number;
    calories_in: number;
    calories_burned: number;
    remaining_calories: number;
  };
  planner: {
    date: string;
    tasks_today: PlannerItem[];
    events_today: PlannerItem[];
    overdue: PlannerItem[];
    backlog: PlannerItem[];
  };
  weird: {
    today_entries: WeirdEntry[];
    pinned_trackers: WeirdTracker[];
  };
  investments: {
    portfolio_value: number;
  };
  wealth: {
    portfolio_value: number;
    cash_balance: number;
    total_assets: number;
    total_loans: number;
    net_worth: number;
  };
  expenses: {
    today_spent: number;
    month_spent: number;
    month_limit: number;
    month_limit_pct: number;
    month_invested: number;
    investment_target: number;
    estimated_savings: number;
    savings_target: number;
    velocity?: SafeToSpendVelocity;
  };
  consistency_30d: ConsistencyReport;
}

export interface SafeToSpendVelocity {
  configured: boolean;
  ceiling_source: string;
  budget_ceiling: number;
  spent_so_far: number;
  upcoming_emis: number;
  upcoming_emi_items: Array<{ name: string; emi_amount: number; due_date: string }>;
  headroom: number;
  days_remaining: number;
  is_weekend_today: boolean;
  weekend_weight: number;
  avg_weekday_hist: number;
  avg_weekend_hist: number;
  base_daily_safe: number;
  safe_today: number;
  pace_status: "on_track" | "caution" | "over_budget" | "unconfigured";
}

export interface SellSimulationResponse {
  symbol: string;
  tax_category: string;
  country_code: string;
  sell_date: string;
  quantity: number;
  sell_price: number;
  total_proceeds: number;
  total_cost_basis: number;
  total_gain: number;
  stcg_gain: number;
  ltcg_gain: number;
  exemption_remaining: number;
  estimated_tax_today: number;
  estimated_tax_if_waited: number;
  tax_savings_if_waited: number;
  recommended_wait_date: string | null;
  days_to_wait: number;
  lots: Array<{
    buy_date: string;
    quantity: number;
    unit_cost: number;
    cost_basis: number;
    proceeds: number;
    gain: number;
    holding_days: number;
    gain_type: "STCG" | "LTCG";
    days_until_ltcg: number | null;
    ltcg_unlock_date: string | null;
  }>;
}

export interface RebalancePlanResponse {
  current_total: number;
  new_surplus: number;
  projected_total: number;
  rows: Array<{
    tax_category: string;
    current_value: number;
    current_pct: number;
    target_pct: number;
    drift_pct: number;
    recommended_buy: number;
    post_rebalance_value: number;
    post_rebalance_pct: number;
    status: "underweight" | "overweight" | "on_target";
  }>;
}

export interface AnomaliesResponse {
  window_days: number;
  tracked_expenses: number;
  anomalies: Array<{
    id: string;
    kind: string;
    severity: "high" | "medium";
    title: string;
    detail: string;
    metric_value: number;
  }>;
  repeating_charges: Array<{
    category: string;
    notes: string;
    amount: number;
    occurrences: number;
    months_count: number;
    last_date: string;
    annualized_cost: number;
  }>;
}

export interface CopilotResponse {
  intent: string;
  query: string;
  answer: string;
  metrics: Array<{ label: string; value: string }>;
  chart: Array<{ label: string; value: number }>;
}

export interface ExpenseCategory {
  id: string;
  name: string;
  color: string;
}

export interface ExpenseItem {
  id: string;
  spend_date: string;
  amount: number;
  category: string;
  tags: string[];
  notes: string;
}

export interface LoanItem {
  id: string;
  name: string;
  lender: string;
  principal_amount: number;
  outstanding_amount: number;
  interest_rate: number;
  emi_amount: number;
  due_date: string | null;
  notes: string;
}

export interface ExpenseSummary {
  timeframe: "weekly" | "monthly" | "yearly";
  period_start: string;
  period_end: string;
  total_spent: number;
  expense_count: number;
  avg_per_day: number;
  by_category: Array<{
    category: string;
    color: string;
    total_amount: number;
    count: number;
    share_pct: number;
  }>;
  top_categories: Array<{
    category: string;
    color: string;
    total_amount: number;
    count: number;
    share_pct: number;
    prev_month_amount: number;
    yearly_amount: number;
    mom_delta: number;
    mom_pct: number | null;
  }>;
  top_expenses: ExpenseItem[];
  comparisons: {
    current_month_label: string;
    current_month_total: number;
    previous_month_label: string;
    previous_month_total: number;
    mom_delta: number;
    mom_delta_pct: number | null;
    current_year: number;
    current_year_total: number;
    previous_year: number;
    previous_year_total: number;
    yoy_delta: number;
    yoy_delta_pct: number | null;
    year_monthly_avg: number;
    month_vs_year_avg_delta: number;
    month_vs_year_avg_pct: number | null;
  };
  by_tag: Array<{
    tag: string;
    total_amount: number;
    count: number;
  }>;
  trend_series: Array<{
    label: string;
    date?: string;
    amount: number;
  }>;
  expenses: ExpenseItem[];
  velocity: SafeToSpendVelocity;
  targets: {
    monthly_income: number;
    cash_balance: number;
    expense_limit: number;
    savings_target: number;
    investment_target: number;
    period_limit: number;
    limit_remaining: number;
    limit_used_pct: number;
    period_invested: number;
    period_investment_target: number;
    investment_progress_pct: number;
    period_income: number;
    estimated_savings: number;
    period_savings_target: number;
    savings_progress_pct: number;
    total_loans_outstanding: number;
  };
}

export interface WishlistItem {
  id: string;
  title: string;
  category: "purchase" | "trip" | "stock" | "experience" | "other";
  priority: "low" | "medium" | "high";
  status: "active" | "ready" | "fulfilled";
  estimated_cost: number;
  saved_amount: number;
  symbol: string;
  target_buy_price: number | null;
  current_market_price: number | null;
  last_price_at: string | null;
  target_date: string | null;
  url: string;
  tags: string[];
  notes: string;
  cooling_off_days: number;
  remaining_needed: number;
  funded_pct: number;
  cooling_days_left: number;
  affordable_now: boolean;
  months_to_fund: number | null;
  pct_away_from_target: number | null;
  buy_zone_hit: boolean;
  created_at: string;
}

export interface WishlistResponse {
  currency: string;
  cash_balance: number;
  monthly_surplus: number;
  items: WishlistItem[];
  summary: {
    active_count: number;
    fulfilled_count: number;
    buy_zone_alerts: number;
    total_target_cost: number;
    total_saved: number;
    overall_funded_pct: number;
    by_category: Array<{
      category: string;
      count: number;
      cost: number;
      saved: number;
    }>;
  };
}

export interface StockAlert {
  id: string;
  stock_item_id: string;
  condition: "below" | "above";
  target_price: number;
  label: string;
  is_active: boolean;
  triggered: boolean;
  pct_away: number | null;
  triggered_at: string | null;
  created_at: string;
}

export interface StockWatchlistItem {
  id: string;
  watchlist_id: string;
  symbol: string;
  company_name: string;
  current_price: number | null;
  last_price_at: string | null;
  target_buy_price: number | null;
  notes: string;
  tags: string[];
  alerts: StockAlert[];
  triggered_count: number;
  created_at: string;
}

export interface StockWatchlist {
  id: string;
  name: string;
  description: string;
  color: string;
  stocks: StockWatchlistItem[];
  stock_count: number;
  triggered_count: number;
  created_at: string;
}

export interface TriggeredStockAlert {
  alert_id: string;
  watchlist_id: string;
  symbol: string;
  company_name: string;
  condition: "below" | "above";
  target_price: number;
  current_price: number | null;
  label: string;
  pct_away: number | null;
}

export interface StockWatchlistsResponse {
  currency: string;
  watchlists: StockWatchlist[];
  triggered_alerts: TriggeredStockAlert[];
  summary: {
    watchlist_count: number;
    total_stocks: number;
    total_alerts: number;
    triggered_count: number;
  };
}


export interface WeeklyReview {
  id: string;
  week_start: string;
  week_end: string;
  reflection_notes: string;
  summary: {
    consistency_7d_pct: number;
    tasks_due: number;
    tasks_done: number;
    task_completion_pct: number;
    fitness_logged_days: number;
    fitness_hit_days: number;
    avg_calories_in: number;
    avg_calories_required: number;
    weird_entries_count: number;
    top_weird_tags: Array<{ tag: string; count: number }>;
    portfolio_start_value: number;
    portfolio_end_value: number;
    portfolio_delta: number;
    highlights: string[];
  };
}

export interface WishlistItem {
  id: string;
  title: string;
  category: "purchase" | "trip" | "stock" | "experience" | "other";
  priority: "low" | "medium" | "high";
  status: "active" | "ready" | "fulfilled";
  estimated_cost: number;
  saved_amount: number;
  symbol: string;
  target_buy_price: number | null;
  current_market_price: number | null;
  last_price_at: string | null;
  target_date: string | null;
  url: string;
  tags: string[];
  notes: string;
  cooling_off_days: number;
  remaining_needed: number;
  funded_pct: number;
  cooling_days_left: number;
  affordable_now: boolean;
  months_to_fund: number | null;
  pct_away_from_target: number | null;
  buy_zone_hit: boolean;
  created_at: string;
}

export interface WishlistResponse {
  currency: string;
  cash_balance: number;
  monthly_surplus: number;
  items: WishlistItem[];
  summary: {
    active_count: number;
    fulfilled_count: number;
    buy_zone_alerts: number;
    total_target_cost: number;
    total_saved: number;
    overall_funded_pct: number;
    by_category: Array<{
      category: string;
      count: number;
      cost: number;
      saved: number;
    }>;
  };
}

export interface StockAlert {
  id: string;
  stock_item_id: string;
  condition: "below" | "above";
  target_price: number;
  label: string;
  is_active: boolean;
  triggered: boolean;
  pct_away: number | null;
  triggered_at: string | null;
  created_at: string;
}

export interface StockWatchlistItem {
  id: string;
  watchlist_id: string;
  symbol: string;
  company_name: string;
  current_price: number | null;
  last_price_at: string | null;
  target_buy_price: number | null;
  notes: string;
  tags: string[];
  alerts: StockAlert[];
  triggered_count: number;
  created_at: string;
}

export interface StockWatchlist {
  id: string;
  name: string;
  description: string;
  color: string;
  stocks: StockWatchlistItem[];
  stock_count: number;
  triggered_count: number;
  created_at: string;
}

export interface TriggeredStockAlert {
  alert_id: string;
  watchlist_id: string;
  symbol: string;
  company_name: string;
  condition: "below" | "above";
  target_price: number;
  current_price: number | null;
  label: string;
  pct_away: number | null;
}

export interface StockWatchlistsResponse {
  currency: string;
  watchlists: StockWatchlist[];
  triggered_alerts: TriggeredStockAlert[];
  summary: {
    watchlist_count: number;
    total_stocks: number;
    total_alerts: number;
    triggered_count: number;
  };
}


export interface CorrelationResponse {
  window_days: number;
  tracked_days: number;
  data_sufficiency: "sufficient" | "building";
  insights: Array<{
    id: string;
    title: string;
    detail: string;
    impact: "high" | "medium";
    sample_days: number;
  }>;
}
