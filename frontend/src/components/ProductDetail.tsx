import { useEffect, useState } from 'react';
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { fetchProductDetail } from '../api/client';
import { ApiError, getErrorMessage, isAbortError } from '../api/errors';
import type {
  DailyPoint,
  FeeBreakdownItem,
  MarketplaceBreakdown,
  ProductDetailResponse,
} from '../api/types';
import type { Filters } from '../types';
import {
  feeCategoryLabel,
  formatAxisRub,
  formatInt,
  formatPct,
  formatRubFromMinor,
} from '../utils/format';
import { formatDateRu, formatDateShortRu } from '../utils/date';
import { HIGH_RETURN_RATE_PCT, kpiFromMetrics } from '../utils/metrics';
import { ArrowLeftIcon } from './Icons';
import { KpiCards } from './KpiCards';
import { MarketplaceBadge, MarketplaceBadges } from './MarketplaceBadge';
import { DetailSkeleton, EmptyState, ErrorState, Spinner } from './States';

interface ProductDetailProps {
  productId: string;
  filters: Filters;
  reloadKey: number;
  onBack: () => void;
}

function isZeroSummary(summary: ProductDetailResponse['summary']): boolean {
  return (
    summary.gross_revenue_minor === 0 &&
    summary.returns_minor === 0 &&
    summary.net_revenue_minor === 0 &&
    summary.cogs_minor === 0 &&
    summary.marketplace_fees_minor === 0 &&
    summary.contribution_profit_minor === 0 &&
    summary.units_sold_gross === 0 &&
    summary.units_returned === 0 &&
    summary.units_sold_net === 0
  );
}

export function ProductDetail({ productId, filters, reloadKey, onBack }: ProductDetailProps) {
  const [detail, setDetail] = useState<ProductDetailResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ message: string; status: number | null } | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let cancelled = false;
    setLoading(true);
    setError(null);
    setDetail((prev) => (prev && prev.product.id === productId ? prev : null));

    fetchProductDetail(
      productId,
      { date_from: filters.date_from, date_to: filters.date_to },
      controller.signal,
    )
      .then((response) => {
        if (cancelled) return;
        setDetail(response);
        setLoading(false);
      })
      .catch((err) => {
        if (cancelled || isAbortError(err)) return;
        setDetail(null);
        setError({
          message: getErrorMessage(err),
          status: err instanceof ApiError ? err.status : null,
        });
        setLoading(false);
      });

    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [productId, filters.date_from, filters.date_to, reloadKey, attempt]);

  return (
    <div className="detail">
      <button type="button" className="back-link" onClick={onBack}>
        <ArrowLeftIcon width={16} height={16} />
        К списку товаров
      </button>

      {error ? (
        <ErrorState
          title={
            error.status === 404
              ? 'Товар не найден'
              : error.status === 403
                ? 'Нет доступа к детализации товара'
                : 'Не удалось загрузить детализацию товара'
          }
          message={error.message}
          onRetry={() => setAttempt((value) => value + 1)}
        >
          <button type="button" className="btn btn--ghost" onClick={onBack}>
            К списку товаров
          </button>
        </ErrorState>
      ) : !detail ? (
        <DetailSkeleton />
      ) : (
        <DetailContent detail={detail} loading={loading} onBack={onBack} />
      )}
    </div>
  );
}

