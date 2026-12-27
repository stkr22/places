// Data router with one lazily loaded chunk per page. Give a page that needs data a
// loader that awaits its primary queries (queryClient.ensureQueryData), so it renders
// complete and a failure lands on the route error page.

import { createBrowserRouter } from 'react-router';

import { Layout } from './components/Layout';
import { NotFoundPage, RouteError } from './components/RouteError';
import { PageSkeleton } from './components/Skeleton';

export const router = createBrowserRouter([
  {
    Component: Layout,
    // Shown only for the very first load, before any page exists to keep on screen.
    HydrateFallback: PageSkeleton,
    children: [
      {
        // Inside the layout so the navigation stays usable when one page fails.
        errorElement: <RouteError />,
        children: [
          { path: '/', lazy: () => import('./pages/HomePage').then((m) => ({ Component: m.HomePage })) },
          { path: '*', Component: NotFoundPage },
        ],
      },
    ],
  },
]);
