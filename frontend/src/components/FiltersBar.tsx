import type { MarketplaceFilter } from '../api/types';
import type { Filters } from '../types';
import {
  DATE_RANGE_PRESETS,
  addDaysISO,
  diffDaysISO,
  formatDateRu,
  todayISOInMoscow,
} from '../utils/date';

interface FiltersBarProps {
  draft: Filters;
  applied: Filters;
  onChange: (next: Filters) => void;
  onApply: () => void;
  onPreset: (days: number) => void;
  loading: boolean;
  error: string | null;
}

export function FiltersBar({
  draft,
  applied,
  onChange,
  onApply,
  onPreset,
  loading,
  error,
}: FiltersBarProps) {
  const today = todayISOInMoscow();
  const draftDays =
    draft.date_from && draft.date_to ? diffDaysISO(draft.date_from, draft.date_to) + 1 : 0;
  const datesValid =
    Boolean(draft.date_from) &&
    Boolean(draft.date_to) &&
    draft.date_from <= draft.date_to;

  const activePreset = DATE_RANGE_PRESETS.find((preset) => {
    if (applied.date_to !== today) return false;
    return applied.date_from === addDaysISO(today, -(preset.days - 1));
  });

  return (
    <section className="card filters" aria-label="Фильтры аналитики">
      <div className="filters__head">
        <div>
          <h2 className="section-title">Период и фильтры</h2>
          <p className="section-subtitle">
            {applied.date_from && applied.date_to
              ? `Текущая выборка: ${formatDateRu(applied.date_from)} — ${formatDateRu(applied.date_to)} · ${
                  applied.marketplace === 'all'
                    ? 'все маркетплейсы'
                    : applied.marketplace === 'ozon'
                      ? 'Ozon'
                      : 'Wildberries'
                }`
              : 'Выберите период и маркетплейс'}
          </p>
        </div>
        <div className="preset-group" role="group" aria-label="Быстрый выбор периода">
          {DATE_RANGE_PRESETS.map((preset) => (
            <button
              key={preset.id}
              type="button"
              className={`preset-btn${activePreset?.id === preset.id ? ' preset-btn--active' : ''}`}
              onClick={() => onPreset(preset.days)}
              aria-pressed={activePreset?.id === preset.id}
            >
              {preset.label}
            </button>
          ))}
        </div>
      </div>

      <div className="filters__row">
        <label className="field">
          <span className="field__label">Дата начала</span>
          <input
            className="field__input"
            type="date"
            value={draft.date_from}
            onChange={(event) => onChange({ ...draft, date_from: event.target.value })}
            aria-invalid={Boolean(draft.date_from && draft.date_to && draft.date_from > draft.date_to)}
          />
        </label>

        <label className="field">
          <span className="field__label">Дата окончания</span>
          <input
            className="field__input"
            type="date"
            value={draft.date_to}
            onChange={(event) => onChange({ ...draft, date_to: event.target.value })}
            aria-invalid={Boolean(draft.date_from && draft.date_to && draft.date_from > draft.date_to)}
          />
        </label>

        <label className="field field--wide">
          <span className="field__label">Маркетплейс</span>
          <select
            className="field__input"
            value={draft.marketplace}
            onChange={(event) =>
              onChange({ ...draft, marketplace: event.target.value as MarketplaceFilter })
            }
          >
            <option value="all">Все маркетплейсы</option>
            <option value="ozon">Ozon</option>
            <option value="wb">Wildberries (WB)</option>
          </select>
        </label>

        <div className="filters__apply">
          <button
            type="button"
            className="btn btn--primary"
            onClick={onApply}
            disabled={!datesValid || draftDays <= 0}
          >
            {loading ? 'Обновление…' : 'Применить'}
          </button>
        </div>
      </div>

      {error && (
        <div className="filters__error" role="alert">
          {error}
        </div>
      )}
      {!error && !datesValid && (
        <div className="filters__error" role="alert">
          {draft.date_from && draft.date_to
            ? 'Дата начала не может быть позже даты окончания.'
            : 'Укажите обе даты периода.'}
        </div>
      )}
    </section>
  );
}
