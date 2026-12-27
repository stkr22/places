import { useQuery } from '@tanstack/react-query';

import { meQuery } from '../queries';

export function useMe() {
  return useQuery(meQuery);
}
