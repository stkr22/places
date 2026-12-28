// Asks before a page with unsaved input is left. On phones the navigation bar
// sits right below the save button, where a thumb easily slips.

import { useEffect, useRef } from 'react';
import { useBlocker } from 'react-router';

import { Dialog } from '../components/ui/Dialog';

/**
 * Returns the question to render, and `release`, to call before leaving on purpose.
 *
 * While it is saved, other pages of the app may be opened, since the request goes on. Closing the tab or the way to the
 * login would end it.
 */
export function useUnsaved(dirty: boolean, { saving = false, text = 'What you entered here will be lost.' } = {}) {
  const released = useRef(false);
  const blocker = useBlocker(({ currentLocation, nextLocation }) => dirty && !saving && !released.current && currentLocation.pathname !== nextLocation.pathname);

  useEffect(() => {
    if (!dirty) return;
    const ask = (event: BeforeUnloadEvent) => {
      if (!released.current) event.preventDefault();
    };
    window.addEventListener('beforeunload', ask);
    return () => window.removeEventListener('beforeunload', ask);
  }, [dirty]);

  const question = blocker.state === 'blocked' && (
    <Dialog
      title="Leave without saving?"
      onClose={() => blocker.reset()}
      footer={
        <>
          <button type="button" className="btn-secondary" onClick={() => blocker.proceed()}>
            Leave
          </button>
          <button type="button" className="btn-primary" onClick={() => blocker.reset()}>
            Keep editing
          </button>
        </>
      }
    >
      <p className="text-muted">{text}</p>
    </Dialog>
  );
  return {
    question,
    release: () => {
      released.current = true;
    },
  };
}
