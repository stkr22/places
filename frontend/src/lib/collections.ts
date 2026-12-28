import type { CollectionSummary } from '../api/types';

/** Puts the collections that belong to another one right behind it. */
export function inTreeOrder(collections: CollectionSummary[]): CollectionSummary[] {
  return collections
    .filter(({ parent_id: parent }) => !parent)
    .flatMap((top) => [top, ...collections.filter(({ parent_id: parent }) => parent === top.id)]);
}
