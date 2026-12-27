// Every query key and query definition lives here, so invalidation can name
// exactly the data a mutation changed instead of sweeping broad prefixes.

import { queryOptions } from '@tanstack/react-query';

import { api } from './client';
import type { UserRead } from './types';

export const meQuery = queryOptions({
  queryKey: ['me'] as const,
  queryFn: () => api<UserRead>('/auth/me'),
});
