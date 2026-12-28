import { useEffect, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Bike, Car, CircleDot, Footprints, LocateFixed, Map as MapIcon, MapPinned, TrainFront } from 'lucide-react';

import { areaQuery, categoriesQuery, collectionsQuery, lookupQuery, tagsQuery } from '../api/queries';
import type { Candidate } from '../api/types';
import { inTreeOrder } from '../lib/collections';
import { MAX_MINUTES, MODE_LABELS, MODES, RADII_KM } from '../lib/filters';
import type { Filters, Reach } from '../lib/filters';
import { GEOLOCATION_HELP, startGeolocation, useGeolocation } from '../lib/geolocation';
import { iconFor } from '../lib/icons';
import { PRICE_LEVELS, priceSign } from '../lib/money';
import { Dialog } from './ui/Dialog';

interface Props {
  filters: Filters;
  onApply: (filters: Filters) => void;
  onClose: () => void;
}

const toggle = <T,>(list: T[], item: T) => (list.includes(item) ? list.filter((known) => known !== item) : [...list, item]);

/** Outside sources bring over a hundred tags; more than this many hide the collections below. */
const COMMON_TAGS = 15;

export function FilterDialog({ filters, onApply, onClose }: Props) {
  const [draft, setDraft] = useState(filters);
  const { data: categories = [] } = useQuery(categoriesQuery);
  const { data: tags = [] } = useQuery(tagsQuery);
  const [showsAllTags, setShowsAllTags] = useState(false);
  const shownTags = showsAllTags ? tags : tags.filter(({ name }, index) => index < COMMON_TAGS || filters.tags.includes(name));
  const { data: collections = [] } = useQuery(collectionsQuery);
  return (
    <Dialog
      title="Filters"
      onClose={onClose}
      footer={
        <>
          <button
            type="button"
            className="btn-secondary"
            onClick={() => setDraft({ ...draft, categories: [], tags: [], prices: [], minRating: undefined, collection: undefined })}
          >
            Reset
          </button>
          <button type="button" className="btn-primary" onClick={() => onApply(draft)}>
            Show places
          </button>
        </>
      }
    >
      <div className="flex flex-col gap-6">
        <Group label="Category">
          {categories.map(({ id, name, icon }) => {
            const Icon = iconFor(icon);
            return (
              <button
                key={id}
                type="button"
                className="chip"
                aria-pressed={draft.categories.includes(id)}
                onClick={() => setDraft({ ...draft, categories: toggle(draft.categories, id) })}
              >
                <Icon className="h-4 w-4" />
                {name}
              </button>
            );
          })}
        </Group>
        <Group label="Average rating">
          {[3, 4, 4.5].map((rating) => (
            <button
              key={rating}
              type="button"
              className="chip"
              aria-pressed={draft.minRating === rating}
              onClick={() => setDraft({ ...draft, minRating: draft.minRating === rating ? undefined : rating })}
            >
              {rating} and up
            </button>
          ))}
        </Group>
        <Group label="Price">
          {PRICE_LEVELS.map((level) => (
            <button
              key={level}
              type="button"
              aria-label={`Price level ${level} of 4`}
              className="chip"
              aria-pressed={draft.prices.includes(level)}
              onClick={() => setDraft({ ...draft, prices: toggle(draft.prices, level) })}
            >
              {priceSign(level)}
            </button>
          ))}
        </Group>
        {tags.length > 0 && (
          <Group label="Tags">
            {shownTags.map(({ name }) => (
              <button
                key={name}
                type="button"
                className="chip"
                aria-pressed={draft.tags.includes(name)}
                onClick={() => setDraft({ ...draft, tags: toggle(draft.tags, name) })}
              >
                {name}
              </button>
            ))}
            {shownTags.length < tags.length && (
              <button type="button" className="min-h-11 px-2 underline underline-offset-4" onClick={() => setShowsAllTags(true)}>
                Show all {tags.length} tags
              </button>
            )}
          </Group>
        )}
        {collections.length > 0 && (
          <Group label="Collection">
            {inTreeOrder(collections).map(({ id, name }) => (
              <button
                key={id}
                type="button"
                className="chip"
                aria-pressed={draft.collection === id}
                onClick={() => setDraft({ ...draft, collection: draft.collection === id ? undefined : id })}
              >
                {name}
              </button>
            ))}
          </Group>
        )}
      </div>
    </Dialog>
  );
}

