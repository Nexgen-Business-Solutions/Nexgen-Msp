import { useSyncExternalStore } from 'react';

const QUERY = '(max-width: 639px)';

const media = () =>
  typeof window !== 'undefined' && typeof window.matchMedia === 'function'
    ? window.matchMedia(QUERY)
    : null;

const subscribe = (notify: () => void) => {
  const list = media();
  list?.addEventListener('change', notify);
  return () => list?.removeEventListener('change', notify);
};

/**
 * A phone-sized screen, where a picker opens as a sheet from the bottom instead of a popover.
 * One media-query listener, read without a resize handler or a re-render per pixel.
 */
export const useCompactScreen = () =>
  useSyncExternalStore(
    subscribe,
    () => media()?.matches ?? false,
    () => false
  );
