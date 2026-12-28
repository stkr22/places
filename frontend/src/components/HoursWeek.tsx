// Opening hours of one source, as the place page and the review dialog show them.

import type { HoursVersion } from '../api/types';
import { formatDay, toIsoDay } from '../lib/format';
import { formatRanges, WEEKDAY_LABELS, WEEKDAYS } from '../lib/hours';
import { sourceName } from '../lib/sources';

export function Week({ week, today }: { week: NonNullable<HoursVersion['week']>; today: string }) {
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-1">
      {WEEKDAYS.map((day) => (
        <div key={day} className={`contents ${day === today ? 'font-semibold' : ''}`}>
          <dt>{WEEKDAY_LABELS[day]}</dt>
          <dd className="tabular-nums">{formatRanges(week[day]) || 'Closed'}</dd>
        </div>
      ))}
    </dl>
  );
}

export function Origin({ version }: { version: HoursVersion }) {
  const name = sourceName(version.source);
  const day = version.as_of && formatDay(toIsoDay(new Date(version.as_of))).replace(/^[TY]/, (letter) => letter.toLowerCase());
  if (version.source === 'manual') return day ? `Last checked ${day}` : 'Entered by hand';
  return (
    <>
      According to{' '}
      {version.source_url ? (
        <a href={version.source_url} target="_blank" rel="noreferrer" className="underline underline-offset-4">
          {name}
        </a>
      ) : (
        name
      )}
      {day && `, ${day}`}
    </>
  );
}
