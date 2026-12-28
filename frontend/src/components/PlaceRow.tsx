import { Link } from 'react-router';
import { CircleHelp } from 'lucide-react';

import type { PlaceResult } from '../api/types';
import { closureText } from '../lib/closure';
import { formatDay, formatDistance, formatTravel } from '../lib/format';
import { thumbnailUrl } from '../lib/images';
import { PriceLevel } from './ui/Price';
import { CategoryPlate, RatingPlate } from './ui/Plate';

export function PlacePicture({ place }: { place: Pick<PlaceResult, 'cover_photo_id' | 'category'> }) {
  if (!place.cover_photo_id) return <CategoryPlate category={place.category} size="lg" />;
  return (
    <span className="relative shrink-0">
      <img src={thumbnailUrl(place.cover_photo_id)} alt="" loading="lazy" className="h-16 w-16 rounded-lg bg-sunken object-cover" />
      <span className="absolute -bottom-1.5 -right-1.5">
        <CategoryPlate category={place.category} size="sm" />
      </span>
    </span>
  );
}

interface Props {
  place: PlaceResult;
  /** Straight-line distance from the user, if there is no other origin. */
  distance?: number;
  search: string;
  current: boolean;
}

export function PlaceRow({ place, distance, search, current }: Props) {
  const closure = closureText(place);
  const metres = place.distance_m ?? distance;
  return (
    <Link
      to={{ pathname: `/places/${place.id}`, search }}
      aria-current={current ? 'true' : undefined}
      className="flex items-center gap-4 px-5 py-3 hover:bg-canvas aria-[current]:bg-accent-soft"
    >
      <PlacePicture place={place} />
      <span className="min-w-0 flex-1">
        <span className="line-clamp-2 font-sign text-xl font-bold leading-tight">{place.name}</span>
        <span className="block truncate text-[0.95rem] text-muted">
          {place.price_level && <PriceLevel level={place.price_level} className="mr-2" />}
          {place.address || place.category.name}
        </span>
        <span className="block truncate text-[0.95rem] text-muted">
          {place.review.length > 0 && <CircleHelp role="img" aria-label="Needs a look" className="mr-1.5 inline h-4 w-4 align-[-0.15em] text-warn" />}
          {closure ? (
            <span className="font-medium text-danger">{closure}</span>
          ) : place.visit_count === 0 ? (
            'Not visited yet'
          ) : (
            `Last visit: ${lastVisit(place.last_visit)}`
          )}
        </span>
      </span>
      <span className="flex shrink-0 flex-col items-end gap-1 text-right">
        <RatingPlate average={place.rating_average} visited={place.visit_count > 0} />
        {place.travel ? (
          <span className={`font-semibold tabular-nums ${place.travel.borderline ? 'text-warn' : ''}`} title={travelTitle(place)}>
            {formatTravel(place.travel)}
          </span>
        ) : (
          metres !== undefined && metres !== null && <span className="text-[0.95rem] tabular-nums text-muted">{formatDistance(metres)}</span>
        )}
        {place.travel?.borderline && <span className="text-sm text-warn">just over</span>}
      </span>
    </Link>
  );
}

function travelTitle({ travel }: PlaceResult): string | undefined {
  if (travel?.rough) return 'Rough guess from the distance';
  if (travel?.borderline) return 'Slightly over your limit, but within the error of the estimate';
  return undefined;
}

/** "Today" reads better in lower case after the label; "3 Oct" must keep its capital. */
function lastVisit(day: string | null): string {
  const text = formatDay(day);
  return /^\d/.test(text) ? text : text.toLowerCase();
}
