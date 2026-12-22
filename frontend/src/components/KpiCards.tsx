import type { KpiData } from '../utils/metrics';
import { HIGH_RETURN_RATE_PCT } from '../utils/metrics';
import { formatInt, formatPct, formatRubFromMinor } from '../utils/format';

interface KpiCardsProps {
  kpi: KpiData;
  stockHint?: string;
}

type KpiTone = 'default' | 'positive' | 'negative' | 'warning';

interface KpiCard {
  id: string;
  label: string;
  value: string;
  hint: string;
  tone: KpiTone;
}

export function KpiCards({ kpi, stockHint }: KpiCardsProps) {
  const negativeProfit = kpi.contribution_profit_minor < 0;
  const negativeMargin = kpi.margin_pct < 0;
  const highReturns = kpi.return_rate_pct >= HIGH_RETURN_RATE_PCT;

  const cards: KpiCard[] = [
    {
      id: 'net-revenue',
      label: 'Чистая выручка',
      value: formatRubFromMinor(kpi.net_revenue_minor),
      hint: `Возвраты: ${formatRubFromMinor(kpi.returns_minor)}`,
      tone: kpi.net_revenue_minor < 0 ? 'negative' : 'default',
    },
    {
      id: 'contribution',
      label: 'Маржинальный вклад',
      value: formatRubFromMinor(kpi.contribution_profit_minor),
      hint: negativeProfit
        ? 'Отрицательный вклад: продажи убыточны'
        : `Маржинальность: ${formatPct(kpi.margin_pct)}`,
      tone: negativeProfit ? 'negative' : kpi.contribution_profit_minor > 0 ? 'positive' : 'default',
    },
    {
      id: 'margin',
      label: 'Маржинальность',
      value: formatPct(kpi.margin_pct),
      hint: negativeMargin
        ? 'Отрицательная маржа'
        : 'Доля маржинального вклада в чистой выручке',
      tone: negativeMargin ? 'negative' : kpi.margin_pct >= 20 ? 'positive' : 'default',
    },
    {
      id: 'returns',
      label: 'Возвраты (return rate)',
      value: formatPct(kpi.return_rate_pct),
      hint: `${formatInt(kpi.units_returned)} шт возвратов из ${formatInt(kpi.units_sold_gross)} продаж`,
      tone: highReturns ? 'warning' : 'default',
    },
    {
      id: 'stock',
      label: 'Остаток на складах',
      value: `${formatInt(kpi.stock_qty)} шт`,
      hint: stockHint ?? 'Суммарно по выборке',
      tone: 'default',
    },
  ];

  return (
    <section className="kpi-grid" aria-label="Ключевые показатели выборки">
      {cards.map((card) => (
        <article key={card.id} className={`kpi-card kpi-card--${card.tone}`}>
          <div className="kpi-card__label">
            <span className="kpi-card__dot" aria-hidden="true" />
            {card.label}
          </div>
          <div className="kpi-card__value">{card.value}</div>
          <div className="kpi-card__hint">{card.hint}</div>
        </article>
      ))}
    </section>
  );
}
