import type { ReactNode } from 'react';
import { ArrowLeft } from 'lucide-react';
import { useLocation, useNavigate } from 'react-router';

/** Goes back in history, or to `fallback` if the page was opened directly. */
export function useGoBack(fallback: string): () => void {
  const navigate = useNavigate();
  const { search } = useLocation();
  return () => {
    // Not the key of the location, which also changes when a page replaces itself.
    if (!(window.history.state as { idx?: number } | null)?.idx) void navigate({ pathname: fallback, search }, { replace: true });
    else void navigate(-1);
  };
}

export function PanelHeader({ title, onBack, children }: { title: string; onBack: () => void; children?: ReactNode }) {
  return (
    <header className="sticky top-0 z-10 flex items-center gap-1 border-b border-line bg-surface py-1.5 pl-1.5 pr-3 pt-[max(0.375rem,env(safe-area-inset-top))]">
      <button type="button" aria-label="Back" className="btn-icon" onClick={onBack}>
        <ArrowLeft className="h-5 w-5" />
      </button>
      <h1 className="min-w-0 flex-1 truncate font-sign text-2xl font-bold">{title}</h1>
      {children}
    </header>
  );
}
