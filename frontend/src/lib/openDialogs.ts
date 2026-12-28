// The dialogs on screen, from bottom to top. Everything outside the topmost modal one is inert, so messages have to
// appear inside it.

import { useLayoutEffect, useSyncExternalStore } from 'react';
import type { RefObject } from 'react';

let open: readonly HTMLDialogElement[] = [];
const listeners = new Set<() => void>();

function set(next: readonly HTMLDialogElement[]): void {
  open = next;
  listeners.forEach((listener) => listener());
}

/** Shows the dialog as long as its component exists. */
export function useModal(ref: RefObject<HTMLDialogElement | null>): void {
  // A layout effect is cleaned up before the element is gone; only then does closing return the focus.
  useLayoutEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    dialog.showModal();
    set([...open, dialog]);
    return () => {
      dialog.close();
      set(open.filter((other) => other !== dialog));
    };
  }, []);
}

export function useTopDialog(): HTMLDialogElement | undefined {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => open.at(-1),
  );
}
