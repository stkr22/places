import { PRICE_LEVELS, priceSign } from '../../lib/money';

/** The level in dark signs and the rest of the scale in pale ones, so that it reads without knowing the maximum. */
export function PriceLevel({ level, className = '' }: { level: number; className?: string }) {
  return (
    <span role="img" aria-label={`Price level ${level} of 4`} className={`whitespace-nowrap font-medium ${className}`}>
      <span className="text-ink">{priceSign(level)}</span>
      <span className="text-line-strong">{priceSign(PRICE_LEVELS.length - level)}</span>
    </span>
  );
}
