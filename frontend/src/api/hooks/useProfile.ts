import { useQuery, useSuspenseQuery } from '@tanstack/react-query';

import { meQuery } from '../queries';

export function useMe() {
  return useQuery(meQuery);
}

/** Never waits: the app shows no page before the profile is there. */
export function useMapStart() {
  return useSuspenseQuery(meQuery).data.map_start;
}
