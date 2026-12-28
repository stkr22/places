// Data router with one lazily loaded chunk per page. Give a page that needs data a
// loader that awaits its primary queries (queryClient.ensureQueryData), so it renders
// complete and a failure lands on the route error page.

import { createBrowserRouter } from 'react-router';
import type { LoaderFunctionArgs } from 'react-router';

import { categoriesQuery, collectionQuery, collectionsQuery, placeQuery, reviewQuery, unclearMatchesQuery } from './api/queries';
import { queryClient } from './api/queryClient';
import { Layout, PageLayout } from './components/Layout';
import { NotFoundPage, RouteError } from './components/RouteError';
import type { RouteHandle } from './components/RouteError';
import { PageSkeleton } from './components/Skeleton';

const loadPlace = ({ params }: LoaderFunctionArgs) => queryClient.ensureQueryData(placeQuery(params.id ?? ''));
const placeHandle: RouteHandle = { what: 'place', backTo: { to: '/', label: 'All places' } };
const collectionHandle: RouteHandle = { what: 'collection', backTo: { to: '/collections', label: 'All collections' } };

const placeForm = () => import('./pages/PlaceFormPage').then((m) => ({ Component: m.PlaceFormPage }));
const visitForm = () => import('./pages/VisitFormPage').then((m) => ({ Component: m.VisitFormPage }));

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
          {
            // The map stays while its panel changes between these.
            lazy: () => import('./pages/MapPage').then((m) => ({ Component: m.MapPage })),
            children: [
              { path: '/', element: null },
              {
                errorElement: <RouteError />,
                children: [
                  { path: '/places/new', lazy: placeForm },
                  {
                    path: '/places/:id',
                    loader: loadPlace,
                    handle: placeHandle,
                    lazy: () => import('./pages/PlacePage').then((m) => ({ Component: m.PlacePage })),
                  },
                  { path: '/places/:id/edit', loader: loadPlace, handle: placeHandle, lazy: placeForm },
                  { path: '/places/:id/visits/new', loader: loadPlace, handle: placeHandle, lazy: visitForm },
                  { path: '/places/:id/visits/:visitId', loader: loadPlace, handle: placeHandle, lazy: visitForm },
                ],
              },
            ],
          },
          {
            Component: PageLayout,
            children: [
              {
                path: '/collections',
                loader: () => queryClient.ensureQueryData(collectionsQuery),
                lazy: () => import('./pages/CollectionsPage').then((m) => ({ Component: m.CollectionsPage })),
              },
              {
                path: '/collections/:id',
                loader: ({ params }) => queryClient.ensureQueryData(collectionQuery(params.id ?? '')),
                handle: collectionHandle,
                lazy: () => import('./pages/CollectionPage').then((m) => ({ Component: m.CollectionPage })),
              },
              {
                path: '/settings',
                loader: () => queryClient.ensureQueryData(categoriesQuery),
                lazy: () => import('./pages/SettingsPage').then((m) => ({ Component: m.SettingsPage })),
              },
              {
                path: '/review',
                loader: () => Promise.all([queryClient.ensureQueryData(reviewQuery), queryClient.ensureQueryData(unclearMatchesQuery)]),
                lazy: () => import('./pages/ReviewPage').then((m) => ({ Component: m.ReviewPage })),
              },
              { path: '/import', lazy: () => import('./pages/ImportPage').then((m) => ({ Component: m.ImportPage })) },
              { path: '*', Component: NotFoundPage },
            ],
          },
        ],
      },
    ],
  },
]);
