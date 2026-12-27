// Navigation: a bar within thumb reach on phones, a rail on the left on desktop.

import { Suspense } from 'react';
import { NavLink, Outlet, useLocation, useNavigation } from 'react-router';
import { Layers, Map as MapIcon, Plus, Settings } from 'lucide-react';

import { PageSkeleton } from './Skeleton';

const LINKS = [
  { to: '/', label: 'Map', icon: MapIcon },
  { to: '/places/new', label: 'Add', icon: Plus },
  { to: '/collections', label: 'Collections', icon: Layers },
  { to: '/settings', label: 'Settings', icon: Settings },
];

export function Layout() {
  // Lazy route chunks load before the new page renders; show that something
  // is happening instead of a seemingly ignored click.
  const navigating = useNavigation().state === 'loading';

  return (
    <div className="flex h-dvh flex-col-reverse bg-canvas text-ink md:flex-row">
      {navigating && (
        <div role="progressbar" aria-label="Loading page" className="fixed inset-x-0 top-0 z-50 h-0.5 animate-pulse bg-accent" />
      )}
      <nav
        aria-label="Main"
        className="z-20 flex shrink-0 justify-around border-t border-line bg-surface pb-[env(safe-area-inset-bottom)] md:w-22 md:flex-col md:justify-start md:gap-2 md:border-r md:border-t-0 md:pt-4"
      >
        {LINKS.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end
            className="group flex h-15 min-w-18 flex-col items-center justify-center gap-0.5 text-sm font-medium text-muted hover:text-ink aria-[current=page]:text-accent"
          >
            <span className="flex h-7 w-12 items-center justify-center rounded-full group-hover:bg-sunken group-aria-[current=page]:bg-accent-soft">
              <Icon className="h-5 w-5" />
            </span>
            {label}
          </NavLink>
        ))}
      </nav>
      <main className="relative min-h-0 min-w-0 flex-1">
        <Suspense fallback={<PageSkeleton />}>
          <Outlet />
        </Suspense>
      </main>
    </div>
  );
}

/** Frame of the pages without a map. */
export function PageLayout() {
  const { pathname } = useLocation();
  return (
    // Every page starts at its top.
    <div key={pathname} className="h-full overflow-y-auto">
      <div className="mx-auto max-w-3xl px-5 py-6 md:px-10 md:py-10">
        <Outlet />
      </div>
    </div>
  );
}
