import type { PlaceSummary } from '../api/types';
import { formatDay } from './format';

/** Says that a place is closed for longer, if a person marked it so. */
export function closureText({ closed, reopens_on }: Pick<PlaceSummary, 'closed' | 'reopens_on'>): string | undefined {
  if (closed === 'for_good') return 'Closed for good';
  if (closed === 'for_now') return reopens_on ? `Closed until ${formatDay(reopens_on)}` : 'Closed for now';
  return undefined;
}
