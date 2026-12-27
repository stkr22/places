// The signature element: enamel signs for ratings and categories.

import type { CSSProperties } from 'react';
import { Bookmark } from 'lucide-react';

import type { CategoryRef } from '../../api/types';
import { formatRating } from '../../lib/format';
import { iconFor } from '../../lib/icons';

const RATING_SIZES = {
  sm: 'h-8 min-w-11 rounded-md px-2 text-lg',
  lg: 'h-14 min-w-19 rounded-lg px-3 text-3xl',
};

/** Average rating. Unrated places get no plate; places still to visit get a bookmark. */
export function RatingPlate({
  average,
  visited,
  size = 'sm',
}: {
  average: number | null;
  visited: boolean;
  size?: keyof typeof RATING_SIZES;
}) {
  if (average !== null) {
    return (
      <span role="img" aria-label={`Rated ${formatRating(average)} out of 5`} className={`plate tabular-nums ${RATING_SIZES[size]}`}>
        {formatRating(average)}
      </span>
    );
  }
  if (visited) return null;
  return (
    <span
      role="img"
      aria-label="On your wishlist"
      title="On your wishlist"
      className={`inline-flex shrink-0 items-center justify-center border-2 border-line-strong text-muted ${RATING_SIZES[size]}`}
    >
      <Bookmark className={size === 'lg' ? 'h-7 w-7' : 'h-4 w-4'} />
    </span>
  );
}

const CATEGORY_SIZES = {
  sm: ['h-7 w-7 rounded-md', 'h-3.5 w-3.5'],
  md: ['h-10 w-10 rounded-lg', 'h-5 w-5'],
  lg: ['h-16 w-16 rounded-lg', 'h-7 w-7'],
} as const;

export function CategoryPlate({
  category,
  size = 'md',
}: {
  category?: Pick<CategoryRef, 'icon' | 'color'>;
  size?: keyof typeof CATEGORY_SIZES;
}) {
  const Icon = iconFor(category?.icon ?? 'map-pin');
  const [box, icon] = CATEGORY_SIZES[size];
  return (
    <span aria-hidden className={`plate ${box}`} style={{ '--plate-color': category?.color ?? '#5b6b7f' } as CSSProperties}>
      <Icon className={icon} color="white" strokeWidth={2.2} />
    </span>
  );
}
