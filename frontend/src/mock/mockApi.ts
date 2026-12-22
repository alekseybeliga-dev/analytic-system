// Local deterministic mock implementation of the Wave 1 API contract.
// Used only when VITE_USE_MOCKS=true (dev/demo mode). Shapes mirror docs/contracts/api.md.

import type {
  AnalyticsMetrics,
  DailyPoint,
  FeeBreakdownItem,
  Marketplace,
  MarketplaceBreakdown,
  MarketplaceFilter,
  ProductDetailResponse,
  ProductMetrics,
  ProductSortField,
  ProductsQuery,
  ProductsResponse,
  SortOrder,
  SyncRequest,
  SyncResponse,
} from '../api/types';
import { ApiError } from '../api/errors';
import {
  defaultDateRange,
  isValidISODate,
  listDates,
  periodDays,
  todayISOInMoscow,
} from '../utils/date';

const OZON_ACCOUNT_ID = 'a0000000-0000-4000-8000-000000000001';
const WB_ACCOUNT_ID = 'a0000000-0000-4000-8000-000000000002';
const OZON_ACCOUNT_NAME = 'Ozon Demo';
const WB_ACCOUNT_NAME = 'WB Demo';

interface MockProductSeed {
  id: string;
  sku: string;
  name: string;
  brand: string;
  category: string;
  priceMinor: number;
  costMinor: number;
  feeRate: number;
  dailyUnits: number;
  returnShare: number;
  stockQty: number;
  ozonShare: number;
  seed: number;
}

const CATALOG: MockProductSeed[] = [
  {
    id: '11111111-1111-4111-8111-111111111101',
    sku: 'SKU-001',
    name: 'Термокружка 500 мл',
    brand: 'EXPIM Home',
    category: 'Посуда',
    priceMinor: 129000,
    costMinor: 52000,
    feeRate: 0.18,
    dailyUnits: 2.4,
    returnShare: 0.04,
    stockQty: 140,
    ozonShare: 0.62,
    seed: 11,
  },
  {
    id: '11111111-1111-4111-8111-111111111102',
    sku: 'SKU-002',
    name: 'Бутылка для воды 750 мл',
    brand: 'EXPIM Home',
    category: 'Посуда',
    priceMinor: 99000,
    costMinor: 41000,
    feeRate: 0.17,
    dailyUnits: 3.1,
    returnShare: 0.05,
    stockQty: 210,
    ozonShare: 0.58,
    seed: 23,
  },
  {
    id: '11111111-1111-4111-8111-111111111103',
    sku: 'SKU-003',
    name: 'Ланчбокс с секциями',
    brand: 'EXPIM Home',
    category: 'Посуда',
    priceMinor: 149000,
    costMinor: 68000,
    feeRate: 0.19,
    dailyUnits: 1.9,
    returnShare: 0.06,
    stockQty: 95,
    ozonShare: 0.55,
    seed: 37,
  },
  {
    id: '11111111-1111-4111-8111-111111111104',
    sku: 'SKU-004',
    name: 'Плед флисовый 150×200',
    brand: 'EXPIM Home',
    category: 'Текстиль',
    priceMinor: 219000,
    costMinor: 96000,
    feeRate: 0.21,
    dailyUnits: 1.4,
    returnShare: 0.08,
    stockQty: 64,
    ozonShare: 0.48,
    seed: 41,
  },
  {
    id: '11111111-1111-4111-8111-111111111105',
    sku: 'SKU-005',
    name: 'Массажёр для шеи',
    brand: 'EXPIM Care',
    category: 'Здоровье',
    priceMinor: 79900,
    costMinor: 52000,
    feeRate: 0.32,
    dailyUnits: 1.7,
    returnShare: 0.35,
    stockQty: 48,
    ozonShare: 0.66,
    seed: 53,
  },
  {
    id: '11111111-1111-4111-8111-111111111106',
    sku: 'SKU-006',
    name: 'Кроссовки городские',
    brand: 'EXPIM Sport',
    category: 'Обувь',
    priceMinor: 499000,
    costMinor: 265000,
    feeRate: 0.24,
    dailyUnits: 1.2,
    returnShare: 0.26,
    stockQty: 36,
    ozonShare: 0.72,
    seed: 67,
  },
  {
    id: '11111111-1111-4111-8111-111111111107',
    sku: 'SKU-007',
    name: 'Футболка хлопковая базовая',
    brand: 'EXPIM Basic',
    category: 'Одежда',
    priceMinor: 129000,
    costMinor: 48000,
    feeRate: 0.22,
    dailyUnits: 4.2,
    returnShare: 0.18,
    stockQty: 320,
    ozonShare: 0.52,
    seed: 71,
  },
  {
    id: '11111111-1111-4111-8111-111111111108',
    sku: 'SKU-008',
    name: 'Рюкзак городской 20 л',
    brand: 'EXPIM Urban',
    category: 'Аксессуары',
    priceMinor: 349000,
    costMinor: 168000,
    feeRate: 0.2,
    dailyUnits: 1.1,
    returnShare: 0.07,
    stockQty: 52,
    ozonShare: 0.33,
    seed: 83,
  },
  {
    id: '11111111-1111-4111-8111-111111111109',
    sku: 'SKU-009',
    name: 'Наушники TWS EXPIM Sound',
    brand: 'EXPIM Tech',
    category: 'Электроника',
    priceMinor: 299000,
    costMinor: 172000,
    feeRate: 0.23,
    dailyUnits: 1.6,
    returnShare: 0.11,
    stockQty: 78,
    ozonShare: 0.81,
    seed: 97,
  },
  {
    id: '11111111-1111-4111-8111-111111111110',
    sku: 'SKU-010',
    name: 'Чехол для смартфона силиконовый',
    brand: 'EXPIM Tech',
    category: 'Аксессуары',
    priceMinor: 59000,
    costMinor: 21000,
    feeRate: 0.24,
    dailyUnits: 3.6,
    returnShare: 0.03,
    stockQty: 260,
    ozonShare: 0,
    seed: 101,
  },
  {
    id: '11111111-1111-4111-8111-111111111111',
    sku: 'SKU-011',
    name: 'Термос дорожный 1 л',
    brand: 'EXPIM Home',
    category: 'Посуда',
    priceMinor: 189000,
    costMinor: 84000,
    feeRate: 0.18,
    dailyUnits: 1.5,
    returnShare: 0.05,
    stockQty: 88,
    ozonShare: 0.27,
    seed: 113,
  },
  {
    id: '11111111-1111-4111-8111-111111111112',
    sku: 'SKU-012',
    name: 'Коврик для йоги EXPIM Fit',
    brand: 'EXPIM Sport',
    category: 'Спорт',
    priceMinor: 159000,
    costMinor: 62000,
    feeRate: 0.2,
    dailyUnits: 0,
    returnShare: 0,
    stockQty: 64,
    ozonShare: 0.5,
    seed: 127,
  },
];

