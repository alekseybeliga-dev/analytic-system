import type { Marketplace } from '../api/types';
import { marketplaceLabel } from '../utils/format';

export function MarketplaceBadge({ marketplace }: { marketplace: Marketplace | string }) {
  const key = marketplace === 'ozon' || marketplace === 'wb' ? marketplace : 'other';
  return (
    <span className={`mp-badge mp-badge--${key}`} title={`Маркетплейс ${marketplaceLabel(marketplace)}`}>
      {marketplaceLabel(marketplace)}
    </span>
  );
}

export function MarketplaceBadges({ marketplaces }: { marketplaces: Array<Marketplace | string> }) {
  if (!marketplaces.length) {
    return <span className="muted">—</span>;
  }
  return (
    <span className="mp-badges">
      {marketplaces.map((marketplace) => (
        <MarketplaceBadge key={marketplace} marketplace={marketplace} />
      ))}
    </span>
  );
}
