// Logging must take seconds: today's date is set, and nothing else is needed.

import { useState } from 'react';
import type { FormEvent } from 'react';
import { useMutation, useSuspenseQuery } from '@tanstack/react-query';
import { Navigate, useParams } from 'react-router';
import { Plus, ThumbsDown, ThumbsUp, X } from 'lucide-react';

import { deleteVisit, logVisit, updateVisit } from '../api/mutations';
import { placeQuery } from '../api/queries';
import type { DishRead, PlaceRead, VisitRead } from '../api/types';
import { PanelHeader, useGoBack } from '../components/PanelHeader';
import { FailedUploads, PendingPhotos, PhotoButtons, uploadAll, useNotifyFailed } from '../components/Photos';
import type { FailedUpload } from '../components/Photos';
import { useToast } from '../components/Toast';
import { DeleteButton } from '../components/ui/Dialog';
import { Field } from '../components/ui/Field';
import { StarsInput } from '../components/ui/Stars';
import { TokenInput } from '../components/ui/TokenInput';
import { daysAgo } from '../lib/format';
import { CURRENCIES, lastCurrency, parseAmount, rememberCurrency } from '../lib/money';
import { useTitle } from '../lib/useTitle';
import { useUnsaved } from '../lib/useUnsaved';

export function VisitFormPage() {
  const { id = '', visitId } = useParams();
  const { data: place } = useSuspenseQuery(placeQuery(id));
  const visit = place.visits.find((entry) => entry.id === visitId);
  if (visitId && !visit) return <Navigate to={`/places/${id}`} replace />;
  return <VisitForm key={visitId ?? 'new'} place={place} visit={visit} />;
}

