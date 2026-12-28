import { useEffect } from 'react';

/** Names the page in the tab and in the browser's history. */
export function useTitle(title: string): void {
  useEffect(() => {
    document.title = `${title} | Places`;
    return () => {
      document.title = 'Places';
    };
  }, [title]);
}
