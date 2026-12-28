import { useState } from 'react';
import { closestCenter, DndContext } from '@dnd-kit/core';
import type { DragEndEvent } from '@dnd-kit/core';
import { arrayMove, SortableContext, useSortable, verticalListSortingStrategy } from '@dnd-kit/sortable';
import { CSS } from '@dnd-kit/utilities';
import { useMutation, useQuery, useSuspenseQuery } from '@tanstack/react-query';
import { Link, useNavigate, useParams } from 'react-router';
import { ArrowLeft, GripVertical, Map as MapIcon, Pencil, Share2, X } from 'lucide-react';

import { deleteCollection, orderCollection, setInCollection, updateCollection } from '../api/mutations';
import { collectionQuery, collectionsQuery } from '../api/queries';
import type { CollectionRead, PlaceSummary } from '../api/types';
import { CollectionGrid } from '../components/CollectionGrid';
import { ShareCollectionDialog } from '../components/ShareDialog';
import { closureText } from '../lib/closure';
import { announceSorting, useSortSensors } from '../lib/sortable';
import { useTitle } from '../lib/useTitle';
import { useToast } from '../components/Toast';
import { DeleteButton, Dialog } from '../components/ui/Dialog';
import { Field } from '../components/ui/Field';
import { RatingPlate } from '../components/ui/Plate';
import { PlacePicture } from '../components/PlaceRow';

export function CollectionPage() {
  const { id = '' } = useParams();
  const { data: collection } = useSuspenseQuery(collectionQuery(id));
  useTitle(collection.name);
  const { children } = collection;
  const [sharing, setSharing] = useState(false);
  const [editing, setEditing] = useState(false);
  const [places, setPlaces] = useState(collection.places);
  const [known, setKnown] = useState(collection.places);
  // The server's answer replaces the order shown while dragging.
  if (known !== collection.places) {
    setKnown(collection.places);
    setPlaces(collection.places);
  }

  const order = useMutation({
    mutationFn: (next: PlaceSummary[]) => orderCollection(id, next.map((place) => place.id)),
    onError: () => setPlaces(collection.places),
  });
  const remove = useMutation({ mutationFn: (placeId: string) => setInCollection(id, placeId, false) });
  const sensors = useSortSensors();
  const onDragEnd = ({ active, over }: DragEndEvent) => {
    if (!over || active.id === over.id) return;
    const from = places.findIndex((place) => place.id === active.id);
    const to = places.findIndex((place) => place.id === over.id);
    const next = arrayMove(places, from, to);
    setPlaces(next);
    order.mutate(next);
  };

  return (
    <>
      <Link to={collection.parent ? `/collections/${collection.parent.id}` : '/collections'} className="-ml-2 inline-flex min-h-11 items-center gap-2 px-2 text-muted hover:text-ink">
        <ArrowLeft className="h-5 w-5" />
        {collection.parent?.name ?? 'Collections'}
      </Link>
      <div className="flex items-start justify-between gap-3">
        <h1 className="page-title min-w-0 break-words">{collection.name}</h1>
        <button type="button" aria-label="Edit collection" className="btn-icon" onClick={() => setEditing(true)}>
          <Pencil className="h-5 w-5" />
        </button>
      </div>
      {collection.description && <p className="mt-1 whitespace-pre-wrap text-muted">{collection.description}</p>}

      {places.length + children.length === 0 ? (
        <div className="mt-6 flex flex-col items-start gap-4">
          <p className="text-muted">Nothing in here yet. Open a place and choose “Add to a collection”.</p>
          <Link to="/" className="btn-primary">
            Choose places
          </Link>
        </div>
      ) : (
        <>
          <div className="my-5 flex gap-2">
            <Link to={`/?collection=${id}`} className="btn-primary flex-1 md:flex-none">
              <MapIcon className="h-5 w-5" />
              Show on map
            </Link>
            <button type="button" className="btn-secondary flex-1 md:flex-none" onClick={() => setSharing(true)}>
              <Share2 className="h-5 w-5" />
              Share
            </button>
          </div>
          {children.length > 0 && <CollectionGrid label={`Collections in ${collection.name}`} shown={children} />}
          {children.length > 0 && places.length > 0 && <h2 className="section-title mb-3 mt-8">More places</h2>}
          <DndContext sensors={sensors} collisionDetection={closestCenter} accessibility={{ announcements: announceSorting(new Map(places.map(({ id: key, name }) => [key, name]))) }} onDragEnd={onDragEnd}>
            <SortableContext items={places.map((place) => place.id)} strategy={verticalListSortingStrategy}>
              <ol aria-label="Places in order" className={places.length > 0 ? 'card divide-y divide-line overflow-hidden' : 'hidden'}>
                {places.map((place) => (
                  <Entry key={place.id} place={place} onRemove={() => remove.mutate(place.id)} />
                ))}
              </ol>
            </SortableContext>
          </DndContext>
        </>
      )}
      {sharing && <ShareCollectionDialog name={collection.name} places={[...places, ...collection.places_in_children]} onClose={() => setSharing(false)} />}
      {editing && <EditDialog collection={collection} onClose={() => setEditing(false)} />}
    </>
  );
}

