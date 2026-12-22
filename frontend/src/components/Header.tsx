import { USE_MOCKS } from '../api/client';
import { LogoMark, SyncIcon } from './Icons';

interface HeaderProps {
  syncing: boolean;
  onSync: () => void;
  updatedAt: string | null;
}

export function Header({ syncing, onSync, updatedAt }: HeaderProps) {
  return (
    <header className="hero">
      <div className="hero__main">
        <div className="hero__logo">
          <LogoMark />
        </div>
        <div className="hero__text">
          <div className="hero__eyebrow">Внутренняя система управленческой аналитики</div>
          <h1 className="hero__title">EXPIM · Аналитика эффективности товаров</h1>
          <p className="hero__subtitle">
            Чистая выручка, маржинальный вклад, возвраты, остатки и оборачиваемость товаров
            на Ozon и Wildberries — в одном срезе за выбранный период.
          </p>
        </div>
      </div>

      <div className="hero__actions">
        <div className="hero__meta">
          {USE_MOCKS && (
            <span
              className="hero__chip"
              title="Активен локальный мок-режим (VITE_USE_MOCKS=true). Production-сборка обращается к реальному /api/v1."
            >
              Демо-режим · локальные моки
            </span>
          )}
          {updatedAt && <span className="hero__updated">Данные обновлены в {updatedAt} (МСК)</span>}
        </div>
        <button
          type="button"
          className="btn btn--light"
          onClick={onSync}
          disabled={syncing}
          aria-busy={syncing}
        >
          <SyncIcon spinning={syncing} />
          {syncing ? 'Синхронизация…' : 'Синхронизировать моки'}
        </button>
      </div>
    </header>
  );
}