function VisitForm({ place, visit }: { place: PlaceRead; visit?: VisitRead }) {
  const { notify } = useToast();
  const notifyFailed = useNotifyFailed();
  useTitle(`Visit to ${place.name}`);
  const goBack = useGoBack(`/places/${place.id}`);
  const [rating, setRating] = useState(visit?.my_rating ?? null);
  const [day, setDay] = useState<string | null>(visit ? visit.visited_on : daysAgo(0));
  const [notes, setNotes] = useState(visit?.notes ?? '');
  const [dishes, setDishes] = useState<DishRead[]>(visit?.dishes ?? []);
  const [companions, setCompanions] = useState(visit?.companions ?? []);
  const [amount, setAmount] = useState(visit?.spent ? `${visit.spent}` : visit?.spent === 0 ? '0' : '');
  const [currency, setCurrency] = useState(visit?.spent != null ? visit.currency : lastCurrency);
  const spent = parseAmount(amount);
  const [files, setFiles] = useState<File[]>([]);
  const [separate, setSeparate] = useState(false);
  // Set once the visit itself is stored and only photos are missing.
  const [stored, setStored] = useState<{ id: string; failed: FailedUpload[] }>();
  const snapshot = JSON.stringify([rating, day, notes, dishes, companions, amount, amount && currency, files.length]);
  const [initial] = useState(snapshot);
  const sameDay = visit || !day ? undefined : place.visits.find((entry) => entry.visited_on === day);

  const save = useMutation({
    mutationFn: async (again?: File[]) => {
      if (stored) return { id: stored.id, failed: await uploadAll(place.id, again ?? [], stored.id) };
      const input = {
        visited_on: day,
        notes,
        companions,
        spent: spent ?? null,
        currency,
        dishes: dishes.filter((dish) => dish.name.trim()),
        my_rating: rating,
      };
      const saved = visit
        ? await updateVisit(visit.id, input)
        : await logVisit(place.id, { ...input, separate: !!sameDay && separate });
      return { id: saved.id, failed: files.length > 0 ? await uploadAll(place.id, files, saved.id) : [] };
    },
    onSuccess: ({ failed }) => {
      if (spent) rememberCurrency(currency);
      notifyFailed(failed);
      if (failed.length === 0) notify(visit ? 'Visit changed' : 'Visit logged');
    },
  });
  const { question, release } = useUnsaved(stored !== undefined || snapshot !== initial, { saving: save.isPending });
  const leave = () => {
    release();
    goBack();
  };
  // Passed here rather than above, because these don't run if the user has already left.
  const send = (again?: File[]) =>
    save.mutate(again, {
      onSuccess: ({ id, failed }) => {
        if (failed.length > 0) setStored({ id, failed });
        else leave();
      },
    });

  const [tried, setTried] = useState(false);
  const nameless = dishes.findIndex((dish) => !dish.name.trim() && (dish.liked !== null || dish.remark.trim()));
  const submit = (event: FormEvent) => {
    event.preventDefault();
    setTried(true);
    if (nameless >= 0) document.getElementById(`dish-${nameless}`)?.focus();
    else if (spent === undefined) document.getElementById('spent')?.focus();
    else send();
  };
  // People who came along before are the likeliest companions.
  const known = [...new Set(place.visits.flatMap((entry) => entry.companions))];
  const knownDishes = [...new Set(place.visits.flatMap((entry) => entry.dishes.map((dish) => dish.name)))];

  if (stored) {
    return (
      <div className="flex min-h-full flex-col">
        <PanelHeader title={place.name} onBack={goBack} />
        <div className="px-5 py-5">
          <p className="mb-4">Your visit is saved.</p>
          <FailedUploads failed={stored.failed} busy={save.isPending} onRetry={send} onDiscard={leave} />
        </div>
        {question}
      </div>
    );
  }

  return (
    <form
      className="flex min-h-full flex-col"
      onSubmit={submit}
      onKeyDown={(event) => {
        // Enter in a dish means "done with this field", not "save the visit".
        if (event.key === 'Enter' && event.target instanceof HTMLInputElement) event.preventDefault();
      }}
    >
      {question}
      <PanelHeader title={visit ? 'Edit visit' : `Visit to ${place.name}`} onBack={goBack} />
      <div className="flex flex-1 flex-col gap-6 px-5 py-5">
        <div>
          <p className="mb-1 font-medium">How was it?</p>
          <StarsInput value={rating} onChange={setRating} />
          {visit && visit.ratings.some((entry) => !entry.mine) && (
            <p className="mt-1 text-muted">You only change your own rating.</p>
          )}
        </div>

        <DayInput day={day} onChange={setDay} />
        {sameDay && (
          <fieldset className="rounded-xl bg-accent-soft p-4">
            <legend className="sr-only">Visit on the same day</legend>
            <p className="font-medium">There is already a visit on this day.</p>
            {[false, true].map((value) => (
              <label key={`${value}`} className="flex min-h-11 items-center gap-3">
                <input type="radio" name="separate" className="h-5 w-5 accent-accent" checked={separate === value} onChange={() => setSeparate(value)} />
                {value ? 'Log a second visit' : 'Add to that visit'}
              </label>
            ))}
          </fieldset>
        )}

        <Field label="Notes">
          {(props) => (
            <textarea {...props} rows={3} maxLength={10_000} value={notes} placeholder="The pasta was great, the service slow" className="field field-sizing-content min-h-24" onChange={(event) => setNotes(event.target.value)} />
          )}
        </Field>

        <DishesInput dishes={dishes} nameless={tried ? nameless : -1} onChange={setDishes} suggestions={knownDishes} />
        <TokenInput label="Who came along?" value={companions} onChange={setCompanions} suggestions={known} placeholder="Names" />

        <SpentInput amount={amount} currency={currency} isWrong={spent === undefined} onAmount={setAmount} onCurrency={setCurrency} />

        <div>
          <p className="mb-1.5 font-medium">Photos</p>
          <PendingPhotos files={files} onRemove={(file) => setFiles(files.filter((known) => known !== file))} />
          <PhotoButtons onFiles={(added) => setFiles([...files, ...added])} />
        </div>
        {visit && (
          <DeleteButton
            label="Delete visit"
            question="Delete this visit?"
            detail="Its notes, dishes and all ratings go too. Photos stay with the place."
            onConfirm={async () => {
              await deleteVisit(visit.id);
              notify('Visit deleted');
              leave();
            }}
          />
        )}
      </div>
      <div className="sticky bottom-0 border-t border-line bg-surface px-3 py-2.5">
        <button type="submit" className="btn-primary w-full" disabled={save.isPending}>
          {save.isPending ? 'Saving' : 'Save visit'}
        </button>
      </div>
    </form>
  );
}

