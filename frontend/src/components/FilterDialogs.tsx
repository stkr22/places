import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Bike, Car, Footprints, LocateFixed, MapPinned, TrainFront } from 'lucide-react';

import { categoriesQuery, collectionsQuery, tagsQuery } from '../api/queries';
import { inTreeOrder } from '../lib/collections';
import { MAX_MINUTES, MODE_LABELS, MODES } from '../lib/filters';
import type { Filters, Mode } from '../lib/filters';
import { GEOLOCATION_HELP, startGeolocation, useGeolocation } from '../lib/geolocation';
import { iconFor } from '../lib/icons';
import { Dialog } from './ui/Dialog';

interface Props {
  filters: Filters;
  onApply: (filters: Filters) => void;
  onClose: () => void;
}

const toggle = (list: string[], item: string) => (list.includes(item) ? list.filter((known) => known !== item) : [...list, item]);

export function FilterDialog({ filters, onApply, onClose }: Props) {
  const [draft, setDraft] = useState(filters);
  const { data: categories = [] } = useQuery(categoriesQuery);
  const { data: tags = [] } = useQuery(tagsQuery);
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
            onClick={() => setDraft({ ...draft, categories: [], tags: [], minRating: undefined, collection: undefined })}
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
        {tags.length > 0 && (
          <Group label="Tags">
            {tags.map(({ name }) => (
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

const MODE_ICONS: Record<Mode, typeof Bike> = { walk: Footprints, bike: Bike, transit: TrainFront, car: Car };

interface NearbyProps extends Props {
  /** Closes the dialog and lets the user tap the map. */
  onPickPoint: (filters: Filters) => void;
}

export function NearbyDialog({ filters, onApply, onClose, onPickPoint }: NearbyProps) {
  const [draft, setDraft] = useState<Filters>({ ...filters, near: filters.near ?? 'me' });
  const { status } = useGeolocation();
  const help = draft.near === 'me' ? GEOLOCATION_HELP[status] : undefined;
  const limit = MAX_MINUTES[draft.mode];
  return (
    <Dialog
      title="What’s nearby?"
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
            disabled={!!help}
            onClick={() => {
              if (draft.near === 'me') startGeolocation();
              onApply(draft);
            }}
          >
            Show places
          </button>
        </>
      }
    >
      <div className="flex flex-col gap-6">
        <Group label="Starting from">
          <button
            type="button"
            className="chip"
            aria-pressed={draft.near === 'me'}
            onClick={() => {
              startGeolocation();
              setDraft({ ...draft, near: 'me' });
            }}
          >
            <LocateFixed className="h-4 w-4" />
            Where I am
          </button>
          <button type="button" className="chip" aria-pressed={draft.near !== 'me'} onClick={() => onPickPoint(draft)}>
            <MapPinned className="h-4 w-4" />
            {typeof draft.near === 'object' ? 'Another point on the map' : 'A point on the map'}
          </button>
          {help && (
            <p role="alert" className="text-warn">
              {help}
            </p>
          )}
        </Group>
        <fieldset>
          <legend className="mb-2 font-medium">Getting there</legend>
          <div className="grid grid-cols-4 gap-2">
            {MODES.map((mode) => {
              const Icon = MODE_ICONS[mode];
              return (
                <button
                  key={mode}
                  type="button"
                  aria-pressed={draft.mode === mode}
                  className="flex h-18 flex-col items-center justify-center gap-1 rounded-xl border border-line text-[0.95rem] font-medium hover:border-line-strong aria-pressed:border-accent aria-pressed:bg-accent aria-pressed:text-on-accent"
                  onClick={() => setDraft({ ...draft, mode, minutes: Math.min(draft.minutes, MAX_MINUTES[mode]) })}
                >
                  <Icon className="h-6 w-6" />
                  {MODE_LABELS[mode]}
                </button>
              );
            })}
          </div>
        </fieldset>
        <label className="block">
          <span className="mb-1 flex items-baseline justify-between font-medium">
            At most
            <output className="font-sign text-3xl font-bold tabular-nums">{draft.minutes} min</output>
          </span>
          <input
            type="range"
            min={5}
            max={limit}
            step={5}
            value={draft.minutes}
            aria-label="Minutes at most"
            className="h-11 w-full accent-accent"
            onChange={(event) => setDraft({ ...draft, minutes: Number(event.target.value) })}
          />
        </label>
      </div>
    </Dialog>
  );
}
