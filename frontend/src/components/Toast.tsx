// Minimal toast context. API errors from TanStack Query are routed here via a
// module-level bridge so the QueryClient (created outside React) can raise
// toasts without prop drilling.

import { createContext, useContext, useEffect, useLayoutEffect, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { X } from 'lucide-react';

import { useTopDialog } from '../lib/openDialogs';

type ToastKind = 'error' | 'success';

interface Toast {
  id: number;
  kind: ToastKind;
  message: string;
}

interface ToastContextValue {
  notify: (message: string, kind?: ToastKind) => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

let bridge: ((message: string) => void) | null = null;

/** Used by the QueryClient error handlers outside the React tree. */
export function notifyFromOutside(message: string): void {
  bridge?.(message);
}

export function useToast(): ToastContextValue {
  const context = useContext(ToastContext);
  if (!context) throw new Error('useToast must be used inside ToastProvider');
  return context;
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const nextId = useRef(1);
  const area = useRef<HTMLDivElement>(null);
  const dialog = useTopDialog();
  // As a popover, opened anew for each message, it lies above everything else.
  useLayoutEffect(() => {
    const element = area.current;
    if (element?.matches(':popover-open')) element.hidePopover();
    // Together with its dialog, the area may just have been removed. It then comes back outside of it.
    if (toasts.length > 0 && element?.isConnected) element.showPopover();
  }, [toasts, dialog]);

  const notify = (message: string, kind: ToastKind = 'success') => {
    const id = nextId.current++;
    setToasts((current) => [...current, { id, kind, message }]);
    setTimeout(() => setToasts((current) => current.filter((toast) => toast.id !== id)), 5000);
  };

  useEffect(() => {
    bridge = (message) => notify(message, 'error');
    return () => {
      bridge = null;
    };
  }, [notify]);

  // Stable across renders thanks to the React Compiler, so consumers don't re-render.
  const value = { notify };

  // A live region so screen readers announce toasts; errors interrupt.
  // Above the navigation and action bars on phones, top right on desktop.
  const messages = (
    <div
      ref={area}
      popover="manual"
      aria-live="polite"
      className="fixed inset-x-3 top-auto m-0 w-auto border-0 bg-transparent p-0 open:flex bottom-[calc(8.75rem+env(safe-area-inset-bottom))] flex-col-reverse gap-2 md:inset-x-auto md:bottom-auto md:right-6 md:top-6 md:w-96 md:flex-col"
    >
      {toasts.map((toast) => (
        <div
          key={toast.id}
          role={toast.kind === 'error' ? 'alert' : 'status'}
          className={`flex items-center justify-between gap-2 rounded-2xl py-2.5 pl-4 pr-2 text-sm shadow-xl ${
            toast.kind === 'error' ? 'bg-danger text-surface' : 'bg-inverse text-on-inverse'
          }`}
        >
          <span className="flex-1">{toast.message}</span>
          <button
            type="button"
            aria-label="Dismiss"
            className="-my-1 flex h-10 w-10 shrink-0 items-center justify-center rounded-full opacity-70 hover:opacity-100"
            onClick={() => setToasts((current) => current.filter((item) => item.id !== toast.id))}
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      ))}
    </div>
  );

  return (
    <ToastContext.Provider value={value}>
      {children}
      {dialog ? createPortal(messages, dialog) : messages}
    </ToastContext.Provider>
  );
}