const SORT_FIELDS: ProductSortField[] = [
  'contribution_profit_minor',
  'net_revenue_minor',
  'margin_pct',
  'return_rate_pct',
  'units_sold_net',
  'turnover_days',
  'internal_sku',
];

// ---------------------------------------------------------------------------
// Deterministic pseudo-random helpers
// ---------------------------------------------------------------------------

function hash01(seed: number, index: number): number {
  let x = Math.imul(seed + 1, 374761393) + Math.imul(index + 1, 668265263);
  x = Math.imul(x ^ (x >>> 13), 1274126177);
  x ^= x >>> 16;
  return (x >>> 0) / 4294967296;
}

function round1(value: number): number {
  return Math.round(value * 10) / 10;
}

function round2(value: number): number {
  return Math.round(value * 100) / 100;
}

function delay(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException('Aborted', 'AbortError'));
      return;
    }
    const onAbort = () => {
      clearTimeout(timer);
      reject(new DOMException('Aborted', 'AbortError'));
    };
    const timer = setTimeout(() => {
      signal?.removeEventListener('abort', onAbort);
      resolve();
    }, ms);
    signal?.addEventListener('abort', onAbort, { once: true });
  });
}

function makeUuid(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  return `mock-${Math.random().toString(16).slice(2)}-${Date.now().toString(16)}`;
}

// ---------------------------------------------------------------------------
// Period / aggregation core
// ---------------------------------------------------------------------------

function resolvePeriod(query: { date_from?: string; date_to?: string }): {
  date_from: string;
  date_to: string;
} {
  const defaults = defaultDateRange(todayISOInMoscow());
  const dateFrom = query.date_from || defaults.date_from;
  const dateTo = query.date_to || defaults.date_to;

  if (!isValidISODate(dateFrom) || !isValidISODate(dateTo)) {
    throw new ApiError('Invalid date, expected YYYY-MM-DD', 400);
  }
  if (dateFrom > dateTo) {
    throw new ApiError('date_from must be <= date_to', 400);
  }
  return { date_from: dateFrom, date_to: dateTo };
}

