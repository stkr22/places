// Everything that is open about the entries, in one place.

import type { ReactNode } from 'react';
import { useSuspenseQuery } from '@tanstack/react-query';
import { Link } from 'react-router';
import { ArrowLeft, ChevronRight } from 'lucide-react';

import { reviewQuery, unclearMatchesQuery } from '../api/queries';
import type { PlaceResult } from '../api/types';
import { formatDay } from '../lib/format';
import { MatchChoice } from '../components/MatchChoice';
import { useTitle } from '../lib/useTitle';

export function ReviewPage() {
  const { data } = useSuspenseQuery(reviewQuery);
  useTitle('Places that need a look');
  const { data: matches } = useSuspenseQuery(unclearMatchesQuery);
  const flagged = data.results.filter(({ review }) => review.includes('flag'));
  const reopening = data.results.filter(({ review }) => review.includes('reopening'));
  const hours = data.results.filter(({ review }) => review.includes('hours'));
  return (
    <div className="flex flex-col gap-8">
      <div>
        <Link to="/settings" className="-ml-2 inline-flex min-h-11 items-center gap-2 px-2 text-muted hover:text-ink">
          <ArrowLeft className="h-5 w-5" />
          Settings
        </Link>
        <h1 className="page-title">Places that need a look</h1>
        {data.results.length === 0 && <p className="mt-1 text-muted">Nothing is open. Flag a place on its page when something is wrong with it.</p>}
      </div>
      {flagged.length > 0 && (
        <Group title="Flagged">
          <PlaceLinks places={flagged} detail={({ flag }) => flag || 'No reason given'} />
        </Group>
      )}
      {reopening.length > 0 && (
        <Group title="Open again?" text="They were closed for now, and the day to open again has come.">
          <PlaceLinks places={reopening} detail={({ reopens_on: day }) => `Planned for ${formatDay(day)}`} />
        </Group>
      )}
      {hours.length > 0 && (
        <Group title="Other opening hours elsewhere" text="A source with a newer date says something clearly different.">
          <PlaceLinks places={hours} detail={({ address, category }) => address || category.name} />
        </Group>
      )}
      {matches.length > 0 && (
        <Group title="Which one is it?" text="OpenStreetMap has several entries near these places. Pick the right one to get its opening hours.">
          <ul className="flex flex-col gap-4">
            {matches.map(({ place_id: id, name, address, provider, candidates }) => (
              <li key={`${id}-${provider}`} className="card p-4">
                <Link to={`/places/${id}`} className="font-sign text-xl font-bold leading-tight underline-offset-4 hover:underline">
                  {name}
                </Link>
                <p className="mb-3 text-muted">{address}</p>
                <MatchChoice placeId={id} provider={provider} candidates={candidates} />
              </li>
            ))}
          </ul>
        </Group>
      )}
    </div>
  );
}

function Group({ title, text, children }: { title: string; text?: string; children: ReactNode }) {
  return (
    <section>
      <h2 className="section-title">{title}</h2>
      {text && <p className="mt-1 text-muted">{text}</p>}
      <div className="mt-3">{children}</div>
    </section>
  );
}

/** Leads to the place with the open question already on screen. */
function PlaceLinks({ places, detail }: { places: PlaceResult[]; detail: (place: PlaceResult) => string }) {
  return (
    <ul className="card divide-y divide-line">
      {places.map((place) => (
        <li key={place.id}>
          <Link to={`/places/${place.id}`} state={{ review: true }} className="flex min-h-14 items-center gap-3 px-4 py-2 hover:bg-canvas">
            <span className="min-w-0 flex-1">
              <span className="block break-words font-medium">{place.name}</span>
              <span className="block truncate text-[0.95rem] text-muted">{detail(place)}</span>
            </span>
            <ChevronRight className="h-5 w-5 shrink-0 text-muted" />
          </Link>
        </li>
      ))}
    </ul>
  );
}
