import { PRICE_LEVELS, PRICE_SCALE, priceRange, priceSign } from '../../lib/money';

/** The level in dark signs and the rest of the scale in pale ones, so that it reads without knowing the maximum. */
export function PriceLevel({ level, className = '' }: { level: number; className?: string }) {
  return (
    <span role="img" aria-label={`Price level ${level} of 4, ${priceRange(level)}`} title={priceRange(level)} className={`whitespace-nowrap font-medium ${className}`}>
      <span className="text-ink">{priceSign(level)}</span>
      <span className="text-line-strong">{priceSign(PRICE_LEVELS.length - level)}</span>
    </span>
  );
}

/** The scale stands below the buttons, because phones show no tooltips. */
export function PriceChoice({ chosen, onToggle }: { chosen: number[]; onToggle: (level: number) => void }) {
  return (
    <fieldset>
      <legend className="mb-2 font-medium">Price</legend>
      <div className="flex flex-wrap gap-2">
        {PRICE_LEVELS.map((level) => (
          <button
            key={level}
            type="button"
            aria-label={`Price level ${level} of 4, ${priceRange(level)}`}
            title={priceRange(level)}
            className="chip"
            aria-pressed={chosen.includes(level)}
            onClick={() => onToggle(level)}
          >
            {priceSign(level)}
          </button>
        ))}
      </div>
      <p className="mt-1.5 text-[0.95rem] text-muted">{PRICE_SCALE}</p>
    </fieldset>
  );
}
