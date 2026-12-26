export type KpiTotals = {
  orders: number;
  units: number;
  revenue: string;
  profit: string;
  outcome_count: number;
  late_count: number;
  late_shipping_rate: string | null;
};

export type KpiSlice = KpiTotals & {
  market: string;
  shipping_mode: string;
};

export type KpiResponse = {
  snapshot_at: string;
  run_id: number;
  silver_fingerprint: string;
  market: string | null;
  shipping_mode: string | null;
  totals: KpiTotals;
  slices: KpiSlice[];
};

export type ChartModeRow = {
  shipping_mode: string;
  orders: number;
  units: number;
  revenue: string;
  profit: string;
  outcome_count: number;
  late_count: number;
  late_shipping_rate: string | null;
  avg_scheduled_days: string | null;
  avg_real_days: string | null;
  duration_count: number;
  slower_count: number;
  equal_count: number;
  faster_count: number;
};

export type ChartMarketModeRow = {
  market: string;
  shipping_mode: string;
  orders: number;
  units: number;
  revenue: string;
  profit: string;
  outcome_count: number;
  late_count: number;
  late_shipping_rate: string | null;
};

export type ChartMonthRow = {
  month_start: string;
  month_end: string;
  orders: number;
  units: number;
  revenue: string;
  profit: string;
  outcome_count: number;
  late_count: number;
  late_shipping_rate: string | null;
};

export type ChartRegionRow = {
  order_region: string;
  orders: number;
  units: number;
  revenue: string;
  profit: string;
  outcome_count: number;
  late_count: number;
  late_shipping_rate: string | null;
};

export type ChartQuery = {
  market?: string;
  shippingMode?: string;
  orderRegion?: string;
  orderStatus?: string;
  dateFrom?: string;
  dateTo?: string;
};

export type ChartResponse = {
  snapshot_at: string;
  market: string | null;
  shipping_mode: string | null;
  order_region: string | null;
  order_status: string | null;
  date_from: string | null;
  date_to: string | null;
  snapshot_late_rate: string | null;
  totals: KpiTotals;
  late_by_mode: ChartModeRow[];
  duration_by_mode: ChartModeRow[];
  market_mode: ChartMarketModeRow[];
  monthly: ChartMonthRow[];
  by_region: ChartRegionRow[];
};

export type OrderSummary = {
  order_id: number;
  order_date: string;
  customer_id: number | null;
  order_status: string | null;
  shipping_mode: string | null;
  market: string | null;
  order_region: string | null;
  order_country: string | null;
  item_count: number;
  units: number;
  revenue: string;
  profit: string;
  days_for_shipment_scheduled: number | null;
  source_batch_id: string | null;
};

export type OrderListResponse = {
  snapshot_at: string;
  total: number;
  limit: number;
  offset: number;
  orders: OrderSummary[];
};

export type DeliveryRiskPrediction = {
  order_id: number;
  order_date: string;
  market: string | null;
  shipping_mode: string;
  revenue: string;
  risk_score: string;
  baseline_scope: string;
  baseline_outcome_count: number;
  baseline_late_count: number;
  above_threshold: boolean;
};

export type DeliveryRiskResponse = {
  snapshot_at: string;
  model_version: string;
  min_sample_size: number;
  threshold_rule: string;
  threshold_rate: string;
  total: number;
  above_threshold_total: number;
  limit: number;
  offset: number;
  predictions: DeliveryRiskPrediction[];
};

export type FilterQuery = {
  market?: string;
  shippingMode?: string;
  orderRegion?: string;
  orderStatus?: string;
  dateFrom?: string;
  dateTo?: string;
};
