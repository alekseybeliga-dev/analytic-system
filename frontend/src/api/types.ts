// Types mirror docs/contracts/api.md (frozen Wave 1 API contract).
// All monetary amounts are integer minor units (kopecks) with the `_minor` suffix.

export type Marketplace = 'ozon' | 'wb';
export type MarketplaceFilter = 'all' | Marketplace;

export interface Period {
  date_from: string;
  date_to: string;
}

export interface AnalyticsMetrics {
  gross_revenue_minor: number;
  returns_minor: number;
  net_revenue_minor: number;
  cogs_minor: number;
  marketplace_fees_minor: number;
  contribution_profit_minor: number;
  margin_pct: number;
  units_sold_gross: number;
  units_returned: number;
  units_sold_net: number;
  return_rate_pct: number;
  stock_qty: number;
  turnover_days: number | null;
}

export interface ProductMetrics extends AnalyticsMetrics {
  product_id: string;
  internal_sku: string;
  product_name: string;
  brand: string;
  category: string;
  marketplaces: Marketplace[];
}

export interface ProductsResponse {
  period: Period;
  currency: string;
  items: ProductMetrics[];
  total: number;
}

export type ProductSortField =
  | 'contribution_profit_minor'
  | 'net_revenue_minor'
  | 'margin_pct'
  | 'return_rate_pct'
  | 'units_sold_net'
  | 'turnover_days'
  | 'internal_sku';

export type SortOrder = 'asc' | 'desc';

export interface ProductsQuery {
  date_from?: string;
  date_to?: string;
  account_id?: string;
  marketplace?: Marketplace;
  sort?: ProductSortField;
  order?: SortOrder;
  limit?: number;
  offset?: number;
}

export interface ProductDetailSummary extends AnalyticsMetrics {}

export interface ProductInfo {
  id: string;
  internal_sku: string;
  name: string;
  brand: string;
  category: string;
}

export interface MarketplaceBreakdown {
  marketplace: Marketplace;
  account_id: string;
  account_name: string;
  gross_revenue_minor: number;
  returns_minor: number;
  net_revenue_minor: number;
  cogs_minor: number;
  marketplace_fees_minor: number;
  contribution_profit_minor: number;
  margin_pct: number;
  units_sold_gross: number;
  units_returned: number;
  units_sold_net: number;
  return_rate_pct: number;
}

export interface DailyPoint {
  date: string;
  gross_revenue_minor: number;
  returns_minor: number;
  net_revenue_minor: number;
  cogs_minor: number;
  marketplace_fees_minor: number;
  contribution_profit_minor: number;
  units_sold_net: number;
}

export interface FeeBreakdownItem {
  category: string;
  amount_minor: number;
}

export interface ProductDetailResponse {
  product: ProductInfo;
  period: Period;
  currency: string;
  summary: ProductDetailSummary;
  by_marketplace: MarketplaceBreakdown[];
  daily: DailyPoint[];
  fee_breakdown: FeeBreakdownItem[];
}

export interface SyncRequest {
  marketplace?: Marketplace | null;
  as_of?: string;
}

export interface SyncRunStats {
  raw_events?: number;
  products?: number;
  listings?: number;
  orders?: number;
  order_items?: number;
  returns?: number;
  finance_operations?: number;
  purchase_receipts?: number;
  purchase_receipt_lines?: number;
  stock_snapshots?: number;
  [key: string]: number | undefined;
}

export interface SyncRunResult {
  sync_run_id: string;
  account_id: string;
  marketplace: Marketplace;
  status: string;
  error_text?: string | null;
  stats?: SyncRunStats;
}

export interface SyncResponse {
  status: string;
  as_of: string;
  runs: SyncRunResult[];
}
