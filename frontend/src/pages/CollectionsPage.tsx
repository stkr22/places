import { useState } from 'react';
import { useMutation, useSuspenseQuery } from '@tanstack/react-query';
import { useNavigate } from 'react-router';

import { createCollection } from '../api/mutations';
import { collectionsQuery } from '../api/queries';
import { CollectionGrid } from '../components/CollectionGrid';
import { useTitle } from '../lib/useTitle';

export function CollectionsPage() {
  const { data: collections } = useSuspenseQuery(collectionsQuery);
  const navigate = useNavigate();
  useTitle('Collections');
  const [name, setName] = useState('');
  const create = useMutation({ mutationFn: () => createCollection(name.trim()) });
  return (
    <>
      <h1 className="page-title">Collections</h1>
      <p className="mt-1 text-muted">Group places for a trip, a season or a friend, in the order you like.</p>
      <form
        className="my-6 flex gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          // Passed here, because it doesn't run if the user has already left.
          if (name.trim()) create.mutate(undefined, { onSuccess: ({ id }) => void navigate(`/collections/${id}`) });
        }}
      >
        <input aria-label="Name of the new collection" placeholder="Summer terraces" maxLength={200} value={name} className="field" onChange={(event) => setName(event.target.value)} />
        <button type="submit" className="btn-primary" disabled={!name.trim() || create.isPending}>
          Create
        </button>
      </form>
      <CollectionGrid label="Collections" shown={collections.filter(({ parent_id: parent }) => !parent)} all={collections} />
    </>
  );
}
