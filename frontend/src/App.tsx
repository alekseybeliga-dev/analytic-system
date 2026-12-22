import { Suspense, lazy, useCallback, useEffect, useState } from 'react';
import { fetchProducts, syncIntegrations } from './api/client';
import { ApiError, getErrorMessage, isAbortError } from './api/errors';
import type {
  ProductsResponse,
  ProductSortField,
  SortOrder,
  SyncResponse,
} from './api/types';
import { FiltersBar } from './components/FiltersBar';
import { Header } from './components/Header';
import { KpiCards } from './components/KpiCards';
import { ProductsTable } from './components/ProductsTable';
import {
  DashboardSkeleton,
  DetailSkeleton,
  EmptyState,
  ErrorState,
  Spinner,
} from './components/States';
import { SyncBanner } from './components/SyncBanner';
import type { Filters, SyncNotice } from './types';
import {
  addDaysISO,
  defaultDateRange,
  formatDateRu,
  isValidISODate,
  todayISOInMoscow,
} from './utils/date';
import { formatInt, marketplaceLabel } from './utils/format';
import { aggregateProducts } from './utils/metrics';

interface SortState {
  field: ProductSortField;
  order: SortOrder;
}

const DEFAULT_SORT: SortState = { field: 'contribution_profit_minor', order: 'desc' };

// The detail view pulls in Recharts, so it is code-split from the list dashboard.
const ProductDetail = lazy(() =>
  import('./components/ProductDetail').then((module) => ({ default: module.ProductDetail })),
);

const timeFormatter = new Intl.DateTimeFormat('ru-RU', {
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
  timeZone: 'Europe/Moscow',
});

function initialFilters(): Filters {
  return { ...defaultDateRange(todayISOInMoscow()), marketplace: 'all' };
}

