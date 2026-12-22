// Formatting helpers. All money values arrive from the API in minor units (kopecks).

const rubFormatter = new Intl.NumberFormat('ru-RU', {
  style: 'currency',
  currency: 'RUB',
  maximumFractionDigits: 0,
});

const rubWithKopecksFormatter = new Intl.NumberFormat('ru-RU', {
  style: 'currency',
  currency: 'RUB',
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

const pctFormatter = new Intl.NumberFormat('ru-RU', {
  maximumFractionDigits: 2,
});

const intFormatter = new Intl.NumberFormat('ru-RU', {
  maximumFractionDigits: 0,
});

const turnoverFormatter = new Intl.NumberFormat('ru-RU', {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});

function isFiniteNumber(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value);
}

/** 95000 -> "950 ₽" (whole rubles, unified across the dashboard). */
export function formatRubFromMinor(minor: number | null | undefined): string {
  if (!isFiniteNumber(minor)) return '—';
  const normalized = Object.is(minor, -0) ? 0 : minor;
  return rubFormatter.format(normalized / 100);
}

/** 95050 -> "950,50 ₽" (used in tooltips for precise values). */
export function formatRubPreciseFromMinor(minor: number | null | undefined): string {
  if (!isFiniteNumber(minor)) return '—';
  const normalized = Object.is(minor, -0) ? 0 : minor;
  return rubWithKopecksFormatter.format(normalized / 100);
}

/** 42.11 -> "42,11 %" */
export function formatPct(value: number | null | undefined): string {
  if (!isFiniteNumber(value)) return '—';
  return `${pctFormatter.format(Object.is(value, -0) ? 0 : value)} %`;
}

/** 9 -> "9" */
export function formatInt(value: number | null | undefined): string {
  if (!isFiniteNumber(value)) return '—';
  return intFormatter.format(Math.round(value));
}

/** 66.7 -> "66,7 дн.", null -> "—" */
export function formatTurnoverDays(value: number | null | undefined): string {
  if (!isFiniteNumber(value)) return '—';
  return `${turnoverFormatter.format(value)} дн.`;
}

/** Compact ruble formatter for chart axes: 95000 -> "950 ₽", 1250000 -> "12,5 тыс. ₽"? */
export function formatAxisRub(amountRub: number): string {
  if (!isFiniteNumber(amountRub)) return '';
  const abs = Math.abs(amountRub);
  if (abs >= 1_000_000) {
    return `${new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 1 }).format(amountRub / 1_000_000)} млн ₽`;
  }
  if (abs >= 1_000) {
    return `${new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 0 }).format(amountRub / 1_000)} тыс. ₽`;
  }
  return `${intFormatter.format(amountRub)} ₽`;
}

export function marketplaceLabel(marketplace: string): string {
  switch (marketplace) {
    case 'ozon':
      return 'Ozon';
    case 'wb':
      return 'WB';
    default:
      return marketplace;
  }
}

const FEE_CATEGORY_LABELS: Record<string, string> = {
  commission: 'Комиссия маркетплейса',
  logistics: 'Логистика и доставка',
  advertising: 'Реклама и продвижение',
  acquiring: 'Эквайринг',
  storage: 'Хранение',
  penalty: 'Штрафы и удержания',
  compensation: 'Компенсации',
  other: 'Прочие расходы',
};

export function feeCategoryLabel(category: string): string {
  return FEE_CATEGORY_LABELS[category] ?? category;
}
