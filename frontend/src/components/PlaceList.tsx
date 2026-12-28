import { Link } from 'react-router';
import { LoaderCircle } from 'lucide-react';

import { hasFilters } from '../lib/filters';
import type { Filters } from '../lib/filters';
import { plural } from '../lib/format';
import { distanceM, GEOLOCATION_HELP, startGeolocation, useGeolocation } from '../lib/geolocation';
import type { useResults } from '../lib/useResults';
import { PlaceRow } from './PlaceRow';
import { Skeleton } from './Skeleton';

type Results = ReturnType<typeof useResults>;

export function ResultsHeader({ results, filters }: { results: Results; filters: Filters }) {
  const { data, places, isLocating, isRouting, isError } = results;
  let text = data ? plural(places.length, 'place') : 'Loading places';
  if (data && places.length === 0) text = hasFilters(filters) ? 'Nothing found' : 'No places yet';
  if (isError) text = 'Couldn’t load your places';
  else if (results.isLost) text = 'Where are you?';
  else if (isLocating) text = 'Finding your position';
  else if (isRouting) text = 'Checking routes';
  const busy = isLocating || isRouting;
  return (
    <div className="flex items-baseline justify-between gap-3 px-5 pb-2 md:pt-2">
      <h2 className="font-sign text-2xl font-bold" aria-live="polite">
        {text}
      </h2>
      {busy ? (
        <LoaderCircle className="h-4 w-4 animate-spin text-muted" />
      ) : (
        filters.near && filters.mode === 'car' && <span className="text-[0.95rem] text-muted">without traffic or parking</span>
      )}
    </div>
  );
}

interface Props {
  results: Results;
  filters: Filters;
  search: string;
  currentId?: string;
  onReset: () => void;
  onPickPoint: () => void;
  /** Drops "nearby" and keeps the other filters. */
  onAnywhere: () => void;
}

export function PlaceList({ results, filters, search, currentId, onReset, onPickPoint, onAnywhere }: Props) {
  const { data, places, isError, isLocating, isRouting, retry } = results;
  const { anchor, status } = useGeolocation();

  if (isError) {
    return (
      <Message text="The server didn’t answer. Check your connection.">
        <button type="button" className="btn-primary" onClick={retry}>
          Try again
        </button>
      </Message>
    );
  }
  if (results.isLost) {
    return (
      <Message text={GEOLOCATION_HELP[status] ?? ''}>
        <button type="button" className="btn-primary" onClick={onPickPoint}>
          Pick a point
        </button>
        <button type="button" className="btn-secondary" onClick={startGeolocation}>
          Try again
        </button>
        <button type="button" className="btn-secondary" onClick={onAnywhere}>
          Show all places
        </button>
      </Message>
    );
  }
  if (!data || isLocating) {
    return (
      <div aria-busy className="flex flex-col gap-3 px-5 py-2">
        {[0, 1, 2, 3].map((row) => (
          <Skeleton key={row} className="h-16" />
        ))}
      </div>
    );
  }
  const unknown = data.unknown_hours > 0 && `${data.unknown_hours} more ${data.unknown_hours === 1 ? 'place fits, but its' : 'places fit, but their'} opening hours are unknown.`;
  if (places.length === 0) {
    return hasFilters(filters) ? (
      <Message text={unknown || (filters.near ? 'Nothing within reach. Look further away or drop a filter.' : filters.area ? 'None of your places there match. Look in another region or drop a filter.' : 'No place matches these filters.')}>
        <button type="button" className="btn-secondary" onClick={onReset}>
          Clear all filters
        </button>
      </Message>
    ) : (
      <Message text="Add the first place you want to remember, or bring your saved places from Google Maps.">
        <Link to="/places/new" className="btn-primary">
          Add a place
        </Link>
        <Link to="/import" className="btn-secondary">
          Import from Google
        </Link>
      </Message>
    );
  }
  return (
    <>
      {isRouting && <p className="px-5 pb-2 text-[0.95rem] text-muted">Closest first. Those that take too long disappear in a moment.</p>}
      {data.travel_unavailable && (
        <p role="status" className="px-5 pb-2 text-warn">
          Travel times aren’t available right now. These are the closest places, but how long it takes to get there is unknown.
        </p>
      )}
      <ul className="divide-y divide-line">
        {places.map((place) => (
          // Rows off screen cost nothing, which keeps long lists smooth.
          <li key={place.id} className="[contain-intrinsic-size:auto_90px] [content-visibility:auto]">
            <PlaceRow
              place={place}
              distance={filters.near && filters.mode === 'radius' ? (place.distance_m ?? undefined) : anchor && !filters.near ? distanceM(anchor, place) : undefined}
              search={search}
              current={place.id === currentId}
            />
          </li>
        ))}
      </ul>
      {unknown && <p className="px-5 py-4 text-[0.95rem] text-muted">{unknown}</p>}
      {filters.near && data.attribution && (
        <footer className="px-5 py-4 text-sm text-muted">
          Travel times by{' '}
          <a href="https://transitous.org/sources/" target="_blank" rel="noreferrer" className="underline">
            Transitous and its sources
          </a>
        </footer>
      )}
    </>
  );
}

function Message({ text, children }: { text: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col items-start gap-4 px-5 py-3">
      <p className="text-muted">{text}</p>
      <div className="flex flex-wrap gap-2">{children}</div>
    </div>
  );
}
