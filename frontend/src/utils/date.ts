// Date helpers working with plain YYYY-MM-DD strings (no timezone drift).
// "Today" is resolved in Europe/Moscow to stay aligned with the backend defaults.

const MS_PER_DAY = 24 * 60 * 60 * 1000;

export function parseISODate(iso: string): Date {
  const [y, m, d] = iso.split('-').map(Number);
  return new Date(Date.UTC(y, (m || 1) - 1, d || 1));
}

export function formatISODate(date: Date): string {
  const y = date.getUTCFullYear();
  const m = String(date.getUTCMonth() + 1).padStart(2, '0');
  const d = String(date.getUTCDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

export function addDaysISO(iso: string, days: number): string {
  const date = parseISODate(iso);
  date.setUTCDate(date.getUTCDate() + days);
  return formatISODate(date);
}

export function diffDaysISO(from: string, to: string): number {
  return Math.round((parseISODate(to).getTime() - parseISODate(from).getTime()) / MS_PER_DAY);
}

/** Number of days in the inclusive [date_from, date_to] period. */
export function periodDays(dateFrom: string, dateTo: string): number {
  return diffDaysISO(dateFrom, dateTo) + 1;
}

/** Returns every date in the inclusive [date_from, date_to] range, ascending. */
export function listDates(dateFrom: string, dateTo: string): string[] {
  const days = diffDaysISO(dateFrom, dateTo);
  if (days < 0) return [];
  // Guard against absurdly large ranges causing a browser freeze.
  const safeDays = Math.min(days, 3660);
  const result: string[] = [];
  for (let i = 0; i <= safeDays; i += 1) {
    result.push(addDaysISO(dateFrom, i));
  }
  return result;
}

export function isValidISODate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const date = parseISODate(value);
  if (Number.isNaN(date.getTime())) return false;
  return formatISODate(date) === value;
}

/** Current date in Europe/Moscow as YYYY-MM-DD (backend default anchor). */
export function todayISOInMoscow(now: Date = new Date()): string {
  const parts = new Intl.DateTimeFormat('en-US', {
    timeZone: 'Europe/Moscow',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(now);
  const get = (type: string) => parts.find((p) => p.type === type)?.value ?? '';
  return `${get('year')}-${get('month')}-${get('day')}`;
}

/** "2026-12-22" -> "22.12.2026" */
export function formatDateRu(iso: string): string {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(iso)) return iso;
  const [y, m, d] = iso.split('-');
  return `${d}.${m}.${y}`;
}

/** "2026-12-22" -> "22.12" (compact chart labels) */
export function formatDateShortRu(iso: string): string {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(iso)) return iso;
  const [, m, d] = iso.split('-');
  return `${d}.${m}`;
}

export interface DateRangePreset {
  id: string;
  label: string;
  days: number;
}

export const DATE_RANGE_PRESETS: DateRangePreset[] = [
  { id: '7d', label: '7 дней', days: 7 },
  { id: '30d', label: '30 дней', days: 30 },
  { id: '90d', label: '90 дней', days: 90 },
];

export function defaultDateRange(today: string = todayISOInMoscow()): {
  date_from: string;
  date_to: string;
} {
  return { date_from: addDaysISO(today, -29), date_to: today };
}