function DayInput({ day, onChange }: { day: string | null; onChange: (day: string | null) => void }) {
  const quick = [
    { label: 'Today', value: daysAgo(0) },
    { label: 'Yesterday', value: daysAgo(1) },
    { label: 'Some time ago', value: null },
  ];
  return (
    <fieldset>
      <legend className="mb-1.5 font-medium">When?</legend>
      <div className="flex flex-wrap gap-2">
        {quick.map(({ label, value }) => (
          <button key={label} type="button" className="chip" aria-pressed={day === value} onClick={() => onChange(value)}>
            {label}
          </button>
        ))}
        <input
          type="date"
          aria-label="Date"
          max={daysAgo(0)}
          value={day ?? ''}
          className="h-10 rounded-full border border-line bg-surface px-3.5"
          onChange={(event) => onChange(event.target.value || null)}
        />
      </div>
    </fieldset>
  );
}

interface SpentProps {
  amount: string;
  currency: string;
  isWrong: boolean;
  onAmount: (amount: string) => void;
  onCurrency: (currency: string) => void;
}

function SpentInput({ amount, currency, isWrong, onAmount, onCurrency }: SpentProps) {
  return (
    <div>
      <label htmlFor="spent" className="mb-1.5 block font-medium">
        What did you spend?
      </label>
      <div className="flex gap-2">
        <input
          id="spent"
          inputMode="decimal"
          autoComplete="off"
          value={amount}
          aria-invalid={isWrong}
          aria-describedby="spent-message"
          className="field flex-1 aria-[invalid=true]:border-danger"
          onChange={(event) => onAmount(event.target.value)}
        />
        <select aria-label="Currency" value={currency} className="field w-28" onChange={(event) => onCurrency(event.target.value)}>
          {[...new Set([currency, ...CURRENCIES])].sort().map((code) => (
            <option key={code}>{code}</option>
          ))}
        </select>
      </div>
      <p id="spent-message" role={isWrong ? 'alert' : undefined} className={`mt-1.5 text-[0.95rem] ${isWrong ? 'text-danger' : 'text-muted'}`}>
        {isWrong ? 'Write it like 84.50 or 1200.' : 'The whole bill, for everyone together.'}
      </p>
    </div>
  );
}

function DishesInput({ dishes, nameless, onChange, suggestions }: { dishes: DishRead[]; nameless: number; onChange: (dishes: DishRead[]) => void; suggestions: string[] }) {
  const update = (index: number, change: Partial<DishRead>) =>
    onChange(dishes.map((dish, position) => (position === index ? { ...dish, ...change } : dish)));
  return (
    <fieldset>
      <legend className="mb-1.5 font-medium">What did you have?</legend>
      <datalist id="known-dishes">
        {suggestions.map((name) => (
          <option key={name} value={name} />
        ))}
      </datalist>
      <ul className="flex flex-col gap-3">
        {dishes.map((dish, index) => (
          <li key={index} className="flex flex-col gap-2 rounded-xl border border-line p-3">
            <div className="flex gap-1">
              <input
                id={`dish-${index}`}
                aria-label="Dish"
                aria-invalid={index === nameless}
                placeholder="Vitello tonnato"
                list="known-dishes"
                maxLength={200}
                autoFocus={!dish.name}
                value={dish.name}
                className="field flex-1 aria-[invalid=true]:border-danger"
                onChange={(event) => update(index, { name: event.target.value })}
              />
              <button type="button" aria-label={`Remove ${dish.name || 'dish'}`} className="btn-icon" onClick={() => onChange(dishes.filter((_, position) => position !== index))}>
                <X className="h-5 w-5" />
              </button>
            </div>
            {index === nameless && (
              <p role="alert" className="text-[0.95rem] text-danger">
                Which dish was it?
              </p>
            )}
            <div className="flex gap-2">
              <button type="button" aria-label="Liked it" aria-pressed={dish.liked === true} className="chip px-3" onClick={() => update(index, { liked: dish.liked === true ? null : true })}>
                <ThumbsUp className="h-5 w-5" />
              </button>
              <button type="button" aria-label="Didn’t like it" aria-pressed={dish.liked === false} className="chip px-3" onClick={() => update(index, { liked: dish.liked === false ? null : false })}>
                <ThumbsDown className="h-5 w-5" />
              </button>
              <input aria-label="Remark" placeholder="Remark" maxLength={500} value={dish.remark} className="field min-h-10 py-1" onChange={(event) => update(index, { remark: event.target.value })} />
            </div>
          </li>
        ))}
      </ul>
      <button type="button" className={`btn-secondary w-full ${dishes.length > 0 ? 'mt-3' : ''}`} onClick={() => onChange([...dishes, { name: '', liked: null, remark: '' }])}>
        <Plus className="h-5 w-5" />
        Add a dish
      </button>
    </fieldset>
  );
}
