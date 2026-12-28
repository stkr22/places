// Sorting by drag and by keyboard, for the places of a collection and the photos of a place.

import { KeyboardSensor, PointerSensor, useSensor, useSensors } from '@dnd-kit/core';
import type { Active, Announcements, Over } from '@dnd-kit/core';
import { sortableKeyboardCoordinates } from '@dnd-kit/sortable';

export function useSortSensors() {
  return useSensors(useSensor(PointerSensor), useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }));
}

/** What screen readers say meanwhile. The library's own texts would read out the ids. */
export function announceSorting(names: Map<string, string>): Announcements {
  const ids = [...names.keys()];
  const name = ({ id }: Active | Over) => names.get(String(id)) ?? 'Entry';
  const position = ({ id }: Over) => `position ${ids.indexOf(String(id)) + 1} of ${ids.length}`;
  return {
    onDragStart: ({ active }) => `Picked up ${name(active)}.`,
    onDragOver: ({ active, over }) => (over ? `${name(active)} is at ${position(over)}.` : undefined),
    onDragEnd: ({ active, over }) => (over ? `${name(active)} dropped at ${position(over)}.` : `${name(active)} stays where it was.`),
    onDragCancel: ({ active }) => `${name(active)} stays where it was.`,
  };
}
