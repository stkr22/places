import { useEffect, useEffectEvent, useState } from 'react';
import type { FormEvent } from 'react';
import { flushSync } from 'react-dom';
import { useMutation, useQuery, useSuspenseQuery } from '@tanstack/react-query';
import { Link, useNavigate, useParams } from 'react-router';
import { ChevronDown, LoaderCircle, LocateFixed, MapPinned, Search } from 'lucide-react';

import { useMapStart } from '../api/hooks/useProfile';
import { deletePlace, savePlace } from '../api/mutations';
import { categoriesQuery, lookupQuery, placeQuery, similarQuery, tagsQuery } from '../api/queries';
import type { Candidate, MapStart, OpeningHours, PlaceRead } from '../api/types';
import { LocationPicker } from '../components/map/LocationPicker';
import { PanelHeader, useGoBack } from '../components/PanelHeader';
import { useToast } from '../components/Toast';
import { DeleteButton } from '../components/ui/Dialog';
import { Field } from '../components/ui/Field';
import { PriceChoice } from '../components/ui/Price';
import { TokenInput } from '../components/ui/TokenInput';
import { formatDistance } from '../lib/format';
import { GEOLOCATION_HELP, startGeolocation, useGeolocation } from '../lib/geolocation';
import type { Point } from '../lib/geolocation';
import { formatRanges, hasHours, parseRanges, WEEKDAY_LABELS, WEEKDAYS } from '../lib/hours';
import type { Weekday } from '../lib/hours';
import { iconFor } from '../lib/icons';
import { useTitle } from '../lib/useTitle';
import { useUnsaved } from '../lib/useUnsaved';

export function PlaceFormPage() {
  const { id } = useParams();
  return id ? <EditPlace id={id} /> : <PlaceForm />;
}

function EditPlace({ id }: { id: string }) {
  const { data } = useSuspenseQuery(placeQuery(id));
  return <PlaceForm key={id} place={data} />;
}

type HoursText = Record<Weekday, string>;

const emptyHours = (): HoursText => ({ mon: '', tue: '', wed: '', thu: '', fri: '', sat: '', sun: '' });

