import type { SyncNotice } from '../types';
import { AlertTriangleIcon, CheckCircleIcon, CloseIcon } from './Icons';

interface SyncBannerProps {
  notice: SyncNotice;
  onClose: () => void;
}

export function SyncBanner({ notice, onClose }: SyncBannerProps) {
  const isError = notice.kind === 'error';
  const isWarning = notice.kind === 'warning';
  return (
    <div
      className={`sync-banner sync-banner--${notice.kind}`}
      role={isError ? 'alert' : 'status'}
      aria-live="polite"
    >
      <span className="sync-banner__icon">
        {isError || isWarning ? <AlertTriangleIcon /> : <CheckCircleIcon />}
      </span>
      <div className="sync-banner__body">
        <div className="sync-banner__title">{notice.title}</div>
        {notice.details && notice.details.length > 0 && (
          <ul className="sync-banner__details">
            {notice.details.map((line, index) => (
              <li key={index}>{line}</li>
            ))}
          </ul>
        )}
      </div>
      <button
        type="button"
        className="sync-banner__close"
        onClick={onClose}
        aria-label="Скрыть уведомление о синхронизации"
      >
        <CloseIcon width={16} height={16} />
      </button>
    </div>
  );
}
