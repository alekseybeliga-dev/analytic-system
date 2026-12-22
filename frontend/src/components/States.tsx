import type { ReactNode } from 'react';
import { AlertTriangleIcon, InboxIcon, RefreshIcon } from './Icons';

export function Spinner({ className = '' }: { className?: string }) {
  return <span className={`spinner ${className}`.trim()} aria-hidden="true" />;
}

interface ErrorStateProps {
  title?: string;
  message: string;
  onRetry: () => void;
  retryLabel?: string;
  children?: ReactNode;
}

export function ErrorState({
  title = 'Не удалось загрузить данные',
  message,
  onRetry,
  retryLabel = 'Повторить запрос',
  children,
}: ErrorStateProps) {
  return (
    <section className="card state-card state-card--error" role="alert">
      <div className="state-card__icon state-card__icon--error">
        <AlertTriangleIcon width={26} height={26} />
      </div>
      <h2 className="state-card__title">{title}</h2>
      <p className="state-card__text">{message}</p>
      <div className="state-card__actions">
        <button type="button" className="btn btn--primary" onClick={onRetry}>
          <RefreshIcon />
          {retryLabel}
        </button>
        {children}
      </div>
    </section>
  );
}

interface EmptyStateProps {
  title: string;
  description: string;
  actionLabel?: string;
  onAction?: () => void;
  secondaryLabel?: string;
  onSecondaryAction?: () => void;
  compact?: boolean;
}

export function EmptyState({
  title,
  description,
  actionLabel,
  onAction,
  secondaryLabel,
  onSecondaryAction,
  compact = false,
}: EmptyStateProps) {
  return (
    <div className={`empty-state${compact ? ' empty-state--compact' : ''}`}>
      <div className="empty-state__icon">
        <InboxIcon />
      </div>
      <div className="empty-state__title">{title}</div>
      <p className="empty-state__text">{description}</p>
      {(actionLabel && onAction) || (secondaryLabel && onSecondaryAction) ? (
        <div className="empty-state__actions">
          {actionLabel && onAction && (
            <button type="button" className="btn btn--primary" onClick={onAction}>
              {actionLabel}
            </button>
          )}
          {secondaryLabel && onSecondaryAction && (
            <button type="button" className="btn btn--ghost" onClick={onSecondaryAction}>
              {secondaryLabel}
            </button>
          )}
        </div>
      ) : null}
    </div>
  );
}

export function DashboardSkeleton() {
  return (
    <div className="dashboard" role="status" aria-live="polite" aria-busy="true">
      <span className="sr-only">Загрузка аналитики…</span>
      <div className="kpi-grid">
        {[0, 1, 2, 3, 4].map((index) => (
          <div key={index} className="kpi-card">
            <span className="skeleton skeleton--label" />
            <span className="skeleton skeleton--value" />
            <span className="skeleton skeleton--hint" />
          </div>
        ))}
      </div>
      <div className="card table-card">
        <div className="table-card__head">
          <div>
            <span className="skeleton skeleton--title" />
            <span className="skeleton skeleton--subtitle" />
          </div>
        </div>
        <div className="skeleton-table" aria-hidden="true">
          {[0, 1, 2, 3, 4, 5].map((row) => (
            <div key={row} className="skeleton-table__row">
              <span className="skeleton skeleton--cell skeleton--cell-sm" />
              <span className="skeleton skeleton--cell skeleton--cell-lg" />
              <span className="skeleton skeleton--cell skeleton--cell-md" />
              <span className="skeleton skeleton--cell skeleton--cell-md" />
              <span className="skeleton skeleton--cell skeleton--cell-md" />
              <span className="skeleton skeleton--cell skeleton--cell-sm" />
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

export function DetailSkeleton() {
  return (
    <div className="detail" role="status" aria-live="polite" aria-busy="true">
      <span className="sr-only">Загрузка детализации товара…</span>
      <div className="card detail-head">
        <div style={{ width: '100%' }}>
          <span className="skeleton skeleton--subtitle" />
          <span className="skeleton skeleton--heading" />
          <span className="skeleton skeleton--subtitle" />
        </div>
      </div>
      <div className="kpi-grid">
        {[0, 1, 2, 3, 4].map((index) => (
          <div key={index} className="kpi-card">
            <span className="skeleton skeleton--label" />
            <span className="skeleton skeleton--value" />
            <span className="skeleton skeleton--hint" />
          </div>
        ))}
      </div>
      <div className="detail-grid">
        <div className="card chart-card">
          <span className="skeleton skeleton--title" />
          <span className="skeleton skeleton--chart" />
        </div>
        <div className="card">
          <span className="skeleton skeleton--title" />
          <span className="skeleton skeleton--chart" />
        </div>
      </div>
    </div>
  );
}
