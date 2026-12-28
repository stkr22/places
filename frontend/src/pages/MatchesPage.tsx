import { useSuspenseQuery } from '@tanstack/react-query';
import { Link } from 'react-router';

import { unclearMatchesQuery } from '../api/queries';
import { MatchChoice } from '../components/MatchChoice';

export function MatchesPage() {
  const { data: matches } = useSuspenseQuery(unclearMatchesQuery);
  return (
    <>
      <h1 className="page-title">Which one is it?</h1>
      <p className="mb-6 mt-1 text-muted">
        {matches.length > 0
          ? 'OpenStreetMap has several entries near these places. Pick the right one to get its opening hours.'
          : 'Nothing to decide. All places are either linked or not listed on OpenStreetMap.'}
      </p>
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
    </>
  );
}
