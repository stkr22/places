import { useState } from 'react';
import { closestCenter, DndContext } from '@dnd-kit/core';
import type { DragEndEvent } from '@dnd-kit/core';
import { arrayMove, SortableContext, useSortable, verticalListSortingStrategy } from '@dnd-kit/sortable';
import { CSS } from '@dnd-kit/utilities';
import { useMutation } from '@tanstack/react-query';
import { GripVertical } from 'lucide-react';

import { orderPhotos } from '../api/mutations';
import type { PhotoRead } from '../api/types';
import { thumbnailUrl } from '../lib/images';
import { announceSorting, useSortSensors } from '../lib/sortable';
import { Dialog } from './ui/Dialog';

/** Saves every move at once, like the order of a collection. */
export function PhotoOrderDialog({ placeId, photos, onClose }: { placeId: string; photos: PhotoRead[]; onClose: () => void }) {
  const [shown, setShown] = useState(photos);
  const [known, setKnown] = useState(photos);
  // The server's answer replaces the order shown while dragging.
  if (known !== photos) {
    setKnown(photos);
    setShown(photos);
  }
  const order = useMutation({
    mutationFn: (next: PhotoRead[]) => orderPhotos(placeId, next.map(({ id }) => id)),
    onError: () => setShown(photos),
  });
  const sensors = useSortSensors();
  const move = (from: number, to: number) => {
    const next = arrayMove(shown, from, to);
    setShown(next);
    order.mutate(next);
  };
  const onDragEnd = ({ active, over }: DragEndEvent) => {
    if (!over || active.id === over.id) return;
    move(
      shown.findIndex(({ id }) => id === active.id),
      shown.findIndex(({ id }) => id === over.id),
    );
  };

  return (
    <Dialog title="Arrange photos" onClose={onClose}>
      <p className="mb-3 text-muted">The first photo is the cover. Lists and collections show it too.</p>
      <DndContext sensors={sensors} collisionDetection={closestCenter} accessibility={{ announcements: announceSorting(new Map(shown.map(({ id, caption }, index) => [id, caption || `Photo ${index + 1}`]))) }} onDragEnd={onDragEnd}>
        <SortableContext items={shown.map(({ id }) => id)} strategy={verticalListSortingStrategy}>
          <ol aria-label="Photos in order" className="-mx-2 divide-y divide-line">
            {shown.map((photo, index) => (
              <Entry key={photo.id} photo={photo} number={index + 1} onCover={() => move(index, 0)} />
            ))}
          </ol>
        </SortableContext>
      </DndContext>
    </Dialog>
  );
}

function Entry({ photo, number, onCover }: { photo: PhotoRead; number: number; onCover: () => void }) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({ id: photo.id });
  return (
    <li
      ref={setNodeRef}
      style={{ transform: CSS.Translate.toString(transform), transition }}
      className={`relative flex items-center gap-2 bg-surface py-2 pr-2 ${isDragging ? 'z-10 shadow-float' : ''}`}
    >
      <button type="button" aria-label={`Move photo ${number}`} className="btn-icon cursor-grab touch-none" {...attributes} {...listeners}>
        <GripVertical className="h-5 w-5" />
      </button>
      <img src={thumbnailUrl(photo.id)} alt={photo.caption || `Photo ${number}`} className="h-20 w-28 shrink-0 rounded-lg bg-sunken object-cover" />
      <span className="line-clamp-2 min-w-0 flex-1 text-[0.95rem] text-muted">{photo.caption}</span>
      {number === 1 ? (
        <span className="px-4 font-medium">Cover</span>
      ) : (
        <button type="button" className="btn-secondary shrink-0" onClick={onCover}>
          Use as cover
        </button>
      )}
    </li>
  );
}
