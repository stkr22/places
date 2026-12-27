import { useState } from 'react';
import { useMutation, useSuspenseQuery } from '@tanstack/react-query';
import { Link, useNavigate } from 'react-router';
import { Layers } from 'lucide-react';

import { createCollection } from '../api/mutations';
import { collectionsQuery } from '../api/queries';
import { plural } from '../lib/format';
import { thumbnailUrl } from '../lib/images';

export function CollectionsPage() {
  const { data: collections } = useSuspenseQuery(collectionsQuery);
  const navigate = useNavigate();
  const [name, setName] = useState('');
  const create = useMutation({
    mutationFn: () => createCollection(name.trim()),
    onSuccess: ({ id }) => void navigate(`/collections/${id}`),
  });
  return (
    <>
      <h1 className="page-title">Collections</h1>
      <p className="mt-1 text-muted">Group places for a trip, a season or a friend, in the order you like.</p>
      <form
        className="my-6 flex gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          if (name.trim()) create.mutate();
        }}
      >
        <input aria-label="Name of the new collection" placeholder="Summer terraces" maxLength={200} value={name} className="field" onChange={(event) => setName(event.target.value)} />
        <button type="submit" className="btn-primary" disabled={!name.trim() || create.isPending}>
          Create
        </button>
      </form>
      <ul className="grid grid-cols-2 gap-x-4 gap-y-6 md:grid-cols-3">
        {collections.map(({ id, name: title, place_count: count, cover_photo_ids: covers }) => (
          <li key={id}>
            <Link to={`/collections/${id}`} className="group block">
              <Covers ids={covers} />
              <span className="mt-2 block font-sign text-xl font-bold leading-tight group-hover:underline">{title}</span>
              <span className="text-muted">{plural(count, 'place')}</span>
            </Link>
          </li>
        ))}
      </ul>
    </>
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
