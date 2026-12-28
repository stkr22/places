// Upkeep of one entry: what is in doubt about it, and a way to say so. It waits behind
// a button, so that the place page stays about the place.

import { useState } from 'react';
import { useMutation } from '@tanstack/react-query';

import { savePlace } from '../api/mutations';
import type { HoursVersion, PlaceInput, PlaceRead } from '../api/types';
import { closureText } from '../lib/closure';
import { daysAgo, formatDay } from '../lib/format';
import { hasHours, weekdayIn } from '../lib/hours';
import { sourceName } from '../lib/sources';
import { Origin, Week } from './HoursWeek';
import { MatchChoice } from './MatchChoice';
import { useToast } from './Toast';
import { Dialog } from './ui/Dialog';

export function ReviewDialog({ place, onClose }: { place: PlaceRead; onClose: () => void }) {
  const { notify } = useToast();
  const [note, setNote] = useState(place.flag ?? '');
  const isFlagged = place.flag !== null;
  const unclear = place.matches.filter(({ status }) => status === 'unclear');
  // The last open question closes the dialog with it.
  const settled = () => {
    if (place.review.length <= 1) onClose();
  };
  const save = useMutation({
    mutationFn: ({ input }: { input: PlaceInput; message: string }) => savePlace(place.id, input),
    onSuccess: (_, { message }) => notify(message),
  });
  const useHours = (week: HoursVersion['week']) =>
    save.mutate({ input: { opening_hours: week, hours_checked_on: daysAgo(0) }, message: 'Opening hours checked' }, { onSuccess: settled });

  const isDue = place.review.includes('reopening');
  const closure = <Closure place={place} isDue={isDue} onDone={isDue ? settled : onClose} />;

  return (
    <Dialog title={place.review.length > 0 ? 'Needs a look' : 'Something wrong?'} onClose={onClose}>
      <div className="flex flex-col gap-7">
        {isDue && closure}
        {place.review.includes('hours') && place.hours_in_use && (
          <section>
            <h3 className="mb-1 text-lg font-semibold">Which hours are right?</h3>
            <div className="flex flex-col gap-4">
              {[place.hours_in_use, ...place.hours_in_use.others]
                .filter(({ week }) => hasHours(week))
                .map((version) => (
                  <div key={version.source} className="rounded-xl border border-line p-4">
                    <p className="mb-2 text-muted">
                      {version.source === 'manual' && 'Yours. '}
                      <Origin version={version} />
                    </p>
                    {version.week && <Week week={version.week} today={weekdayIn(place.timezone)} />}
                    <button type="button" className="btn-secondary mt-3 w-full" disabled={save.isPending} onClick={() => useHours(version.week)}>
                      {version.source === 'manual' ? 'Mine are right' : 'Use these'}
                    </button>
                  </div>
                ))}
            </div>
          </section>
        )}
        {unclear.map(({ provider, candidates }) => (
          <section key={provider}>
            <h3 className="text-lg font-semibold">Which one is it on {sourceName(provider)}?</h3>
            <p className="mb-3 text-muted">Opening hours and contact details can then come from there.</p>
            <MatchChoice placeId={place.id} provider={provider} candidates={candidates} onSettled={settled} />
          </section>
        ))}
        <form
          onSubmit={(event) => {
            event.preventDefault();
            save.mutate({ input: { flag: note }, message: isFlagged ? 'Flag changed' : 'Flagged' }, { onSuccess: onClose });
          }}
        >
          <label htmlFor="flag" className="mb-1.5 block text-lg font-semibold">
            {isFlagged ? 'You flagged this' : 'Flag it for later'}
          </label>
          <textarea
            id="flag"
            rows={2}
            maxLength={500}
            value={note}
            placeholder="Closed on Mondays now"
            aria-describedby="flag-hint"
            className="field field-sizing-content min-h-20"
            onChange={(event) => setNote(event.target.value)}
          />
          <p id="flag-hint" className="mt-1.5 text-[0.95rem] text-muted">
            The text is optional. You or an agent can sort it out later.
          </p>
          <div className="mt-3 flex gap-2 *:flex-1">
            {isFlagged && (
              <button type="button" className="btn-primary" disabled={save.isPending} onClick={() => save.mutate({ input: { flag: null }, message: 'Flag removed' }, { onSuccess: settled })}>
                It’s settled
              </button>
            )}
            <button type="submit" className="btn-secondary" disabled={save.isPending || (isFlagged && note.trim() === place.flag)}>
              {isFlagged ? 'Save text' : 'Flag this place'}
            </button>
          </div>
        </form>
        {!isDue && closure}
      </div>
    </Dialog>
  );
}

function Closure({ place, isDue, onDone }: { place: PlaceRead; isDue: boolean; onDone: () => void }) {
  const { notify } = useToast();
  const [reopensOn, setReopensOn] = useState(isDue ? '' : (place.reopens_on ?? ''));
  const save = useMutation({
    mutationFn: ({ input }: { input: PlaceInput; message: string }) => savePlace(place.id, input),
    onSuccess: (_, { message }) => {
      notify(message);
      onDone();
    },
  });
  const isForNow = place.closed === 'for_now';
  return (
    <section>
      <h3 className="text-lg font-semibold">{isDue ? 'Is it open again?' : (closureText(place) ?? 'Is it closed?')}</h3>
      <p className="mb-3 text-muted">
        {isDue && `That was planned for ${formatDay(place.reopens_on)}.`}
        {place.closed === 'for_good' && 'The map and lists leave it out. A search for its name still finds it.'}
        {!isDue && !place.closed && 'Closed for good takes it off the map. Notes, photos and visits stay.'}
        {isForNow && 'It stays on the map, but pale.'}
      </p>
      {(isDue || place.closed) && (
        <button type="button" className="btn-primary mb-4 w-full" disabled={save.isPending} onClick={() => save.mutate({ input: { closed: null }, message: 'Marked as open' })}>
          It’s open
        </button>
      )}
      {place.closed !== 'for_good' && (
        <>
          <label htmlFor="reopens-on" className="mb-1.5 block font-medium">
            Opens again on <span className="font-normal text-muted">(if you know)</span>
          </label>
          <input id="reopens-on" type="date" min={daysAgo(-1)} value={reopensOn} className="field" onChange={(event) => setReopensOn(event.target.value)} />
          <div className="mt-3 flex gap-2 *:flex-1">
            <button
              type="button"
              className="btn-secondary"
              disabled={save.isPending || (isForNow && reopensOn === (place.reopens_on ?? ''))}
              onClick={() => save.mutate({ input: { closed: 'for_now', reopens_on: reopensOn || null }, message: 'Marked as closed for now' })}
            >
              {isForNow ? 'Save the day' : isDue ? 'Still closed' : 'Closed for now'}
            </button>
            <button type="button" className="btn-secondary" disabled={save.isPending} onClick={() => save.mutate({ input: { closed: 'for_good' }, message: 'Marked as closed for good' })}>
              Closed for good
            </button>
          </div>
        </>
      )}
    </section>
  );
}
