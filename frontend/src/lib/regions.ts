import type { AreaListing } from '../api/types';

/** Lower case and without accents, as the backend stores the names. */
export const fold = (text: string) =>
  text
    .toLowerCase()
    .replaceAll('ß', 'ss')
    .normalize('NFKD')
    .replace(/\p{M}/gu, '')
    .trim()
    .replace(/\s+/g, ' ');

/** Finds a known region that a search names, and what else it says: "ramen kyoto" is "ramen" in Kyoto. */
export function regionIn(text: string, areas: AreaListing[]): { area: AreaListing; rest: string } | undefined {
  const words = text.trim().split(/\s+/);
  const folded = words.map(fold);
  const names = areas
    .flatMap((area) => [fold(area.name), ...area.aliases].map((name) => ({ area, parts: name.split(' ') })))
    // "New York State" before "New York".
    .sort((a, b) => b.parts.length - a.parts.length);
  for (const { area, parts } of names) {
    const start = folded.findIndex((_, index) => parts.every((part, offset) => part !== '' && folded[index + offset] === part));
    if (start >= 0) return { area, rest: [...words.slice(0, start), ...words.slice(start + parts.length)].join(' ') };
  }
  return undefined;
}