interface MarketDay {
  unitsGross: number;
  unitsReturned: number;
}

interface DayBundle {
  date: string;
  ozon: MarketDay;
  wb: MarketDay;
}

interface MetricsCore {
  gross: number;
  returns: number;
  net: number;
  cogs: number;
  fees: number;
  profit: number;
  unitsGross: number;
  unitsReturned: number;
  unitsNet: number;
}

const ZERO_CORE: MetricsCore = {
  gross: 0,
  returns: 0,
  net: 0,
  cogs: 0,
  fees: 0,
  profit: 0,
  unitsGross: 0,
  unitsReturned: 0,
  unitsNet: 0,
};

function marketplacesOf(seed: MockProductSeed): Marketplace[] {
  if (seed.ozonShare <= 0) return ['wb'];
  if (seed.ozonShare >= 1) return ['ozon'];
  return ['ozon', 'wb'];
}

function generateDays(seed: MockProductSeed, dateFrom: string, dateTo: string): DayBundle[] {
  const dates = listDates(dateFrom, dateTo);
  return dates.map((date, index) => {
    if (seed.dailyUnits <= 0) {
      return {
        date,
        ozon: { unitsGross: 0, unitsReturned: 0 },
        wb: { unitsGross: 0, unitsReturned: 0 },
      };
    }

    const noise = hash01(seed.seed, index + 1);
    const seasonal = 0.72 + 0.28 * Math.sin((index + seed.seed) / 4.7);
    let units = Math.round(seed.dailyUnits * seasonal * (0.35 + 1.15 * noise));
    if (noise < 0.09) units = 0; // occasional day without sales
    if (units <= 0) {
      return {
        date,
        ozon: { unitsGross: 0, unitsReturned: 0 },
        wb: { unitsGross: 0, unitsReturned: 0 },
      };
    }

    const ozonUnits = seed.ozonShare <= 0 ? 0 : Math.round(units * seed.ozonShare);
    const wbUnits = units - ozonUnits;

    const rawReturned = units * seed.returnShare;
    const returned = Math.min(
      units,
      Math.floor(rawReturned) + (hash01(seed.seed + 777, index + 1) < rawReturned % 1 ? 1 : 0),
    );

    const ozonReturned =
      units > 0 ? Math.min(ozonUnits, Math.round(returned * (ozonUnits / units))) : 0;
    const wbReturned = Math.max(0, Math.min(wbUnits, returned - ozonReturned));

    return {
      date,
      ozon: { unitsGross: ozonUnits, unitsReturned: ozonReturned },
      wb: { unitsGross: wbUnits, unitsReturned: wbReturned },
    };
  });
}

function coreFromMarketDay(day: MarketDay, seed: MockProductSeed): MetricsCore {
  const unitsGross = day.unitsGross;
  const unitsReturned = day.unitsReturned;
  if (unitsGross === 0 && unitsReturned === 0) return ZERO_CORE;

  const gross = unitsGross * seed.priceMinor;
  const returns = unitsReturned * seed.priceMinor;
  const net = gross - returns;
  const unitsNet = unitsGross - unitsReturned;
  const cogs = unitsNet * seed.costMinor;
  const fees = Math.round(gross * seed.feeRate);
  const profit = net - cogs - fees;
  return { gross, returns, net, cogs, fees, profit, unitsGross, unitsReturned, unitsNet };
}

function addCore(a: MetricsCore, b: MetricsCore): MetricsCore {
  return {
    gross: a.gross + b.gross,
    returns: a.returns + b.returns,
    net: a.net + b.net,
    cogs: a.cogs + b.cogs,
    fees: a.fees + b.fees,
    profit: a.profit + b.profit,
    unitsGross: a.unitsGross + b.unitsGross,
    unitsReturned: a.unitsReturned + b.unitsReturned,
    unitsNet: a.unitsNet + b.unitsNet,
  };
}

function aggregateDays(
  days: DayBundle[],
  marketplace: MarketplaceFilter,
  seed: MockProductSeed,
): MetricsCore {
  let total = ZERO_CORE;
  for (const day of days) {
    if (marketplace === 'ozon' || marketplace === 'all') {
      total = addCore(total, coreFromMarketDay(day.ozon, seed));
    }
    if (marketplace === 'wb' || marketplace === 'all') {
      total = addCore(total, coreFromMarketDay(day.wb, seed));
    }
  }
  return total;
}

