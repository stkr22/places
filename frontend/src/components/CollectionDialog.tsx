import { useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';

import { createCollection, setInCollection } from '../api/mutations';
import { collectionsQuery } from '../api/queries';
import type { PlaceRead } from '../api/types';
import { inTreeOrder } from '../lib/collections';
import { plural } from '../lib/format';
import { Dialog } from './ui/Dialog';

export function CollectionDialog({ place, onClose }: { place: PlaceRead; onClose: () => void }) {
  const { data: collections = [] } = useQuery(collectionsQuery);
  const [name, setName] = useState('');
  const change = useMutation({
    mutationFn: ({ id, member }: { id: string; member: boolean }) => setInCollection(id, place.id, member),
  });
  const create = useMutation({
    mutationFn: async () => {
      const { id } = await createCollection(name.trim());
      // It exists now, even if the next step fails. It can then be ticked in the list.
      setName('');
      await setInCollection(id, place.id, true);
    },
  });
  const members = new Set(place.collections.map(({ id }) => id));
  return (
    <Dialog
      title="Collections"
      onClose={onClose}
      footer={
        <button type="button" className="btn-primary" onClick={onClose}>
          Done
        </button>
      }
    >
      <ul>
        {inTreeOrder(collections).map((collection) => (
          <li key={collection.id} className={collection.parent_id ? 'pl-8' : ''}>
            <label className="flex min-h-12 items-center gap-3">
              <input
                type="checkbox"
                className="h-5 w-5 accent-accent"
                checked={members.has(collection.id)}
                disabled={change.isPending}
                onChange={(event) => change.mutate({ id: collection.id, member: event.target.checked })}
              />
              <span className="flex-1">{collection.name}</span>
              <span className="text-muted">{plural(collection.place_count, 'place')}</span>
            </label>
          </li>
        ))}
      </ul>
      <form
        className="mt-3 flex gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          if (name.trim()) create.mutate();
        }}
      >
        <input aria-label="Name of a new collection" placeholder="New collection" maxLength={200} value={name} className="field" onChange={(event) => setName(event.target.value)} />
        <button type="submit" className="btn-secondary" disabled={!name.trim() || create.isPending}>
          Create
        </button>
      </form>
    </Dialog>
  );
}