function PlaceForm({ place }: { place?: PlaceRead }) {
  const navigate = useNavigate();
  const { notify } = useToast();
  useTitle(place ? `Edit ${place.name}` : 'Add a place');
  const goBack = useGoBack(place ? `/places/${place.id}` : '/');
  const { data: categories = [] } = useQuery(categoriesQuery);
  const { data: tags = [] } = useQuery(tagsQuery);

  const [point, setPoint] = useState<Point | undefined>(place && { lat: place.lat, lon: place.lon });
  const [zoom, setZoom] = useState<number>();
  const [fields, setFields] = useState({
    name: place?.name ?? '',
    address: place?.address ?? '',
    notes: place?.notes ?? '',
    website: place?.website ?? '',
    phone: place?.phone ?? '',
    reservation_url: place?.reservation_url ?? '',
    reservation_hint: place?.reservation_hint ?? '',
    opening_hours_note: place?.opening_hours_note ?? '',
    timezone: place?.timezone ?? '',
    google_maps_url: place?.google_maps_url ?? '',
    apple_maps_url: place?.apple_maps_url ?? '',
  });
  const osmId = place?.matches.find(({ provider, status }) => provider === 'osm' && status === 'linked')?.external_id;
  const [knownOsm] = useState(osmId ? `https://www.openstreetmap.org/${osmId}` : '');
  const [osm, setOsm] = useState(knownOsm);
  const [categoryId, setCategoryId] = useState(place?.category.id);
  const [placeTags, setPlaceTags] = useState(place?.tags ?? []);
  const [price, setPrice] = useState(place?.price_level ?? null);
  const [hours, setHours] = useState<HoursText>(() => {
    const text = emptyHours();
    const stored = place?.opening_hours;
    if (stored) WEEKDAYS.forEach((day) => (text[day] = formatRanges(stored[day])));
    return text;
  });
  const [tried, setTried] = useState(false);
  // Not derived from the hours: the section would close while someone types them.
  const [showsMore, setShowsMore] = useState(!!place);
  const snapshot = JSON.stringify([point, fields, categoryId, placeTags, price, hours, osm]);
  const [initial] = useState(snapshot);
  const set = (change: Partial<typeof fields>) => setFields({ ...fields, ...change });

  const category = categories.find(({ id }) => id === categoryId);
  const wrongDays = WEEKDAYS.filter((day) => !parseRanges(hours[day]));
  const complete = !!point && !!fields.name.trim() && !!categoryId && wrongDays.length === 0;

  const { data: similar = [] } = useQuery({
    ...similarQuery(fields.name.trim(), point?.lat ?? 0, point?.lon ?? 0),
    enabled: !place && !!point && fields.name.trim().length > 2,
  });

  const save = useMutation({
    mutationFn: () => {
      const parsed = Object.fromEntries(WEEKDAYS.map((day) => [day, parseRanges(hours[day]) ?? []])) as unknown as OpeningHours;
      return savePlace(place?.id, {
        ...fields,
        ...point,
        category_id: categoryId,
        tags: placeTags,
        price_level: price,
        opening_hours: hasHours(parsed) ? parsed : null,
        // Left out if untouched: the worker may have found the entry while the form was open.
        ...(osm.trim() !== knownOsm && { osm_id: osm.trim() }),
      });
    },
    onSuccess: () => notify(place ? 'Place changed' : 'Place added'),
  });
  const { question, release } = useUnsaved(snapshot !== initial, { saving: save.isPending });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    // At once, so that the messages are there to scroll to.
    flushSync(() => {
      setTried(true);
      if (wrongDays.length > 0) setShowsMore(true);
    });
    if (!complete) {
      const wrong = event.currentTarget.querySelector<HTMLElement>('[data-wrong], [aria-invalid="true"]');
      wrong?.scrollIntoView({ block: 'center' });
      wrong?.focus({ preventScroll: true });
      return;
    }
    save.mutate(undefined, {
      // Runs only while the form is still open; whoever left in the meantime stays where they went.
      onSuccess: (saved) => {
        release();
        if (place) goBack();
        else void navigate(`/places/${saved.id}`, { replace: true });
      },
    });
  };

  return (
    <form noValidate className="flex min-h-full flex-col" onSubmit={submit}>
      {question}
      <PanelHeader title={place ? 'Edit place' : 'Add a place'} onBack={goBack} />
      <div className="flex flex-1 flex-col gap-6 px-5 py-5">
        <WhereInput
          point={point}
          autoFocus={!place}
          onPoint={(next, nextZoom) => {
            setPoint(next);
            setZoom(nextZoom);
          }}
          onCandidate={(candidate) => {
            setPoint({ lat: candidate.lat, lon: candidate.lon });
            // An address has no name of its own, and what was typed already stays.
            const isAddress = candidate.address.startsWith(candidate.name);
            set({ address: candidate.address, timezone: candidate.timezone, name: fields.name || (isAddress ? '' : candidate.name) });
          }}
        />
        {point && <LocationPicker value={point} zoom={zoom} category={category} onChange={setPoint} />}
        {tried && !point && (
          <p role="alert" data-wrong className="-mt-3 text-danger">
            Choose where the place is.
          </p>
        )}

        <Field label="Name" error={tried && !fields.name.trim() ? 'Give the place a name.' : undefined}>
          {(props) => <input {...props} value={fields.name} maxLength={200} autoComplete="off" className="field" onChange={(event) => set({ name: event.target.value })} />}
        </Field>
        {similar.length > 0 && (
          <p role="status" className="-mt-3 rounded-xl bg-accent-soft p-4">
            You may have this one already:{' '}
            {similar.map(({ id, name, distance_m }) => (
              <Link key={id} to={`/places/${id}`} className="mr-2 font-medium underline underline-offset-4">
                {name} ({formatDistance(distance_m)} away)
              </Link>
            ))}
          </p>
        )}

        <fieldset>
          <legend className="mb-1.5 font-medium">Category</legend>
          <div className="flex flex-wrap gap-2">
            {categories.map(({ id, name, icon }) => {
              const Icon = iconFor(icon);
              return (
                <button key={id} type="button" className="chip" aria-pressed={id === categoryId} onClick={() => setCategoryId(id)}>
                  <Icon className="h-4 w-4" />
                  {name}
                </button>
              );
            })}
          </div>
          {tried && !categoryId && (
            <p role="alert" data-wrong className="mt-1.5 text-danger">
              Choose a category.
            </p>
          )}
        </fieldset>

        <PriceChoice chosen={price ? [price] : []} onToggle={(level) => setPrice(price === level ? null : level)} />

        <TokenInput label="Tags" value={placeTags} onChange={(next) => setPlaceTags(next.map((tag) => tag.toLowerCase()))} suggestions={tags.map(({ name }) => name)} placeholder="italian, summer" />
        <Field label="Notes">
          {(props) => <textarea {...props} rows={3} maxLength={10_000} value={fields.notes} placeholder="Ask for a table in the courtyard" className="field field-sizing-content min-h-24" onChange={(event) => set({ notes: event.target.value })} />}
        </Field>

        <details className="group border-t border-line pt-2" open={showsMore} onToggle={(event) => setShowsMore(event.currentTarget.open)}>
          <summary className="flex min-h-11 list-none items-center justify-between font-medium [&::-webkit-details-marker]:hidden">
            Address, contact and opening hours
            <ChevronDown className="h-5 w-5 text-muted transition-transform group-open:rotate-180" />
          </summary>
          <div className="flex flex-col gap-5 pt-3">
            <Field label="Address">
              {(props) => <input {...props} value={fields.address} maxLength={500} className="field" onChange={(event) => set({ address: event.target.value })} />}
            </Field>
            <Field label="Website">
              {(props) => <input {...props} type="url" inputMode="url" value={fields.website} className="field" onChange={(event) => set({ website: event.target.value })} />}
            </Field>
            <Field label="Phone">
              {(props) => <input {...props} type="tel" value={fields.phone} maxLength={50} className="field" onChange={(event) => set({ phone: event.target.value })} />}
            </Field>
            <Field label="Link for reservations">
              {(props) => <input {...props} type="url" inputMode="url" value={fields.reservation_url} className="field" onChange={(event) => set({ reservation_url: event.target.value })} />}
            </Field>
            <Field label="How to reserve">
              {(props) => <input {...props} value={fields.reservation_hint} maxLength={500} placeholder="By phone, a week ahead" className="field" onChange={(event) => set({ reservation_hint: event.target.value })} />}
            </Field>
            <HoursInput hours={hours} wrongDays={wrongDays} onChange={setHours} />
            <Field label="Exceptions">
              {(props) => <input {...props} value={fields.opening_hours_note} maxLength={500} placeholder="Closed in August" className="field" onChange={(event) => set({ opening_hours_note: event.target.value })} />}
            </Field>
          </div>
        </details>

        <details className="group -mt-4 border-t border-line pt-2">
          <summary className="flex min-h-11 list-none items-center justify-between font-medium [&::-webkit-details-marker]:hidden">
            Links to map apps
            <ChevronDown className="h-5 w-5 text-muted transition-transform group-open:rotate-180" />
          </summary>
          <div className="flex flex-col gap-5 pt-3">
            <p className="text-muted">Only needed if the app picks the wrong entry. In the map app, choose “Share” and copy the link.</p>
            <Field label="Google Maps">
              {(props) => (
                <>
                  <input {...props} type="url" inputMode="url" value={fields.google_maps_url} placeholder="https://maps.app.goo.gl/…" className="field" onChange={(event) => set({ google_maps_url: event.target.value })} />
                  {place && !place.google_maps_url && !fields.google_maps_url && <WithoutLink href={place.links.google} does="searches for the name and address" />}
                </>
              )}
            </Field>
            <Field label="Apple Maps">
              {(props) => (
                <>
                  <input {...props} type="url" inputMode="url" value={fields.apple_maps_url} placeholder="https://maps.apple.com/…" className="field" onChange={(event) => set({ apple_maps_url: event.target.value })} />
                  {place && !place.apple_maps_url && !fields.apple_maps_url && <WithoutLink href={place.links.apple} does="shows a pin with the name" />}
                </>
              )}
            </Field>
            <Field label="OpenStreetMap">
              {(props) => <input {...props} value={osm} placeholder="https://www.openstreetmap.org/node/…" className="field" onChange={(event) => setOsm(event.target.value)} />}
            </Field>
          </div>
        </details>

        {place && (
          <DeleteButton
            label="Delete place"
            question={`Delete ${place.name}?`}
            detail="All its visits, ratings and photos go too. This can’t be undone."
            onConfirm={async () => {
              await deletePlace(place.id);
              notify('Place deleted');
              release();
              // The entry before this one in the history is the page of the place that is now gone.
              const { idx } = (window.history.state ?? {}) as { idx?: number };
              if (idx && idx >= 2) void navigate(-2);
              else void navigate('/', { replace: true });
            }}
          />
        )}
      </div>
      <div className="sticky bottom-0 z-10 border-t border-line bg-surface px-3 py-2.5">
        <button type="submit" className="btn-primary w-full" disabled={save.isPending}>
          {save.isPending ? 'Saving' : place ? 'Save changes' : 'Add place'}
        </button>
      </div>
    </form>
  );
}