function Group({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <fieldset>
      <legend className="mb-2 font-medium">{label}</legend>
      <div className="flex flex-wrap gap-2">{children}</div>
    </fieldset>
  );
}

type Limit = Exclude<Reach, 'area'>;
const REACH_ICONS: Record<Limit, typeof Bike> = { walk: Footprints, bike: Bike, transit: TrainFront, car: Car, radius: CircleDot };
const REACHES: Limit[] = [...MODES, 'radius'];

interface NearbyProps extends Props {
  /** Closes the dialog and lets the user tap the map. */
  onPickPoint: (filters: Filters) => void;
}

export function NearbyDialog({ filters, onApply, onClose, onPickPoint }: NearbyProps) {
  const [chosen, setDraft] = useState<Filters>({ ...filters, near: filters.near ?? 'me' });
  const { status } = useGeolocation();
  const point = typeof chosen.near === 'object' ? chosen.near : undefined;
  const hasName = !!point && !!chosen.nearName;
  const { data: area, isFetching } = useQuery({ ...areaQuery(chosen.nearName ?? '', point ?? { lat: 0, lon: 0 }), enabled: hasName });
  const help = chosen.near === 'me' ? GEOLOCATION_HELP[status] : undefined;
  // Whoever names a city means the city, not the way there; a choice already made stays.
  const [choseReach, setChoseReach] = useState(!!filters.near);
  const draft: Filters = hasName && area && !choseReach ? { ...chosen, mode: 'area', area: area.id } : chosen;
  const isRadius = draft.mode === 'radius';
  // Applied before the answer, the choice would silently mean the radius.
  const isWaiting = hasName && isFetching && !choseReach;
  return (
    <Dialog
      title="Where?"
      onClose={onClose}
      footer={
        <>
          {filters.near && (
            <button type="button" className="btn-secondary" onClick={() => onApply({ ...filters, near: undefined })}>
              Turn off
            </button>
          )}
          <button
            type="button"
            className="btn-primary"
            disabled={!!help || isWaiting}
            onClick={() => {
              if (draft.near === 'me') startGeolocation();
              onApply(draft);
            }}
          >
            {isWaiting ? 'Looking for borders' : 'Show places'}
          </button>
        </>
      }
    >
      <div className="flex flex-col gap-6">
        <Group label="Around">
          <button
            type="button"
            className="chip"
            aria-pressed={draft.near === 'me'}
            onClick={() => {
              startGeolocation();
              setDraft({ ...draft, near: 'me', nearName: undefined, mode: draft.mode === 'area' ? 'radius' : draft.mode });
            }}
          >
            <LocateFixed className="h-4 w-4" />
            Where I am
          </button>
          <button type="button" className="chip" aria-pressed={draft.near !== 'me' && !draft.nearName} onClick={() => onPickPoint({ ...draft, mode: draft.mode === 'area' ? 'radius' : draft.mode })}>
            <MapPinned className="h-4 w-4" />
            {typeof draft.near === 'object' && !draft.nearName ? 'Another point on the map' : 'A point on the map'}
          </button>
          {draft.nearName && (
            <button type="button" className="chip" aria-pressed>
              {draft.nearName}
            </button>
          )}
          <PlaceLookup
            onChoose={({ name, lat, lon }) => {
              const keepsReach = choseReach && draft.mode !== 'area';
              setChoseReach(keepsReach);
              setDraft({ ...draft, near: { lat, lon }, nearName: name, area: undefined, mode: keepsReach ? draft.mode : 'radius' });
            }}
          />
          {help && (
            <p role="alert" className="text-warn">
              {help}
            </p>
          )}
        </Group>
        <fieldset>
          <legend className="mb-2 font-medium">Within reach</legend>
          {hasName && area && (
            <button
              type="button"
              aria-pressed={draft.mode === 'area'}
              className="mb-2 flex min-h-12 w-full items-center justify-center gap-2 rounded-xl border border-line px-4 font-medium hover:border-line-strong aria-pressed:border-accent aria-pressed:bg-accent aria-pressed:text-on-accent"
              onClick={() => {
                setChoseReach(true);
                setDraft({ ...draft, mode: 'area', area: area.id });
              }}
            >
              <MapIcon className="h-5 w-5" />
              Within the borders of {draft.nearName}
            </button>
          )}
          <div className="grid grid-cols-5 gap-2">
            {REACHES.map((mode) => {
              const Icon = REACH_ICONS[mode];
              return (
                <button
                  key={mode}
                  type="button"
                  aria-pressed={draft.mode === mode}
                  className="flex h-18 flex-col items-center justify-center gap-1 rounded-xl border border-line text-[0.95rem] font-medium hover:border-line-strong aria-pressed:border-accent aria-pressed:bg-accent aria-pressed:text-on-accent"
                  onClick={() => {
                    setChoseReach(true);
                    setDraft({ ...draft, mode, minutes: mode === 'radius' ? draft.minutes : Math.min(draft.minutes, MAX_MINUTES[mode]) });
                  }}
                >
                  <Icon className="h-6 w-6" />
                  {mode === 'radius' ? 'Radius' : MODE_LABELS[mode]}
                </button>
              );
            })}
          </div>
        </fieldset>
        {draft.mode !== 'area' && (
          <label className="block">
            <span className="mb-1 flex items-baseline justify-between font-medium">
              At most
              <output className="font-sign text-3xl font-bold tabular-nums">{isRadius ? `${draft.km} km` : `${draft.minutes} min`}</output>
            </span>
            <input
              type="range"
              {...(draft.mode === 'radius'
                ? { min: 0, max: RADII_KM.length - 1, step: 1, value: RADII_KM.findIndex((km) => km === draft.km), 'aria-valuetext': `${draft.km} km` }
                : { min: 5, max: MAX_MINUTES[draft.mode], step: 5, value: draft.minutes })}
              aria-label={isRadius ? 'Distance at most' : 'Minutes at most'}
              className="h-11 w-full accent-accent"
              onChange={(event) => {
                const value = Number(event.target.value);
                setChoseReach(true);
                setDraft(isRadius ? { ...draft, km: RADII_KM[value] ?? draft.km } : { ...draft, minutes: value });
              }}
            />
          </label>
        )}
      </div>
    </Dialog>
  );
}

