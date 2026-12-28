import { RouterProvider } from 'react-router/dom';

import { ApiError, loginUrl } from './api/client';
import { useMe } from './api/hooks/useProfile';
import { router } from './router';

export function App() {
  // Cookie-based auth: probe the session on load. The API client redirects to
  // /auth/login on 401, so an unauthenticated visit bounces through Zitadel.
  const { data: me, isLoading, error, refetch, isFetching } = useMe();

  if (isLoading) {
    return <div className="flex min-h-dvh items-center justify-center text-muted">Signing you in…</div>;
  }
  // Only without any answer yet: a failed check later on must not tear down a half-filled form.
  if (!me && error && !(error instanceof ApiError && error.status === 401)) {
    return (
      <div className="flex min-h-dvh flex-col items-center justify-center gap-4">
        <p className="text-muted">Places can’t be reached. Check your connection.</p>
        <button type="button" className="btn-primary" disabled={isFetching} onClick={() => void refetch()}>
          Try again
        </button>
      </div>
    );
  }
  if (!me) {
    // The redirect on a 401 normally fires first.
    return (
      <div className="flex min-h-dvh flex-col items-center justify-center gap-4">
        <p className="text-muted">You need to sign in to see your places.</p>
        <a href={loginUrl()} className="btn-primary">
          Sign in
        </a>
      </div>
    );
  }

  return <RouterProvider router={router} />;
}
