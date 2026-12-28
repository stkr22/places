import { Link } from 'react-router';
import { Layers } from 'lucide-react';

import type { CollectionSummary } from '../api/types';
import { plural } from '../lib/format';
import { thumbnailUrl } from '../lib/images';

/** Collections as cards. `all` tells how many others each of them holds. */
export function CollectionGrid({ shown, all = [], label }: { shown: CollectionSummary[]; all?: CollectionSummary[]; label: string }) {
  return (
    <ul aria-label={label} className="grid grid-cols-2 gap-x-4 gap-y-6 md:grid-cols-3">
      {shown.map(({ id, name, place_count: count, cover_photo_ids: covers }) => {
        const inside = all.filter(({ parent_id: parent }) => parent === id).length;
        return (
          <li key={id}>
            <Link to={`/collections/${id}`} className="group block">
              <Covers ids={covers} />
              <span className="mt-2 block font-sign text-xl font-bold leading-tight group-hover:underline">{name}</span>
              <span className="text-muted">
                {inside > 0 && `${plural(inside, 'collection')}, `}
                {plural(count, 'place')}
              </span>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

function Covers({ ids }: { ids: string[] }) {
  if (ids.length === 0) {
    return (
      <span className="flex aspect-[4/3] items-center justify-center rounded-xl bg-accent-soft text-accent">
        <Layers className="h-8 w-8" />
      </span>
    );
  }
  // Three pictures would leave a hole in the grid of four.
  const shown = ids.length === 3 ? ids.slice(0, 2) : ids;
  return (
    <span className={`grid aspect-[4/3] gap-0.5 overflow-hidden rounded-xl ${shown.length > 1 ? 'grid-cols-2' : ''}`}>
      {shown.map((id) => (
        <img key={id} src={thumbnailUrl(id)} alt="" loading="lazy" className="h-full min-h-0 w-full bg-sunken object-cover" />
      ))}
    </span>
  );
}