/** An empty field is no missing link: the buttons work all the same, which this lets people check. */
function WithoutLink({ href, does }: { href: string; does: string }) {
  return (
    <span className="mt-1.5 block text-[0.95rem] text-muted">
      Without a link, the app {does}.{' '}
      <a href={href} target="_blank" rel="noreferrer" className="underline underline-offset-4">
        Try it
      </a>
    </span>
  );
}

interface WhereProps {
  point?: Point;
  autoFocus: boolean;
  onPoint: (point: Point, zoom?: number) => void;
  onCandidate: (candidate: Candidate) => void;
}

function WhereInput({ point, autoFocus, onPoint, onCandidate }: WhereProps) {
  const [text, setText] = useState('');
  const [query, setQuery] = useState('');
  // Holds the point known when the position was asked for.
  const [asked, setAsked] = useState<{ point?: Point }>();
  const wantsPosition = asked !== undefined;
  const { position, status } = useGeolocation();
  const mapStart = useMapStart();
  useEffect(() => {
    const timer = setTimeout(() => setQuery(text.trim()), 350);
    return () => clearTimeout(timer);
  }, [text]);
  const { data: found, isFetching, isError } = useQuery({ ...lookupQuery(query), enabled: query.length > 2 });

  const use = useEffectEvent((found: Point) => onPoint(found));
  useEffect(() => {
    if (!asked) return;
    if (asked.point !== point) {
      // Finding the position took so long that another point was chosen meanwhile.
      setAsked(undefined);
    } else if (position) {
      setAsked(undefined);
      use({ lat: position.lat, lon: position.lon });
    }
  }, [asked, point, position]);
  const help = wantsPosition ? GEOLOCATION_HELP[status] : undefined;
  const showResults = query.length > 2 && text.trim().length > 2;

  return (
    <div>
      <Field label={point ? 'Look up an address' : 'Where is it?'}>
        {(props) => (
          <span className="relative block">
            <Search className="pointer-events-none absolute left-3 top-3 h-5 w-5 text-faint" />
            <input
              {...props}
              type="search"
              value={text}
              autoFocus={autoFocus}
              autoComplete="off"
              enterKeyHint="search"
              placeholder="Name or address"
              className="field pl-10"
              onChange={(event) => setText(event.target.value)}
              onKeyDown={(event) => {
                // Enter searches; it must not submit the half-filled form.
                if (event.key === 'Enter') {
                  event.preventDefault();
                  setQuery(text.trim());
                }
              }}
            />
            {isFetching && <LoaderCircle className="absolute right-3 top-3 h-5 w-5 animate-spin text-muted" />}
          </span>
        )}
      </Field>
      {showResults && found && (
        <ul aria-label="Matches" className="mt-2 divide-y divide-line overflow-hidden rounded-xl border border-line">
          {found.map((candidate) => (
            <li key={`${candidate.name}${candidate.lat}${candidate.lon}`}>
              <button
                type="button"
                className="block min-h-12 w-full px-4 py-2 text-left hover:bg-canvas"
                onClick={() => {
                  setText('');
                  setQuery('');
                  onCandidate(candidate);
                }}
              >
                <span className="block font-medium">{candidate.name}</span>
                <span className="block text-[0.95rem] text-muted">{candidate.address}</span>
              </button>
            </li>
          ))}
          {found.length === 0 && <li className="px-4 py-3 text-muted">Nothing found. Try the street, or set the pin yourself.</li>}
        </ul>
      )}
      {showResults && isError && (
        <p role="alert" className="mt-2 text-warn">
          The address lookup doesn’t answer right now. Set the pin yourself.
        </p>
      )}
      <div className="mt-2 flex flex-wrap gap-2">
        <button
          type="button"
          className="chip"
          onClick={() => {
            startGeolocation();
            setAsked({ point });
          }}
        >
          <LocateFixed className={`h-4 w-4 ${wantsPosition && !help ? 'animate-pulse' : ''}`} />
          Where I am
        </button>
        {!point && (
          <button
            type="button"
            className="chip"
            onClick={() => {
              const { lat, lon, zoom }: MapStart | (Point & { zoom?: number }) = lastMapCenter() ?? mapStart;
              onPoint({ lat, lon }, zoom);
            }}
          >
            <MapPinned className="h-4 w-4" />
            Set the pin on a map
          </button>
        )}
      </div>
      {help && (
        <p role="alert" className="mt-2 text-warn">
          {help}
        </p>
      )}
    </div>
  );
}