function readProductIdFromHash(): string | null {
  const match = window.location.hash.match(/^#\/product\/(.+)$/);
  if (!match) return null;
  try {
    return decodeURIComponent(match[1]);
  } catch {
    return match[1];
  }
}

function buildSyncNotice(result: SyncResponse): SyncNotice {
  const runs = Array.isArray(result.runs) ? result.runs : [];
  const failed = runs.filter((run) => run.status !== 'completed');
  const completed = runs.length - failed.length;

  const details = runs.map((run) => {
    const stats = run.stats;
    const parts: string[] = [];
    if (stats) {
      if (typeof stats.orders === 'number') parts.push(`заказов: ${formatInt(stats.orders)}`);
      if (typeof stats.order_items === 'number') {
        parts.push(`позиций: ${formatInt(stats.order_items)}`);
      }
      if (typeof stats.returns === 'number') parts.push(`возвратов: ${formatInt(stats.returns)}`);
      if (typeof stats.finance_operations === 'number') {
        parts.push(`фин. операций: ${formatInt(stats.finance_operations)}`);
      }
      if (typeof stats.stock_snapshots === 'number') {
        parts.push(`срезов остатков: ${formatInt(stats.stock_snapshots)}`);
      }
    }
    const statusText =
      run.status === 'completed'
        ? 'выполнено'
        : `ошибка${run.error_text ? `: ${run.error_text}` : ''}`;
    return `${marketplaceLabel(run.marketplace)} — ${statusText}${
      parts.length ? ` (${parts.join(', ')})` : ''
    }`;
  });

  const asOf = formatDateRu(result.as_of);
  if (runs.length === 0) {
    return {
      kind: 'success',
      title: `Синхронизация завершена (на дату ${asOf}), запусков нет.`,
      details,
    };
  }
  if (failed.length === 0) {
    return {
      kind: 'success',
      title: `Синхронизация завершена: успешно ${completed} из ${runs.length} запусков (на дату ${asOf}). Данные обновлены.`,
      details,
    };
  }
  if (completed > 0) {
    return {
      kind: 'warning',
      title: `Синхронизация завершена частично: успешно ${completed} из ${runs.length}, с ошибками ${failed.length}.`,
      details,
    };
  }
  return {
    kind: 'error',
    title: `Синхронизация не удалась: ни один из ${runs.length} запусков не завершился успешно.`,
    details,
  };
}

export default function App() {
  const [filters, setFilters] = useState<Filters>(initialFilters);
  const [draft, setDraft] = useState<Filters>(filters);
  const [filterError, setFilterError] = useState<string | null>(null);
  const [sort, setSort] = useState<SortState>(DEFAULT_SORT);

  const [products, setProducts] = useState<ProductsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<{ message: string; status: number | null } | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [updatedAt, setUpdatedAt] = useState<string | null>(null);

  const [syncing, setSyncing] = useState(false);
  const [syncNotice, setSyncNotice] = useState<SyncNotice | null>(null);

  const [productId, setProductId] = useState<string | null>(readProductIdFromHash);

  useEffect(() => {
    const onHashChange = () => setProductId(readProductIdFromHash());
    window.addEventListener('hashchange', onHashChange);
    return () => window.removeEventListener('hashchange', onHashChange);
  }, []);

  // Products list: refetched on applied filters, server-side sort or manual reload.
  useEffect(() => {
    const controller = new AbortController();
    let cancelled = false;
    setLoading(true);
    setError(null);

    fetchProducts(
      {
        date_from: filters.date_from,
        date_to: filters.date_to,
        marketplace: filters.marketplace === 'all' ? undefined : filters.marketplace,
        sort: sort.field,
        order: sort.order,
        limit: 500,
        offset: 0,
      },
      controller.signal,
    )
      .then((response) => {
        if (cancelled) return;
        setProducts(response);
        setUpdatedAt(timeFormatter.format(new Date()));
        setLoading(false);
      })
      .catch((err) => {
        if (cancelled || isAbortError(err)) return;
        setProducts(null);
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
  }, [filters, sort, reloadKey]);

  const applyFilters = useCallback((next: Filters) => {
    if (!next.date_from || !next.date_to) {
      setFilterError('Укажите обе даты периода.');
      return;
    }
    if (!isValidISODate(next.date_from) || !isValidISODate(next.date_to)) {
      setFilterError('Дата должна быть в формате ГГГГ-ММ-ДД.');
      return;
    }
    if (next.date_from > next.date_to) {
      setFilterError('Дата начала не может быть позже даты окончания.');
      return;
    }
    setFilterError(null);
    setDraft(next);
    setFilters({ ...next });
  }, []);

  const handleApply = () => applyFilters(draft);

  const handlePreset = (days: number) => {
    const today = todayISOInMoscow();
    const next: Filters = {
      ...draft,
      date_from: addDaysISO(today, -(days - 1)),
      date_to: today,
    };
    applyFilters(next);
  };

  const resetFilters = () => {
    const next: Filters = { ...defaultDateRange(todayISOInMoscow()), marketplace: 'all' };
    setFilterError(null);
    setDraft(next);
    setFilters({ ...next });
  };

  const handleSortChange = (field: ProductSortField) => {
    setSort((prev) => {
      if (prev.field === field) {
        return { field, order: prev.order === 'desc' ? 'asc' : 'desc' };
      }
      return { field, order: field === 'internal_sku' ? 'asc' : 'desc' };
    });
  };

  const handleSync = async () => {
    if (syncing) return;
    setSyncing(true);
    setSyncNotice(null);
    try {
      const result = await syncIntegrations({
        marketplace: filters.marketplace === 'all' ? null : filters.marketplace,
      });
      const notice = buildSyncNotice(result);
      setSyncNotice(notice);
      setReloadKey((value) => value + 1);
    } catch (err) {
      setSyncNotice({
        kind: 'error',
        title: `Не удалось выполнить синхронизацию: ${getErrorMessage(err)}`,
      });
    } finally {
      setSyncing(false);
    }
  };

  const openProduct = (id: string) => {
    window.location.hash = `#/product/${encodeURIComponent(id)}`;
  };

  const backToList = () => {
    if (window.location.hash.startsWith('#/product/')) {
      window.location.hash = '#/';
    } else {
      setProductId(null);
    }
  };

  const renderDashboard = () => {
    if (error) {
      return (
        <ErrorState
          title={
            error.status === 403
              ? 'Нет доступа к аналитике'
              : error.status === 400 || error.status === 422
                ? 'Проверьте параметры запроса'
                : 'Не удалось загрузить аналитику'
          }
          message={error.message}
          onRetry={() => setReloadKey((value) => value + 1)}
        />
      );
    }
    if (!products) {
      return <DashboardSkeleton />;
    }
    if (products.items.length === 0 && !loading) {
      return (
        <section className="card">
          <EmptyState
            title="Товаров не найдено"
            description={`За период ${formatDateRu(products.period.date_from)} — ${formatDateRu(
              products.period.date_to,
            )} и выбранные фильтры нет товаров с продажами, возвратами или остатками на складах.`}
            actionLabel="Сбросить фильтры"
            onAction={resetFilters}
          />
        </section>
      );
    }

    const kpi = aggregateProducts(products.items);
    return (
      <div className={`dashboard${loading ? ' is-loading' : ''}`} aria-busy={loading}>
        {loading && (
          <div className="refresh-indicator" role="status">
            <Spinner /> Обновляем данные…
          </div>
        )}
        <KpiCards kpi={kpi} stockHint={`Товаров в выборке: ${formatInt(products.items.length)}`} />
        <ProductsTable
          items={products.items}
          total={products.total}
          period={products.period}
          sort={sort.field}
          order={sort.order}
          onSortChange={handleSortChange}
          onSelect={openProduct}
        />
      </div>
    );
  };

  return (
    <div className="app">
      <div className="app__container">
        <Header syncing={syncing} onSync={handleSync} updatedAt={updatedAt} />

        {syncNotice && <SyncBanner notice={syncNotice} onClose={() => setSyncNotice(null)} />}

        {productId ? (
          <Suspense fallback={<DetailSkeleton />}>
            <ProductDetail
              productId={productId}
              filters={filters}
              reloadKey={reloadKey}
              onBack={backToList}
            />
          </Suspense>
        ) : (
          <>
            <FiltersBar
              draft={draft}
              applied={filters}
              onChange={(next) => {
                setDraft(next);
                if (filterError) setFilterError(null);
              }}
              onApply={handleApply}
              onPreset={handlePreset}
              loading={loading}
              error={filterError}
            />
            {renderDashboard()}
          </>
        )}

        <footer className="app-footer">
          EXPIM · Прототип модуля «Аналитика эффективности товаров» · Ozon и Wildberries ·
          суммы в рублях, период по МСК
        </footer>
      </div>
    </div>
  );
}
