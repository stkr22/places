import { useState } from 'react';
import type { ReactNode } from 'react';
import { useQuery } from '@tanstack/react-query';

import { areaLookupQuery, areasQuery } from '../api/queries';
import type { AreaRead } from '../api/types';
import type { Filters } from '../lib/filters';
import { fold } from '../lib/regions';
import { Dialog } from './ui/Dialog';

interface Props {
  filters: Filters;
  onApply: (filters: Filters) => void;
  onClose: () => void;
}

export function RegionDialog({ filters, onApply, onClose }: Props) {
  const [text, setText] = useState('');
  const [asked, setAsked] = useState('');
  const { data: known = [] } = useQuery(areasQuery);
  const lookup = useQuery({ ...areaLookupQuery(asked), enabled: asked !== '' });
  const wanted = fold(text);
  const used = known.filter(({ full_name, aliases }) => [fold(full_name), ...aliases].some((name) => name.includes(wanted)));
  const found = lookup.data?.filter(({ id }) => !used.some((area) => area.id === id));
  const name = text.trim();
  const choose = (area: AreaRead) => onApply({ ...filters, area: area.id, areaName: area.name });
  return (
    <Dialog
      title="Which region?"
      onClose={onClose}
      footer={
        filters.area && (
          <button type="button" className="btn-secondary" onClick={() => onApply({ ...filters, area: undefined, areaName: undefined })}>
            Turn off
          </button>
        )
      }
    >
      <form
        className="flex gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          if (name.length < 2) return;
          if (name === asked && lookup.isError) void lookup.refetch();
          setAsked(name);
        }}
      >
        <input
          type="search"
          aria-label="A city, region or country"
          placeholder="City, region or country"
          autoComplete="off"
          enterKeyHint="search"
          maxLength={200}
          value={text}
          className="field"
          onChange={(event) => {
            setText(event.target.value);
            setAsked('');
          }}
        />
        <button type="submit" className="btn-secondary" disabled={name.length < 2 || lookup.isFetching}>
          {lookup.isFetching ? 'Searching' : 'Search'}
        </button>
      </form>
      {used.length > 0 && <Regions label="Used before" areas={used} current={filters.area} onChoose={choose} />}
      {found && found.length > 0 && <Regions label="Found" areas={found} current={filters.area} onChoose={choose} />}
      <div role="status">
        {found?.length === 0 && <Note>{used.length > 0 ? 'No other region has this name.' : 'No region found. Check the spelling, or use “Nearby” for an address.'}</Note>}
        {known.length === 0 && !asked && <Note>Search for one to see only the places within its borders. It stays here for the next time.</Note>}
      </div>
      {asked && lookup.isError && !lookup.isFetching && (
        <p role="alert" className="mt-4 text-warn">
          The lookup of regions doesn’t answer right now. Try again later, or use “Nearby” with a radius.
        </p>
      )}
    </Dialog>
  );
}

function Note({ children }: { children: ReactNode }) {
  return <p className="mt-4 text-muted">{children}</p>;
}

function Regions({ label, areas, current, onChoose }: { label: string; areas: AreaRead[]; current?: string; onChoose: (area: AreaRead) => void }) {
  return (
    <section className="mt-5">
      <h3 className="mb-2 font-medium">{label}</h3>
      <ul aria-label={label} className="divide-y divide-line overflow-hidden rounded-xl border border-line">
        {areas.map((area) => (
          <li key={area.id}>
            <button
              type="button"
              aria-pressed={area.id === current}
              className="block min-h-12 w-full px-4 py-2 text-left hover:bg-canvas aria-pressed:bg-accent aria-pressed:text-on-accent"
              onClick={() => onChoose(area)}
            >
              <span className="block font-medium">{area.name}</span>
              <span className={`block text-[0.95rem] ${area.id === current ? '' : 'text-muted'}`}>{area.full_name}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
