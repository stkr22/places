import { useEffect, useEffectEvent, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Clock, Compass, Heart, Layers, Map as MapIcon, Navigation, Search, SlidersHorizontal, X } from 'lucide-react';

import { areasQuery, collectionsQuery } from '../api/queries';
import { hiddenFilterCount, nearLabel } from '../lib/filters';
import type { Filters } from '../lib/filters';
import { regionIn } from '../lib/regions';

interface Props {
  filters: Filters;
  onChange: (filters: Filters) => void;
  onNearby: () => void;
  onRegion: () => void;
  onMore: () => void;
}

export function FilterBar({ filters, onChange, onNearby, onRegion, onMore }: Props) {
  const { data: collections } = useQuery({ ...collectionsQuery, enabled: !!filters.collection });
  const collection = collections?.find(({ id }) => id === filters.collection);
  const { data: areas = [] } = useQuery(areasQuery);
  // A name typed here only finds places whose address or notes spell it the same way.
  const named = regionIn(filters.text, areas);
  const hidden = hiddenFilterCount(filters);
  return (
    <div className="flex flex-col gap-2">
      <SearchField value={filters.text} onChange={(text) => onChange({ ...filters, text })} />
      <div className="scrollbar-none -mx-3 flex gap-2 overflow-x-auto px-3 pb-1 md:-mx-5 md:px-5">
        {named && named.area.id !== filters.area && (
          <button
            type="button"
            className="chip border-accent text-accent"
            onClick={() => onChange({ ...filters, text: named.rest, area: named.area.id, areaName: named.area.name })}
          >
            <MapIcon className="h-4 w-4" />
            Only in {named.area.name}
          </button>
        )}
        <button type="button" className="chip" aria-pressed={!!filters.near} onClick={onNearby}>
          <Navigation className="h-4 w-4" />
          {nearLabel(filters)}
        </button>
        <button type="button" className="chip" aria-pressed={!!filters.area} onClick={onRegion}>
          <MapIcon className="h-4 w-4" />
          {filters.area ? (filters.areaName ?? 'One region') : 'Region'}
        </button>
        {filters.collection && (
          <button
            type="button"
            className="chip"
            aria-pressed
            aria-label={`Leave the collection ${collection?.name ?? ''}`}
            onClick={() => onChange({ ...filters, collection: undefined })}
          >
            <Layers className="h-4 w-4" />
            {collection?.name ?? 'Collection'}
            <X className="h-4 w-4" />
          </button>
        )}
        <button type="button" className="chip" aria-pressed={hidden > 0} onClick={onMore}>
          <SlidersHorizontal className="h-4 w-4" />
          {hidden > 0 ? `Filters: ${hidden}` : 'Filters'}
        </button>
        <Toggle icon={Heart} label="Liked" on={filters.liked} onToggle={(liked) => onChange({ ...filters, liked, explore: false })} />
        <Toggle icon={Clock} label="Open now" on={filters.openNow} onToggle={(openNow) => onChange({ ...filters, openNow })} />
        <Toggle
          icon={Compass}
          label="Explore"
          on={filters.explore}
          // A place that was never visited can't be liked, so both together would find nothing.
          onToggle={(explore) => onChange({ ...filters, explore, liked: false })}
        />
      </div>
    </div>
  );
}

function Toggle({ icon: Icon, label, on, onToggle }: { icon: typeof Heart; label: string; on: boolean; onToggle: (on: boolean) => void }) {
  return (
    <button type="button" className="chip" aria-pressed={on} onClick={() => onToggle(!on)}>
      <Icon className="h-4 w-4" />
      {label}
    </button>
  );
}

function SearchField({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  const [text, setText] = useState(value);
  const [known, setKnown] = useState(value);
  // On its way to the URL, which arrives there some renders later. What is typed meanwhile must stay.
  const [sent, setSent] = useState<string>();
  if (value !== known) {
    setKnown(value);
    setSent(undefined);
    // The URL changed from elsewhere, for example by going back.
    if (value !== sent) setText(value);
  }
  const commit = useEffectEvent((next: string) => {
    setSent(next);
    onChange(next);
  });
  useEffect(() => {
    if (text === known || text === sent) return;
    const timer = setTimeout(() => commit(text), 250);
    return () => clearTimeout(timer);
  }, [text, known, sent]);

  return (
    <div role="search" className="relative">
      <Search className="pointer-events-none absolute left-4 top-3.5 h-5 w-5 text-faint" />
      <input
        type="search"
        aria-label="Search your places"
        placeholder="Places, dishes, notes"
        enterKeyHint="search"
        value={text}
        className="h-12 w-full rounded-full border border-float-line bg-surface pl-12 pr-12 shadow-float placeholder:text-faint focus:border-accent focus:outline-none md:border-line-strong md:shadow-none [&::-webkit-search-cancel-button]:hidden"
        onChange={(event) => setText(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === 'Enter') event.currentTarget.blur();
        }}
      />
      {text && (
        <button type="button" aria-label="Clear the search" className="btn-icon absolute right-0.5 top-0.5 rounded-full" onClick={() => setText('')}>
          <X className="h-5 w-5" />
        </button>
      )}
    </div>
  );
}
