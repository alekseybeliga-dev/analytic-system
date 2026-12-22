import type { AnalyticsMetrics, ProductMetrics } from '../api/types';

export interface KpiData {
  net_revenue_minor: number;
  returns_minor: number;
  contribution_profit_minor: number;
  margin_pct: number;
  units_sold_gross: number;
  units_returned: number;
  return_rate_pct: number;
  stock_qty: number;
}

export function kpiFromMetrics(metrics: AnalyticsMetrics): KpiData {
  return {
    net_revenue_minor: metrics.net_revenue_minor,
    returns_minor: metrics.returns_minor,
    contribution_profit_minor: metrics.contribution_profit_minor,
    margin_pct: metrics.margin_pct,
    units_sold_gross: metrics.units_sold_gross,
    units_returned: metrics.units_returned,
    return_rate_pct: metrics.return_rate_pct,
    stock_qty: metrics.stock_qty,
  };
}

/** Aggregates KPIs over the currently visible product rows (current selection). */
export function aggregateProducts(items: ProductMetrics[]): KpiData {
  let netRevenue = 0;
  let returnsMinor = 0;
  let contribution = 0;
  let unitsGross = 0;
  let unitsReturned = 0;
  let stock = 0;

  for (const item of items) {
    netRevenue += item.net_revenue_minor;
    returnsMinor += item.returns_minor;
    contribution += item.contribution_profit_minor;
    unitsGross += item.units_sold_gross;
    unitsReturned += item.units_returned;
    stock += item.stock_qty;
  }

  return {
    net_revenue_minor: netRevenue,
    returns_minor: returnsMinor,
    contribution_profit_minor: contribution,
    margin_pct: netRevenue !== 0 ? (contribution / netRevenue) * 100 : 0,
    units_sold_gross: unitsGross,
    units_returned: unitsReturned,
    return_rate_pct: unitsGross > 0 ? (unitsReturned / unitsGross) * 100 : 0,
    stock_qty: stock,
  };
}

/** Products with a return rate at or above this threshold are highlighted. */
export const HIGH_RETURN_RATE_PCT = 10;