function Entry({ place, onRemove }: { place: PlaceSummary; onRemove: () => void }) {
  const closure = closureText(place);
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({ id: place.id });
  return (
    <li
      ref={setNodeRef}
      style={{ transform: CSS.Translate.toString(transform), transition }}
      className={`relative flex items-center gap-1 bg-surface py-2 pr-1 ${isDragging ? 'z-10 shadow-float' : ''}`}
    >
      <button type="button" aria-label={`Move ${place.name}`} className="btn-icon cursor-grab touch-none" {...attributes} {...listeners}>
        <GripVertical className="h-5 w-5" />
      </button>
      <Link to={`/places/${place.id}`} className="flex min-w-0 flex-1 items-center gap-4 py-1">
        <PlacePicture place={place} />
        <span className="min-w-0 flex-1">
          <span className="line-clamp-2 font-sign text-xl font-bold leading-tight">{place.name}</span>
          <span className="block truncate text-[0.95rem] text-muted">
            {closure && <span className="mr-2 font-medium text-danger">{closure}</span>}
            {place.address || place.category.name}
          </span>
        </span>
        <RatingPlate average={place.rating_average} visited={place.visit_count > 0} />
      </Link>
      <button type="button" aria-label={`Remove ${place.name} from this collection`} className="btn-icon" onClick={onRemove}>
        <X className="h-5 w-5" />
      </button>
    </li>
  );
}

function EditDialog({ collection, onClose }: { collection: CollectionRead; onClose: () => void }) {
  const navigate = useNavigate();
  const { notify } = useToast();
  const [name, setName] = useState(collection.name);
  const [description, setDescription] = useState(collection.description);
  const [parent, setParent] = useState(collection.parent?.id ?? '');
  const { data: collections = [] } = useQuery(collectionsQuery);
  const parents = collections.filter((other) => !other.parent_id && other.id !== collection.id);
  const save = useMutation({
    mutationFn: () => updateCollection(collection.id, { name: name.trim(), description, parent_id: parent || null }),
    onSuccess: onClose,
  });
  return (
    <Dialog
      title="Edit collection"
      onClose={onClose}
      footer={
        <button type="button" className="btn-primary" disabled={!name.trim() || save.isPending} onClick={() => save.mutate()}>
          Save changes
        </button>
      }
    >
      <div className="flex flex-col gap-5">
        <Field label="Name">{(props) => <input {...props} value={name} maxLength={200} className="field" onChange={(event) => setName(event.target.value)} />}</Field>
        <Field label="Description">
          {(props) => <textarea {...props} rows={3} value={description} maxLength={10_000} className="field" onChange={(event) => setDescription(event.target.value)} />}
        </Field>
        {/* One level only, so a collection that holds others stays at the top. */}
        {collection.children.length === 0 && (
          <Field label="Part of">
            {(props) => (
              <select {...props} value={parent} className="field" onChange={(event) => setParent(event.target.value)}>
                <option value="">No other collection</option>
                {parents.map((other) => (
                  <option key={other.id} value={other.id}>
                    {other.name}
                  </option>
                ))}
              </select>
            )}
          </Field>
        )}
        <DeleteButton
          label="Delete collection"
          question={`Delete ${collection.name}?`}
          detail={collection.children.length > 0 ? 'The collections and places in it stay.' : 'The places in it stay.'}
          onConfirm={async () => {
            await deleteCollection(collection.id);
            notify('Collection deleted');
            void navigate('/collections', { replace: true });
          }}
        />
      </div>
    </Dialog>
  );
}
