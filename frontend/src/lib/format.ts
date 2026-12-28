import type { TravelInfo } from '../api/types';

const dayFormat = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short' });
const dateFormat = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });

/** Dates from the API are calendar days; parsing them as UTC would show the day before in the Americas. */
function parseDay(iso: string): Date {
  const [year = 0, month = 1, day = 1] = iso.split('-').map(Number);
  return new Date(year, month - 1, day);
}

export function toIsoDay(date: Date): string {
  const pad = (value: number) => `${value}`.padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

export function daysAgo(days: number): string {
  const date = new Date();
  date.setDate(date.getDate() - days);
  return toIsoDay(date);
}

export function formatDay(iso: string | null): string {
  if (!iso) return 'Some time ago';
  if (iso === daysAgo(0)) return 'Today';
  if (iso === daysAgo(1)) return 'Yesterday';
  const date = parseDay(iso);
  return (date.getFullYear() === new Date().getFullYear() ? dayFormat : dateFormat).format(date);
}

/** Never relative, for text that is read later. */
export function formatDate(iso: string): string {
  return dateFormat.format(parseDay(iso));
}

/** "Today" in lower case, for the middle of a sentence; "3 Oct" must keep its capital. */
export function inSentence(day: string): string {
  return /^\d/.test(day) ? day : day.toLowerCase();
}

export function formatDistance(metres: number): string {
  if (metres < 1000) return `${Math.round(metres / 10) * 10} m`;
  return `${(metres / 1000).toFixed(metres < 10_000 ? 1 : 0)} km`;
}

export function formatRating(value: number): string {
  return value.toFixed(1);
}

export function formatTravel(travel: TravelInfo): string {
  return `${travel.rough ? '~' : ''}${travel.minutes} min`;
}

export function plural(count: number, one: string, many = `${one}s`): string {
  return `${count} ${count === 1 ? one : many}`;
}
