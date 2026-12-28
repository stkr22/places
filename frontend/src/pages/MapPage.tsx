// The map stays mounted while the panel next to it (on phones: above it) shows
// the list, a place or a form. Going back therefore finds it as it was.

import { useEffect, useRef, useState } from 'react';
import { Outlet, useLocation, useMatch, useNavigate, useSearchParams } from 'react-router';
import { LocateFixed, Maximize, X } from 'lucide-react';

import { FilterBar } from '../components/FilterBar';
import { FilterDialog, NearbyDialog } from '../components/FilterDialogs';
import { MapView } from '../components/map/MapView';
import { PlaceList, ResultsHeader } from '../components/PlaceList';
import { RegionDialog } from '../components/RegionDialog';
import { PEEK_PX, Sheet } from '../components/Sheet';
import type { SheetStop } from '../components/Sheet';
import { useToast } from '../components/Toast';
import { areaKey, readFilters, writeFilters } from '../lib/filters';
import type { Filters } from '../lib/filters';
import { GEOLOCATION_HELP, startGeolocation, useGeolocation } from '../lib/geolocation';
import type { Point } from '../lib/geolocation';
import { useIsDesktop } from '../lib/useMediaQuery';
import { useResults } from '../lib/useResults';

export function MapPage() {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const { notify } = useToast();
  const isDesktop = useIsDesktop();
  const [searchParams, setSearchParams] = useSearchParams();
  const filters = readFilters(searchParams);
  const search = writeFilters(filters).toString();
  const results = useResults(filters);
  const geolocation = useGeolocation();
  const isList = !!useMatch({ path: '/', end: true });
  const placeId = useMatch('/places/:id/*')?.params.id;

  const [dialog, setDialog] = useState<'filters' | 'nearby' | 'region'>();
  const [picking, setPicking] = useState<Filters>();
  const [following, setFollowing] = useState(false);
  const [showAll, setShowAll] = useState(0);
  const [stop, setStop] = useState<SheetStop>();

  // A bookmarked "nearby" view needs the position without another tap.
  useEffect(() => {
    if (filters.near === 'me') startGeolocation();
  }, [filters.near]);

  // With "nearby" on, the list itself explains the problem.
  const help = GEOLOCATION_HELP[geolocation.status];
  const complained = useRef<string>(undefined);
  useEffect(() => {
    if (!help) complained.current = undefined;
    if (!help || !following || complained.current === help) return;
    complained.current = help;
    notify(help, 'error');
    setFollowing(false);
  }, [help, following, notify]);

  // With nothing to list, the sheet opens far enough to show what to do about it.
  const nothing = results.isError || results.isLost || (results.isCurrent && results.places.length === 0);
  const sheetStop = stop ?? (nothing ? 'half' : 'peek');

  const change = (next: Filters) => {
    // Typing would otherwise leave a history entry per pause.
    const onlyText = writeFilters({ ...next, text: '' }).toString() === writeFilters({ ...filters, text: '' }).toString();
    setSearchParams(writeFilters(next), { replace: onlyText });
  };
  // Text typed just before the dialog opened may arrive after it took its copy of the filters.
  const apply = (next: Filters) => {
    setDialog(undefined);
    change({ ...next, text: filters.text });
  };
  const pick = (point: Point) => {
    if (!picking) return;
    apply({ ...picking, near: point, nearName: undefined });
    setPicking(undefined);
  };

  const bar = <FilterBar filters={filters} onChange={change} onNearby={() => setDialog('nearby')} onRegion={() => setDialog('region')} onMore={() => setDialog('filters')} />;
  const list = <PlaceList results={results} filters={filters} search={search} currentId={placeId} onReset={() => setSearchParams({})} onPickPoint={() => setPicking(filters)} onAnywhere={() => change({ ...filters, near: undefined })} />;
  const header = <ResultsHeader results={results} filters={filters} />;

  return (
    <div className="relative h-full overflow-clip md:flex">
      <h1 className="sr-only">Places</h1>
      {/* Stays below the panel, so that going back finds it scrolled as it was. */}
      {isDesktop && !(isList && picking) && (
        <section aria-label="Results" inert={!isList} className="z-10 flex w-104 shrink-0 flex-col border-r border-line bg-surface">
          <div className="px-5 pb-1 pt-4">{bar}</div>
          {header}
          <div key={search} className="min-h-0 flex-1 overflow-y-auto">
            {list}
          </div>
        </section>
      )}
      {!isList && (
        <section key={pathname} className="absolute inset-0 z-30 overflow-y-auto overscroll-contain bg-surface md:right-auto md:w-104 md:border-r md:border-line">
          <Outlet />
        </section>
      )}

      {/* Hidden from assistive technology and the keyboard while a page covers it on a phone. */}
      <div className="absolute inset-0 md:relative md:flex-1" inert={!isDesktop && !isList}>
        <MapView
          places={results.places}
          outside={results.outside}
          // Before the travel times are there, the places reach much further than the answer will.
          ready={results.isCurrent && !results.isLocating && !results.isRouting}
          selectedId={placeId}
          position={geolocation.position}
          origin={typeof filters.near === 'object' ? filters.near : undefined}
          following={following}
          onStopFollowing={() => setFollowing(false)}
          onSelect={(id) => void navigate({ pathname: `/places/${id}`, search })}
          onPick={picking ? pick : undefined}
          padding={isDesktop ? { top: 60, bottom: 50, left: 50, right: 50 } : { top: 150, bottom: PEEK_PX + 40, left: 40, right: 40 }}
          fitKey={search}
          areaKey={areaKey(filters)}
          showAll={showAll}
        />
        <button
          type="button"
          aria-label="Show all results on the map"
          title="Show all results"
          className="btn-float absolute right-3 md:bottom-24 md:right-4"
          style={isDesktop ? undefined : { bottom: PEEK_PX + 72 }}
          onClick={() => {
            setFollowing(false);
            setShowAll((count) => count + 1);
          }}
        >
          <Maximize className="h-5 w-5" />
        </button>
        <button
          type="button"
          aria-label="Show my position"
          aria-pressed={following}
          className={`btn-float absolute right-3 md:bottom-10 md:right-4 ${following ? 'text-accent' : ''}`}
          style={isDesktop ? undefined : { bottom: PEEK_PX + 16 }}
          onClick={() => {
            startGeolocation();
            setFollowing(true);
          }}
        >
          <LocateFixed className={`h-5 w-5 ${geolocation.status === 'waiting' ? 'animate-pulse' : ''}`} />
        </button>
      </div>

      {!isDesktop && !(isList && picking) && (
        <div inert={!isList}>
          <div className={`absolute inset-x-0 top-0 z-10 px-3 pt-[max(0.75rem,env(safe-area-inset-top))] ${sheetStop === 'full' ? 'bg-canvas' : ''}`}>
            {bar}
          </div>
          <Sheet stop={sheetStop} onStop={setStop} header={header} contentKey={search}>
            {list}
          </Sheet>
        </div>
      )}
      {picking && (
        <div className="absolute inset-x-3 top-3 z-20 flex items-center gap-2 rounded-xl bg-inverse py-2 pl-4 pr-2 text-on-inverse shadow-float md:left-auto md:right-4 md:w-96">
          <p role="status" className="flex-1">
            Tap the map where you want to start.
          </p>
          <button type="button" aria-label="Cancel" className="flex h-11 w-11 items-center justify-center" onClick={() => setPicking(undefined)}>
            <X className="h-5 w-5" />
          </button>
        </div>
      )}

      {dialog === 'filters' && <FilterDialog filters={filters} onApply={apply} onClose={() => setDialog(undefined)} />}
      {dialog === 'region' && <RegionDialog filters={filters} onApply={apply} onClose={() => setDialog(undefined)} />}
      {dialog === 'nearby' && (
        <NearbyDialog
          filters={filters}
          onApply={apply}
          onClose={() => setDialog(undefined)}
          onPickPoint={(draft) => {
            setDialog(undefined);
            setPicking(draft);
          }}
        />
      )}
    </div>
  );
}