function stockFor(seed: MockProductSeed, marketplace: MarketplaceFilter): number {
  if (marketplace === 'all') return seed.stockQty;
  const ozonStock = Math.round(seed.stockQty * seed.ozonShare);
  if (marketplace === 'ozon') return ozonStock;
  return seed.stockQty - ozonStock;
}

function marginOf(core: MetricsCore): number {
  return core.net !== 0 ? round2((core.profit / core.net) * 100) : 0;
}

function returnRateOf(core: MetricsCore): number {
  return core.unitsGross > 0 ? round2((core.unitsReturned / core.unitsGross) * 100) : 0;
}

function metricsOf(core: MetricsCore): AnalyticsMetrics {
  return {
    gross_revenue_minor: core.gross,
    returns_minor: core.returns,
    net_revenue_minor: core.net,
    cogs_minor: core.cogs,
    marketplace_fees_minor: core.fees,
    contribution_profit_minor: core.profit,
    margin_pct: marginOf(core),
    units_sold_gross: core.unitsGross,
    units_returned: core.unitsReturned,
    units_sold_net: core.unitsNet,
    return_rate_pct: returnRateOf(core),
    stock_qty: 0,
    turnover_days: null,
  };
}

function buildProductMetrics(
  seed: MockProductSeed,
  dateFrom: string,
  dateTo: string,
  marketplace: MarketplaceFilter,
): ProductMetrics {
  const days = generateDays(seed, dateFrom, dateTo);
  const core = aggregateDays(days, marketplace, seed);
  const stockQty = stockFor(seed, marketplace);
  const daysCount = Math.max(periodDays(dateFrom, dateTo), 1);
  const turnoverDays =
    core.unitsNet > 0 ? round1(stockQty / (core.unitsNet / daysCount)) : null;

  return {
    product_id: seed.id,
    internal_sku: seed.sku,
    product_name: seed.name,
    brand: seed.brand,
    category: seed.category,
    marketplaces: marketplacesOf(seed),
    ...metricsOf(core),
    stock_qty: stockQty,
    turnover_days: turnoverDays,
  };
}

// ---------------------------------------------------------------------------
// Public mock API (same signatures/semantics as the real client)
// ---------------------------------------------------------------------------

export async function mockFetchProducts(
  query: ProductsQuery,
  signal?: AbortSignal,
): Promise<ProductsResponse> {
  await delay(280, signal);
  const { date_from, date_to } = resolvePeriod(query);

  if (query.marketplace && query.marketplace !== 'ozon' && query.marketplace !== 'wb') {
    throw new ApiError("marketplace must be 'ozon' or 'wb'", 422);
  }
  const marketplace: MarketplaceFilter = query.marketplace ?? 'all';

  const sort = query.sort && SORT_FIELDS.includes(query.sort) ? query.sort : 'contribution_profit_minor';
  const order: SortOrder = query.order === 'asc' ? 'asc' : 'desc';
  const limit = Math.min(Math.max(Math.trunc(query.limit ?? 100), 1), 500);
  const offset = Math.max(Math.trunc(query.offset ?? 0), 0);

  const rows = CATALOG.map((seed) => buildProductMetrics(seed, date_from, date_to, marketplace)).filter(
    (row) => row.units_sold_gross > 0 || row.units_returned > 0 || row.stock_qty > 0,
  );

  rows.sort((a, b) => {
    const av = a[sort];
    const bv = b[sort];
    if (av === null && bv === null) return a.internal_sku.localeCompare(b.internal_sku);
    // Null turnover always goes last, regardless of sort direction.
    if (av === null) return 1;
    if (bv === null) return -1;
    let diff: number;
    if (typeof av === 'string' && typeof bv === 'string') {
      diff = av.localeCompare(bv, 'ru');
    } else {
      diff = (av as number) - (bv as number);
    }
    if (diff === 0) return a.internal_sku.localeCompare(b.internal_sku);
    return order === 'asc' ? diff : -diff;
  });

  return {
    period: { date_from, date_to },
    currency: 'RUB',
    items: rows.slice(offset, offset + limit),
    total: rows.length,
  };
}

