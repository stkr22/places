// Upkeep of one entry: what is in doubt about it, and a way to say so. It waits behind
// a button, so that the place page stays about the place.

import { useState } from 'react';
import { useMutation } from '@tanstack/react-query';

import { savePlace } from '../api/mutations';
import type { HoursVersion, PlaceInput, PlaceRead } from '../api/types';
import { daysAgo } from '../lib/format';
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

  return (
    <Dialog title={place.review.length > 0 ? 'Needs a look' : 'Something wrong?'} onClose={onClose}>
      <div className="flex flex-col gap-7">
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
      </div>
    </Dialog>
  );
}
