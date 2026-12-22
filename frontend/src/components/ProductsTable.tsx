import type {
  Period,
  ProductMetrics,
  ProductSortField,
  SortOrder,
} from '../api/types';
import { HIGH_RETURN_RATE_PCT } from '../utils/metrics';
import {
  formatInt,
  formatPct,
  formatRubFromMinor,
  formatTurnoverDays,
} from '../utils/format';
import { formatDateRu } from '../utils/date';
import { ChevronRightIcon } from './Icons';
import { MarketplaceBadges } from './MarketplaceBadge';

interface ProductsTableProps {
  items: ProductMetrics[];
  total: number;
  period: Period;
  sort: ProductSortField;
  order: SortOrder;
  onSortChange: (field: ProductSortField) => void;
  onSelect: (productId: string) => void;
}

interface Column {
  id: string;
  label: string;
  sortField?: ProductSortField;
  align?: 'left' | 'right';
  title?: string;
}

const COLUMNS: Column[] = [
  { id: 'sku', label: 'SKU', sortField: 'internal_sku', align: 'left' },
  { id: 'product', label: 'Товар', align: 'left' },
  { id: 'marketplaces', label: 'Маркетплейсы', align: 'left' },
  {
    id: 'net_revenue',
    label: 'Чистая выручка',
    sortField: 'net_revenue_minor',
    align: 'right',
    title: 'Выручка за вычетом возвратов, ₽',
  },
  {
    id: 'contribution',
    label: 'Маржинальный вклад',
    sortField: 'contribution_profit_minor',
    align: 'right',
    title: 'Чистая выручка − себестоимость − комиссии и расходы МП, ₽',
  },
  {
    id: 'margin',
    label: 'Маржинальность',
    sortField: 'margin_pct',
    align: 'right',
    title: 'Маржинальный вклад / чистая выручка, %',
  },
  {
    id: 'units_net',
    label: 'Продажи net, шт',
    sortField: 'units_sold_net',
    align: 'right',
    title: 'Продано штук за вычетом возвратов',
  },
  {
    id: 'returns',
    label: 'Возвраты, %',
    sortField: 'return_rate_pct',
    align: 'right',
    title: 'Доля возвратов от проданных штук; ≥ 10 % выделяется цветом',
  },
  {
    id: 'stock',
    label: 'Остаток, шт',
    align: 'right',
    title: 'Остаток на складах на конец периода',
  },
  {
    id: 'turnover',
    label: 'Оборачиваемость',
    sortField: 'turnover_days',
    align: 'right',
    title: 'Запас в днях продаж; «—» — если продажи net ≤ 0',
  },
];

export function ProductsTable({
  items,
  total,
  period,
  sort,
  order,
  onSortChange,
  onSelect,
}: ProductsTableProps) {
  return (
    <section className="card table-card" aria-label="Таблица товаров">
      <div className="table-card__head">
        <div>
          <h2 className="section-title">Товары</h2>
          <p className="section-subtitle">
            Показано {items.length} из {total} · {formatDateRu(period.date_from)} —{' '}
            {formatDateRu(period.date_to)} · сортировка выполняется на сервере
          </p>
        </div>
        <span className="table-hint">Нажмите на строку, чтобы открыть детализацию</span>
      </div>

      <div className="table-scroll">
        <table className="products-table">
          <thead>
            <tr>
              {COLUMNS.map((column) => {
                const active = Boolean(column.sortField && column.sortField === sort);
                const ariaSort = column.sortField
                  ? active
                    ? order === 'asc'
                      ? 'ascending'
                      : 'descending'
                    : 'none'
                  : undefined;
                return (
                  <th
                    key={column.id}
                    scope="col"
                    className={`th th--${column.align ?? 'left'}`}
                    aria-sort={ariaSort}
                    title={column.title}
                  >
                    {column.sortField ? (
                      <button
                        type="button"
                        className={`th-sort${active ? ' th-sort--active' : ''}`}
                        onClick={() => onSortChange(column.sortField as ProductSortField)}
                        title={`Сортировать по «${column.label}»`}
                      >
                        <span>{column.label}</span>
                        <span
                          className={`sort-indicator${active ? ' sort-indicator--active' : ''}`}
                          aria-hidden="true"
                        >
                          {active ? (order === 'asc' ? '▲' : '▼') : '↕'}
                        </span>
                      </button>
                    ) : (
                      column.label
                    )}
                  </th>
                );
              })}
              <th scope="col" className="th th--chevron">
                <span className="sr-only">Открыть детализацию</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {items.map((item) => {
              const negativeProfit = item.contribution_profit_minor < 0;
              const negativeMargin = item.margin_pct < 0;
              const highReturns = item.return_rate_pct >= HIGH_RETURN_RATE_PCT;
              const marginPillClass = negativeMargin
                ? 'pill--danger'
                : item.net_revenue_minor > 0 && item.margin_pct >= 20
                  ? 'pill--success'
                  : 'pill--neutral';

              return (
                <tr
                  key={item.product_id}
                  className={`product-row${negativeProfit ? ' product-row--negative' : ''}`}
                  tabIndex={0}
                  onClick={() => onSelect(item.product_id)}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter' || event.key === ' ') {
                      event.preventDefault();
                      onSelect(item.product_id);
                    }
                  }}
                  aria-label={`Открыть детализацию товара ${item.product_name}, ${item.internal_sku}`}
                >
                  <td>
                    <span className="sku-chip">{item.internal_sku}</span>
                  </td>
                  <td>
                    <div className="product-cell">
                      <span className="product-cell__name">{item.product_name}</span>
                      <span className="product-cell__meta">
                        {[item.brand, item.category].filter(Boolean).join(' · ')}
                      </span>
                    </div>
                  </td>
                  <td>
                    <MarketplaceBadges marketplaces={item.marketplaces} />
                  </td>
                  <td className="num">{formatRubFromMinor(item.net_revenue_minor)}</td>
                  <td className={`num${negativeProfit ? ' text-negative' : ''}`}>
                    {formatRubFromMinor(item.contribution_profit_minor)}
                  </td>
                  <td className="num">
                    <span className={`pill ${marginPillClass}`}>{formatPct(item.margin_pct)}</span>
                  </td>
                  <td className="num">{formatInt(item.units_sold_net)}</td>
                  <td className="num">
                    {highReturns ? (
                      <span className="pill pill--warn" title="Высокая доля возвратов (≥ 10 %)">
                        {formatPct(item.return_rate_pct)}
                      </span>
                    ) : (
                      <span className={item.return_rate_pct > 0 ? undefined : 'muted'}>
                        {formatPct(item.return_rate_pct)}
                      </span>
                    )}
                  </td>
                  <td className="num">{formatInt(item.stock_qty)}</td>
                  <td className={`num${item.turnover_days === null ? ' muted' : ''}`}>
                    {formatTurnoverDays(item.turnover_days)}
                  </td>
                  <td className="row-chevron" aria-hidden="true">
                    <ChevronRightIcon width={16} height={16} />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
