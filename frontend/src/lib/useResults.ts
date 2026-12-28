// The search that the map and the list share.

import { useQuery } from '@tanstack/react-query';

import { searchQuery } from '../api/queries';
import type { PlaceResult, SearchResponse } from '../api/types';
import { toApiParams } from './filters';
import type { Filters } from './filters';
import { useGeolocation } from './geolocation';
import type { Point } from './geolocation';

interface Results {
  data?: SearchResponse;
  places: PlaceResult[];
  outside: PlaceResult[];
  origin?: Point;
  isError: boolean;
  /** The answer belongs to the current filters, even if its times are still rough. */
  isCurrent: boolean;
  /** Rough times are shown while the routed ones are on their way. */
  isRouting: boolean;
  /** "Nearby" can't start before the browser knows the position. */
  isLocating: boolean;
  /** The position is blocked or can't be found. */
  isLost: boolean;
  retry: () => void;
}

const NONE: PlaceResult[] = [];

export function useResults(filters: Filters): Results {
  const { anchor, status } = useGeolocation();
  // Inside a city, the centre is no place that anyone starts from.
  const origin = filters.near === 'me' ? anchor : filters.mode === 'area' ? undefined : filters.near;
  const isLocating = filters.near === 'me' && !anchor && (status === 'waiting' || status === 'off');
  const isLost = filters.near === 'me' && !anchor && !isLocating;
  // Without a position nothing is known to be in reach; the matches then only show faded on the map.
  const noOrigin = isLocating || isLost;
  const params = toApiParams(filters, origin);
  const hasTravel = !!origin && filters.mode !== 'radius';

  const routed = useQuery(searchQuery(params, true));
  const rough = useQuery({ ...searchQuery(params, false), enabled: hasTravel });

  const roughReady = hasTravel && rough.data && !rough.isPlaceholderData;
  const routedReady = routed.data && !routed.isPlaceholderData;
  const data = routedReady ? routed.data : roughReady ? rough.data : routed.data;
  return {
    data,
    places: (noOrigin ? undefined : data?.results) ?? NONE,
    outside: (noOrigin ? data?.results : data?.outside) ?? NONE,
    origin,
    isError: routed.isError && !data,
    isCurrent: !!(routedReady || roughReady),
    isRouting: !!roughReady && !routedReady && routed.isFetching,
    isLocating,
    isLost,
    retry: () => void routed.refetch(),
  };
}
