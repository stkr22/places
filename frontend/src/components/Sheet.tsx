// The results sheet on phones. It rests at three heights; dragging its header
// moves it, and tapping the header steps through them.

import { useRef, useState } from 'react';
import type { PointerEvent, ReactNode } from 'react';

export type SheetStop = 'peek' | 'half' | 'full';

/** Visible height of the sheet when it is pulled down, without the navigation bar. */
export const PEEK_PX = 148;

const OFFSETS: Record<SheetStop, string> = {
  peek: `calc(100% - ${PEEK_PX}px)`,
  half: '48%',
  full: '0px',
};

interface Props {
  stop: SheetStop;
  onStop: (stop: SheetStop) => void;
  header: ReactNode;
  children: ReactNode;
  /** A new key starts at the top again. */
  contentKey: string;
}

export function Sheet({ stop, onStop, header, children, contentKey }: Props) {
  const sheet = useRef<HTMLDivElement>(null);
  const handle = useRef<HTMLButtonElement>(null);
  const [drag, setDrag] = useState<number>();
  // The browser still sends a click after a drag; that one must not step the sheet.
  const dragged = useRef(false);
  const start = useRef<{ y: number; offset: number; time: number; moved: boolean }>(undefined);

  const offsetOf = (name: SheetStop, height: number) => (name === 'full' ? 0 : name === 'half' ? height * 0.48 : height - PEEK_PX);

  const step = () => onStop(stop === 'peek' ? 'half' : stop === 'half' ? 'full' : 'peek');

  /** Controls in the header other than the handle keep their own taps. */
  const isOther = (target: EventTarget) => {
    const control = (target as Element).closest('button, a, select, input, label');
    return !!control && control !== handle.current;
  };

  const onPointerDown = (event: PointerEvent<HTMLDivElement>) => {
    if (isOther(event.target)) return;
    const height = sheet.current?.offsetHeight ?? 0;
    start.current = { y: event.clientY, offset: offsetOf(stop, height), time: event.timeStamp, moved: false };
    dragged.current = false;
    event.currentTarget.setPointerCapture(event.pointerId);
  };
  const onPointerMove = (event: PointerEvent<HTMLDivElement>) => {
    if (!start.current) return;
    const moved = event.clientY - start.current.y;
    if (Math.abs(moved) > 5) {
      start.current.moved = true;
      dragged.current = true;
    }
    const height = sheet.current?.offsetHeight ?? 0;
    if (start.current.moved) setDrag(Math.min(Math.max(start.current.offset + moved, 0), height - PEEK_PX));
  };
  const onPointerUp = (event: PointerEvent<HTMLDivElement>) => {
    const from = start.current;
    start.current = undefined;
    setDrag(undefined);
    if (!from?.moved) return;
    const height = sheet.current?.offsetHeight ?? 0;
    // Not from the drag state: a quick flick ends before that has been rendered.
    const moved = event.clientY - from.y;
    // A flick carries on in its direction.
    const speed = moved / Math.max(event.timeStamp - from.time, 1);
    const target = from.offset + moved + speed * 220;
    const stops: SheetStop[] = ['full', 'half', 'peek'];
    const distance = (name: SheetStop) => Math.abs(offsetOf(name, height) - target);
    onStop(stops.reduce((best, name) => (distance(name) < distance(best) ? name : best)));
  };

  return (
    <div
      ref={sheet}
      data-stop={stop}
      data-testid="sheet"
      className={`absolute inset-x-0 bottom-0 top-30 z-10 flex flex-col rounded-t-2xl bg-surface shadow-sheet ${
        drag === undefined ? 'transition-transform duration-300 ease-out motion-reduce:transition-none' : ''
      }`}
      style={{ transform: `translateY(${drag === undefined ? OFFSETS[stop] : `${drag}px`})` }}
    >
      <div
        className="shrink-0 cursor-grab touch-none select-none"
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onClick={(event) => {
          // Taps on the handle arrive here too: the capture redirects them, and key presses
          // (which have no click count) bubble up.
          if (!isOther(event.target) && (event.detail === 0 || !dragged.current)) step();
        }}
        onPointerCancel={() => {
          start.current = undefined;
          setDrag(undefined);
        }}
      >
        <button
          ref={handle}
          type="button"
          aria-label={stop === 'full' ? 'Show the map' : 'Show more of the list'}
          className="flex h-6 w-full items-center justify-center"
        >
          <span className="h-1.5 w-10 rounded-full bg-line-strong" />
        </button>
        {header}
      </div>
      {/* Only the visible part scrolls, or the last entries would stay below the edge. */}
      <div
        key={contentKey}
        className="min-h-0 flex-1 overflow-y-auto overscroll-contain"
        style={{ paddingBottom: stop === 'full' ? 0 : OFFSETS[stop] }}
      >
        {children}
      </div>
    </div>
  );
}