function DetailContent({
  detail,
  loading,
  onBack,
}: {
  detail: ProductDetailResponse;
  loading: boolean;
  onBack: () => void;
}) {
  const { product, period, summary, daily, by_marketplace, fee_breakdown } = detail;
  const kpi = kpiFromMetrics(summary);
  const marketplaces = Array.from(new Set(by_marketplace.map((row) => row.marketplace)));
  const noData =
    isZeroSummary(summary) &&
    daily.length === 0 &&
    by_marketplace.length === 0 &&
    fee_breakdown.length === 0;

  return (
    <>
      {loading && (
        <div className="refresh-indicator" role="status">
          <Spinner /> Обновляем данные…
        </div>
      )}
      <div className={loading ? 'detail-content is-loading' : 'detail-content'} aria-busy={loading}>
        <section className="card detail-head">
          <div className="detail-head__main">
            <div className="detail-head__meta">
              <span className="sku-chip">{product.internal_sku}</span>
              {marketplaces.length > 0 && <MarketplaceBadges marketplaces={marketplaces} />}
            </div>
            <h2 className="detail-head__title">{product.name}</h2>
            <p className="detail-head__sub">
              {[product.brand, product.category].filter(Boolean).join(' · ')}
              {' · '}
              Период: {formatDateRu(period.date_from)} — {formatDateRu(period.date_to)}
            </p>
          </div>
        </section>

        <KpiCards kpi={kpi} stockHint="Остаток по товару на конец периода" />

        {noData ? (
          <section className="card">
            <EmptyState
              title="Нет активности за выбранный период"
              description={`За период ${formatDateRu(period.date_from)} — ${formatDateRu(period.date_to)} у товара нет продаж, возвратов и начислений.${
                summary.stock_qty > 0
                  ? ` На складах числится ${formatInt(summary.stock_qty)} шт.`
                  : ''
              }`}
              actionLabel="К списку товаров"
              onAction={onBack}
            />
          </section>
        ) : (
          <>
            <div className="detail-grid">
              <section className="card chart-card">
                <div className="card-head">
                  <div>
                    <h2 className="section-title">Динамика по дням</h2>
                    <p className="section-subtitle">
                      Чистая выручка и маржинальный вклад, ₽ · дней с активностью:{' '}
                      {daily.length}
                    </p>
                  </div>
                </div>
                {daily.length > 0 ? (
                  <DailyChart data={daily} />
                ) : (
                  <div className="placeholder-box">Нет продаж по дням за выбранный период</div>
                )}
              </section>

              <section className="card fee-card">
                <h2 className="section-title">Структура расходов</h2>
                <p className="section-subtitle">Комиссии и удержания маркетплейсов, ₽</p>
                {fee_breakdown.length > 0 ? (
                  <FeeBreakdown
                    items={fee_breakdown}
                    totalFeesMinor={summary.marketplace_fees_minor}
                  />
                ) : (
                  <div className="placeholder-box">Начислений за период нет</div>
                )}
              </section>
            </div>

            <section className="card">
              <h2 className="section-title">Разбивка по маркетплейсам</h2>
              <p className="section-subtitle">Показатели по аккаунтам маркетплейсов за период</p>
              {by_marketplace.length > 0 ? (
                <MarketplaceTable rows={by_marketplace} />
              ) : (
                <div className="placeholder-box">Нет данных по маркетплейсам</div>
              )}
            </section>
          </>
        )}
      </div>
    </>
  );
}

