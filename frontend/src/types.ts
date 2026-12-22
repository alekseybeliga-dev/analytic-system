import type { MarketplaceFilter } from './api/types';

export interface Filters {
  date_from: string;
  date_to: string;
  marketplace: MarketplaceFilter;
}

export interface SyncNotice {
  kind: 'success' | 'warning' | 'error';
  title: string;
  details?: string[];
}
