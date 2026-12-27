// Opening hours are typed as text per weekday, e.g. "12-14:30, 18-22": much
// quicker on a phone than a pair of time pickers per range.

import type { OpeningHours } from '../api/types';

export const WEEKDAYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'] as const;
export type Weekday = (typeof WEEKDAYS)[number];
export const WEEKDAY_LABELS: Record<Weekday, string> = {
  mon: 'Monday',
  tue: 'Tuesday',
  wed: 'Wednesday',
  thu: 'Thursday',
  fri: 'Friday',
  sat: 'Saturday',
  sun: 'Sunday',
};

type Ranges = OpeningHours['mon'];

function parseClock(text: string): string | undefined {
  const match = /^(\d{1,2})(?:[:.](\d{2}))?$/.exec(text.trim());
  if (!match) return undefined;
  const hour = Number(match[1]);
  const minute = Number(match[2] ?? 0);
  if (minute > 59 || hour > 24 || (hour === 24 && minute > 0)) return undefined;
  return `${`${hour}`.padStart(2, '0')}:${`${minute}`.padStart(2, '0')}`;
}

/** Returns undefined if the text can't be understood. Empty means closed. */
export function parseRanges(text: string): Ranges | undefined {
  if (!text.trim()) return [];
  const ranges: Ranges = [];
  for (const part of text.split(',')) {
    const [open, close, ...rest] = part.split(/[-–—]/).map(parseClock);
    if (!open || !close || rest.length > 0 || open === '24:00') return undefined;
    ranges.push({ open, close });
  }
  return ranges;
}

export function formatRanges(ranges: Ranges | undefined): string {
  return (ranges ?? []).map(({ open, close }) => `${open}–${close}`).join(', ');
}

export function hasHours(hours: OpeningHours | null): hours is OpeningHours {
  return !!hours && WEEKDAYS.some((day) => (hours[day] ?? []).length > 0);
}

/** Today's weekday where the place is. */
export function weekdayIn(timezone: string): Weekday {
  const name = new Intl.DateTimeFormat('en-US', { weekday: 'short', timeZone: timezone }).format(new Date());
  return name.toLowerCase() as Weekday;
}
