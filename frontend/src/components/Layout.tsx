import { Suspense } from 'react';
import { Link, Outlet, useNavigation } from 'react-router';
import { LogOut, MapPin } from 'lucide-react';

import { logoutUrl } from '../api/client';
import { useMe } from '../api/hooks/useProfile';
import { PageSkeleton } from './Skeleton';

export function Layout() {
  // App renders the router only after this query succeeded, so it's cached.
  const { data: user } = useMe();
  // Lazy route chunks load before the new page renders; show that something
  // is happening instead of a seemingly ignored click.
  const navigating = useNavigation().state === 'loading';

  return (
    <div className="min-h-dvh bg-canvas text-ink">
      {navigating && (
        <div role="progressbar" aria-label="Loading page" className="fixed inset-x-0 top-0 z-50 h-0.5 animate-pulse bg-accent" />
      )}
      <header className="flex items-center justify-between gap-4 border-b border-line bg-surface px-4 py-3 md:px-10">
        <Link to="/" className="flex items-center gap-2 text-lg font-semibold">
          <MapPin className="h-5 w-5 text-accent" />
          Places
        </Link>
        <div className="flex min-w-0 items-center gap-2">
          <p className="truncate text-sm text-muted">{user?.display_name}</p>
          <a href={logoutUrl()} aria-label="Sign out" title="Sign out" className="btn-icon">
            <LogOut className="h-4 w-4" />
          </a>
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-4 py-6 md:px-10 md:py-10">
        <Suspense fallback={<PageSkeleton />}>
          <Outlet />
        </Suspense>
      </main>
    </div>
  );
}
