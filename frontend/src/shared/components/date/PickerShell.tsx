import React, { useCallback, useEffect, useLayoutEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { X } from 'lucide-react';

const GAP = 6;
const MARGIN = 8;

type Props = {
  open: boolean;
  /** a phone-sized screen: a sheet from the bottom instead of a popover */
  compact: boolean;
  anchorRef: React.RefObject<HTMLElement>;
  panelRef: React.RefObject<HTMLDivElement>;
  id: string;
  label: string;
  onDismiss: (reason: 'escape' | 'outside' | 'blur') => void;
  children: React.ReactNode;
};

const hidden: React.CSSProperties = { position: 'fixed', top: 0, left: 0, visibility: 'hidden' };

/**
 * Where a picker's panel lives while it is open. On a wide screen it floats under its field
 * (or over it, when there is no room below) and follows it as the page or a dialog scrolls;
 * on a phone it is a sheet fixed to the bottom of the screen, which the page cannot scroll
 * away and which keeps the day buttons big enough for a thumb.
 *
 * Nothing runs while it is closed: the listeners exist only for an open panel, and moving it
 * waits for the next animation frame, so scrolling never measures more than once a frame.
 */
const PickerShell: React.FC<Props> = ({ open, compact, anchorRef, panelRef, id, label, onDismiss, children }) => {
  const [style, setStyle] = useState<React.CSSProperties>(hidden);

  const place = useCallback(() => {
    const anchor = anchorRef.current;
    const panel = panelRef.current;
    if (!anchor || !panel) return;

    const rect = anchor.getBoundingClientRect();
    const width = panel.offsetWidth;
    const height = panel.offsetHeight;
    const below = window.innerHeight - rect.bottom - GAP - MARGIN;
    const above = rect.top - GAP - MARGIN;
    const downward = height <= below || below >= above;

    const top = downward ? rect.bottom + GAP : rect.top - GAP - height;
    const left = Math.min(rect.left, window.innerWidth - width - MARGIN);

    setStyle({
      position: 'fixed',
      top: Math.max(MARGIN, Math.min(top, window.innerHeight - height - MARGIN)),
      left: Math.max(MARGIN, left),
    });
  }, [anchorRef, panelRef]);

  useLayoutEffect(() => {
    if (!open || compact) {
      setStyle(hidden);
      return;
    }
    place();
  }, [open, compact, place]);

  // follow the field, at most once a frame; and again when the panel changes size
  useEffect(() => {
    if (!open || compact) return;

    let frame = 0;
    const schedule = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(place);
    };

    window.addEventListener('resize', schedule);
    window.addEventListener('scroll', schedule, true);
    const observer =
      typeof ResizeObserver === 'function' && panelRef.current ? new ResizeObserver(schedule) : null;
    if (observer && panelRef.current) observer.observe(panelRef.current);

    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener('resize', schedule);
      window.removeEventListener('scroll', schedule, true);
      observer?.disconnect();
    };
  }, [open, compact, place, panelRef]);

  // Escape closes the picker, and only the picker: a dialog behind it stays open
  useEffect(() => {
    if (!open) return;

    const onKey = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return;
      event.stopPropagation();
      event.preventDefault();
      onDismiss('escape');
    };

    // a press anywhere but the field or the panel closes it, without reaching what is behind
    const onDown = (event: MouseEvent | TouchEvent) => {
      const target = event.target as Node;
      if (anchorRef.current?.contains(target) || panelRef.current?.contains(target)) return;
      onDismiss('outside');

      const dialog = document.querySelector('[role="dialog"][aria-modal="true"]:not([data-picker])');
      if (dialog && target instanceof Element && !dialog.contains(target)) {
        event.stopPropagation();
        event.preventDefault();
      }
    };

    document.addEventListener('keydown', onKey, true);
    if (!compact) document.addEventListener('mousedown', onDown, true);

    return () => {
      document.removeEventListener('keydown', onKey, true);
      document.removeEventListener('mousedown', onDown, true);
    };
  }, [open, compact, onDismiss, anchorRef, panelRef]);

  // the page behind a sheet stays still
  useEffect(() => {
    if (!open || !compact) return;
    const previous = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      document.body.style.overflow = previous;
    };
  }, [open, compact]);

  if (!open) return null;

  // leaving the panel by keyboard (Tab past its last control) closes it
  const onBlur = (event: React.FocusEvent) => {
    const next = event.relatedTarget as Node | null;
    if (!next) return;
    if (panelRef.current?.contains(next) || anchorRef.current?.contains(next)) return;
    onDismiss('blur');
  };

  if (compact) {
    return createPortal(
      <div className="fixed inset-0 z-[70] flex flex-col justify-end">
        <button
          type="button"
          tabIndex={-1}
          aria-label="Close"
          className="absolute inset-0 h-full w-full cursor-default bg-slate-950/40"
          onClick={() => onDismiss('outside')}
        />
        <div
          ref={panelRef}
          id={id}
          role="dialog"
          aria-modal="true"
          aria-label={label}
          data-picker=""
          className="relative max-h-[88dvh] overflow-y-auto overscroll-contain rounded-t-2xl bg-white pb-[env(safe-area-inset-bottom)] shadow-2xl"
        >
          <div className="sticky top-0 z-10 flex items-center justify-between border-b border-slate-100 bg-white px-4 py-3">
            <span aria-hidden className="absolute left-1/2 top-1.5 h-1 w-10 -translate-x-1/2 rounded-full bg-slate-200" />
            <p className="text-sm font-semibold text-slate-900">{label}</p>
            <button
              type="button"
              aria-label="Close"
              onClick={() => onDismiss('escape')}
              className="grid size-9 place-items-center rounded-control text-slate-500 transition-colors hover:bg-slate-100"
            >
              <X size={18} />
            </button>
          </div>
          {children}
        </div>
      </div>,
      document.body
    );
  }

  return createPortal(
    <div
      ref={panelRef}
      id={id}
      role="dialog"
      aria-label={label}
      data-picker=""
      style={style}
      onBlur={onBlur}
      className="z-[60] w-[19.5rem] overflow-hidden rounded-2xl bg-white shadow-xl ring-1 ring-slate-900/10"
    >
      {children}
    </div>,
    document.body
  );
};

export default PickerShell;