function PlaceLookup({ onChoose }: { onChoose: (candidate: Candidate) => void }) {
  const [text, setText] = useState('');
  const [query, setQuery] = useState('');
  useEffect(() => {
    const timer = setTimeout(() => setQuery(text.trim()), 350);
    return () => clearTimeout(timer);
  }, [text]);
  const isLong = query.length > 2 && text.trim().length > 2;
  const { data: found, isError } = useQuery({ ...lookupQuery(query), enabled: isLong });
  return (
    <div className="w-full">
      <input
        type="search"
        aria-label="A city or address"
        placeholder="City or address"
        autoComplete="off"
        value={text}
        className="field"
        onChange={(event) => setText(event.target.value)}
      />
      {isLong && found && (
        <ul aria-label="Matches" className="mt-2 divide-y divide-line overflow-hidden rounded-xl border border-line">
          {found.slice(0, 5).map((candidate) => (
            <li key={`${candidate.name}${candidate.lat}${candidate.lon}`}>
              <button
                type="button"
                className="block min-h-12 w-full px-4 py-2 text-left hover:bg-canvas"
                onClick={() => {
                  setText('');
                  onChoose(candidate);
                }}
              >
                <span className="block font-medium">{candidate.name}</span>
                <span className="block text-[0.95rem] text-muted">{candidate.address}</span>
              </button>
            </li>
          ))}
          {found.length === 0 && <li className="px-4 py-3 text-muted">Nothing found.</li>}
        </ul>
      )}
      {isLong && isError && (
        <p role="alert" className="mt-2 text-warn">
          The address lookup doesn’t answer right now. Pick a point on the map instead.
        </p>
      )}
    </div>
  );
}