function DailyChart({ data }: { data: DailyPoint[] }) {
  const chartData = data.map((point) => ({
    date: point.date,
    netRevenue: point.net_revenue_minor / 100,
    contribution: point.contribution_profit_minor / 100,
  }));
  const showDots = chartData.length <= 31;

  return (
    <div
      className="chart-wrap"
      role="img"
      aria-label="График чистой выручки и маржинального вклада по дням"
    >
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={chartData} margin={{ top: 12, right: 12, left: 0, bottom: 0 }}>
          <defs>
            <linearGradient id="netRevenueGradient" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#3454d1" stopOpacity={0.95} />
              <stop offset="100%" stopColor="#3454d1" stopOpacity={0.55} />
            </linearGradient>
          </defs>
          <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e7ebf3" />
          <XAxis
            dataKey="date"
            tickFormatter={(value) => formatDateShortRu(String(value))}
            tick={{ fontSize: 11, fill: '#667085' }}
            tickLine={false}
            axisLine={{ stroke: '#e4e8f0' }}
            minTickGap={24}
            interval="preserveStartEnd"
          />
          <YAxis
            tickFormatter={(value) => formatAxisRub(Number(value))}
            tick={{ fontSize: 11, fill: '#667085' }}
            tickLine={false}
            axisLine={false}
            width={76}
          />
          <Tooltip
            cursor={{ fill: 'rgba(52, 84, 209, 0.06)' }}
            contentStyle={{
              borderRadius: 12,
              border: '1px solid #e4e8f0',
              boxShadow: '0 10px 28px rgba(16, 24, 40, 0.12)',
              fontSize: 13,
            }}
            labelStyle={{ color: '#101828', fontWeight: 600, marginBottom: 4 }}
            formatter={(value, name) => [
              formatRubFromMinor(Math.round(Number(value) * 100)),
              name === 'netRevenue' ? 'Чистая выручка' : 'Маржинальный вклад',
            ]}
            labelFormatter={(label) => formatDateRu(String(label))}
          />
          <Legend
            wrapperStyle={{ fontSize: 12, paddingTop: 8 }}
            formatter={(value) =>
              value === 'netRevenue' ? 'Чистая выручка' : 'Маржинальный вклад'
            }
          />
          <Bar
            dataKey="netRevenue"
            name="netRevenue"
            fill="url(#netRevenueGradient)"
            radius={[4, 4, 0, 0]}
            maxBarSize={30}
          />
          <Line
            dataKey="contribution"
            name="contribution"
            type="monotone"
            stroke="#0e9f6e"
            strokeWidth={2.5}
            dot={showDots ? { r: 2.5, fill: '#0e9f6e', strokeWidth: 0 } : false}
            activeDot={{ r: 4 }}
          />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}

function FeeBreakdown({
  items,
  totalFeesMinor,
}: {
  items: FeeBreakdownItem[];
  totalFeesMinor: number;
}) {
  const total = items.reduce((sum, item) => sum + item.amount_minor, 0);
  const maxAbs = Math.max(...items.map((item) => Math.abs(item.amount_minor)), 1);

  return (
    <div className="fee-breakdown">
      <ul className="fee-list">
        {items.map((item) => {
          const width = Math.max(4, Math.round((Math.abs(item.amount_minor) / maxAbs) * 100));
          const share = total !== 0 ? (item.amount_minor / total) * 100 : 0;
          return (
            <li key={item.category} className="fee-item">
              <div className="fee-item__top">
                <span className="fee-item__label">{feeCategoryLabel(item.category)}</span>
                <span
                  className={`fee-item__amount${item.amount_minor < 0 ? ' text-positive' : ''}`}
                >
                  {formatRubFromMinor(item.amount_minor)}
                </span>
              </div>
              <div className="fee-item__bar" aria-hidden="true">
                <span
                  className={`fee-item__fill${item.amount_minor < 0 ? ' fee-item__fill--compensation' : ''}`}
                  style={{ width: `${width}%` }}
                />
              </div>
              <div className="fee-item__share">{formatPct(share)} от расходов</div>
            </li>
          );
        })}
      </ul>
      <div className="fee-total">
        <span>Итого комиссии и расходы</span>
        <strong>{formatRubFromMinor(totalFeesMinor)}</strong>
      </div>
    </div>
  );
}

function MarketplaceTable({ rows }: { rows: MarketplaceBreakdown[] }) {
  return (
    <div className="table-scroll">
      <table className="products-table marketplace-table">
        <thead>
          <tr>
            <th scope="col" className="th th--left">
              Маркетплейс
            </th>
            <th scope="col" className="th th--right">
              Чистая выручка
            </th>
            <th scope="col" className="th th--right">
              Маржинальный вклад
            </th>
            <th scope="col" className="th th--right">
              Маржинальность
            </th>
            <th scope="col" className="th th--right">
              Продажи net, шт
            </th>
            <th scope="col" className="th th--right">
              Возвраты, %
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => {
            const marginPillClass =
              row.margin_pct < 0
                ? 'pill--danger'
                : row.margin_pct >= 20
                  ? 'pill--success'
                  : 'pill--neutral';
            return (
              <tr key={`${row.marketplace}-${row.account_id}`}>
                <td>
                  <div className="mp-cell">
                    <MarketplaceBadge marketplace={row.marketplace} />
                    <span className="mp-cell__account">{row.account_name}</span>
                  </div>
                </td>
                <td className="num">{formatRubFromMinor(row.net_revenue_minor)}</td>
                <td
                  className={`num${row.contribution_profit_minor < 0 ? ' text-negative' : ''}`}
                >
                  {formatRubFromMinor(row.contribution_profit_minor)}
                </td>
                <td className="num">
                  <span className={`pill ${marginPillClass}`}>{formatPct(row.margin_pct)}</span>
                </td>
                <td className="num">{formatInt(row.units_sold_net)}</td>
                <td className="num">
                  {row.return_rate_pct >= HIGH_RETURN_RATE_PCT ? (
                    <span className="pill pill--warn">{formatPct(row.return_rate_pct)}</span>
                  ) : (
                    formatPct(row.return_rate_pct)
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
