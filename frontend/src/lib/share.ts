// What friends receive: plain text with map links, so that they need neither
// this app nor an account. Ratings, visits, companions, photos and links to this
// app never go in.

import type { PlaceSummary } from '../api/types';
import { closureText } from './closure';

type Shareable = Pick<PlaceSummary, 'name' | 'address' | 'links' | 'closed' | 'reopens_on'>;

export function placeText(place: Shareable, note = ''): string {
  return [
    place.name,
    place.address,
    closureText(place),
    note.trim() && `\n${note.trim()}\n`,
    `Google Maps: ${place.links.google}`,
    `Apple Maps: ${place.links.apple}`,
  ]
    .filter(Boolean)
    .join('\n');
}

export function collectionText(name: string, places: Shareable[]): string {
  return [name, ...places.map((place, index) => `${index + 1}. ${placeText(place)}`)].join('\n\n');
}

/** Opens the share sheet, or copies the text where there is none. */
export async function shareText(title: string, text: string): Promise<'shared' | 'copied' | 'cancelled'> {
  // Desktop browsers offer few useful targets; copying is what people want there.
  if (typeof navigator.share === 'function' && window.matchMedia('(pointer: coarse)').matches) {
    try {
      await navigator.share({ title, text });
      return 'shared';
    } catch (error) {
      if (error instanceof DOMException && error.name === 'AbortError') return 'cancelled';
    }
  }
  await navigator.clipboard.writeText(text);
  return 'copied';
}