/** The picker starts where the main map was, which is likely close to the place. */
function lastMapCenter(): (Point & { zoom?: number }) | undefined {
  try {
    const { center, zoom } = JSON.parse(localStorage.getItem('places.map-view') ?? '') as { center: [number, number]; zoom: number };
    if (center.every(Number.isFinite)) return { lat: center[1], lon: center[0], zoom };
  } catch {
    // Nothing stored.
  }
  return undefined;
}

function HoursInput({ hours, wrongDays, onChange }: { hours: HoursText; wrongDays: Weekday[]; onChange: (hours: HoursText) => void }) {
  return (
    <fieldset>
      <legend className="mb-1 font-medium">Opening hours</legend>
      <p id="hours-hint" className="mb-2 text-[0.95rem] text-muted">
        For example 12-14:30, 18-22. Leave closed days empty.
      </p>
      <div className="flex flex-col gap-2">
        {WEEKDAYS.map((day) => (
          <label key={day} className="flex items-center gap-3">
            <span className="w-24 shrink-0">{WEEKDAY_LABELS[day]}</span>
            <input value={hours[day]} aria-describedby="hours-hint" aria-invalid={wrongDays.includes(day)} className="field aria-[invalid=true]:border-danger" onChange={(event) => onChange({ ...hours, [day]: event.target.value })} />
          </label>
        ))}
      </div>
      {wrongDays.length > 0 && (
        <p role="alert" className="mt-2 text-danger">
          Check {wrongDays.map((day) => WEEKDAY_LABELS[day]).join(', ')}: times look like 18-22 or 18:30-22:00.
        </p>
      )}
      {hours.mon.trim() && (
        <button type="button" className="mt-1 min-h-11 underline underline-offset-4" onClick={() => onChange(Object.fromEntries(WEEKDAYS.map((day) => [day, hours.mon])) as HoursText)}>
          Same hours every day
        </button>
      )}
    </fieldset>
  );
}