export async function mockFetchProductDetail(
  productId: string,
  query: { date_from?: string; date_to?: string },
  signal?: AbortSignal,
): Promise<ProductDetailResponse> {
  await delay(240, signal);
  const { date_from, date_to } = resolvePeriod(query);
  const seed = CATALOG.find((item) => item.id === productId);
  if (!seed) {
    throw new ApiError('Product not found', 404);
  }

  const days = generateDays(seed, date_from, date_to);
  const totalCore = aggregateDays(days, 'all', seed);
  const stockQty = seed.stockQty;
  const daysCount = Math.max(periodDays(date_from, date_to), 1);
  const turnoverDays =
    totalCore.unitsNet > 0 ? round1(stockQty / (totalCore.unitsNet / daysCount)) : null;

  const summary: AnalyticsMetrics = {
    ...metricsOf(totalCore),
    stock_qty: stockQty,
    turnover_days: turnoverDays,
  };

  const daily: DailyPoint[] = [];
  for (const day of days) {
    const core = addCore(coreFromMarketDay(day.ozon, seed), coreFromMarketDay(day.wb, seed));
    if (core.unitsGross === 0 && core.unitsReturned === 0) continue;
    daily.push({
      date: day.date,
      gross_revenue_minor: core.gross,
      returns_minor: core.returns,
      net_revenue_minor: core.net,
      cogs_minor: core.cogs,
      marketplace_fees_minor: core.fees,
      contribution_profit_minor: core.profit,
      units_sold_net: core.unitsNet,
    });
  }

  const byMarketplace: MarketplaceBreakdown[] = [];
  const markets: Array<{ key: Marketplace; accountId: string; accountName: string }> = [
    { key: 'ozon', accountId: OZON_ACCOUNT_ID, accountName: OZON_ACCOUNT_NAME },
    { key: 'wb', accountId: WB_ACCOUNT_ID, accountName: WB_ACCOUNT_NAME },
  ];
  for (const market of markets) {
    const core = aggregateDays(days, market.key, seed);
    if (core.unitsGross === 0 && core.unitsReturned === 0 && core.fees === 0) continue;
    byMarketplace.push({
      marketplace: market.key,
      account_id: market.accountId,
      account_name: market.accountName,
      gross_revenue_minor: core.gross,
      returns_minor: core.returns,
      net_revenue_minor: core.net,
      cogs_minor: core.cogs,
      marketplace_fees_minor: core.fees,
      contribution_profit_minor: core.profit,
      margin_pct: marginOf(core),
      units_sold_gross: core.unitsGross,
      units_returned: core.unitsReturned,
      units_sold_net: core.unitsNet,
      return_rate_pct: returnRateOf(core),
    });
  }

  const feeBreakdown: FeeBreakdownItem[] = [];
  const totalFees = totalCore.fees;
  if (totalFees !== 0) {
    const shares: Array<[string, number]> = [
      ['commission', 0.58],
      ['logistics', 0.26],
      ['advertising', 0.11],
      ['acquiring', 0.05],
    ];
    let allocated = 0;
    shares.forEach(([category, share], idx) => {
      const amount = idx === shares.length - 1 ? totalFees - allocated : Math.round(totalFees * share);
      allocated += amount;
      if (amount !== 0) feeBreakdown.push({ category, amount_minor: amount });
    });
  }

  return {
    product: {
      id: seed.id,
      internal_sku: seed.sku,
      name: seed.name,
      brand: seed.brand,
      category: seed.category,
    },
    period: { date_from, date_to },
    currency: 'RUB',
    summary,
    by_marketplace: byMarketplace,
    daily,
    fee_breakdown: feeBreakdown,
  };
}

export async function mockSyncIntegrations(
  payload: SyncRequest = {},
  signal?: AbortSignal,
): Promise<SyncResponse> {
  await delay(750, signal);
  const asOf = payload.as_of && isValidISODate(payload.as_of) ? payload.as_of : todayISOInMoscow();
  const marketplaces: Marketplace[] =
    payload.marketplace === 'ozon' || payload.marketplace === 'wb'
      ? [payload.marketplace]
      : ['ozon', 'wb'];

  const runs = marketplaces.map((marketplace) => ({
    sync_run_id: makeUuid(),
    account_id: marketplace === 'ozon' ? OZON_ACCOUNT_ID : WB_ACCOUNT_ID,
    marketplace,
    status: 'completed',
    stats: {
      raw_events: marketplace === 'ozon' ? 128 : 96,
      products: 12,
      listings: marketplace === 'ozon' ? 10 : 10,
      orders: marketplace === 'ozon' ? 48 : 37,
      order_items: marketplace === 'ozon' ? 74 : 58,
      returns: marketplace === 'ozon' ? 9 : 7,
      finance_operations: marketplace === 'ozon' ? 84 : 66,
      purchase_receipts: 3,
      purchase_receipt_lines: 12,
      stock_snapshots: 100,
    },
  }));

  return { status: 'completed', as_of: asOf, runs };
}
