import { useLayoutEffect, useRef, type RefObject } from 'react';

type Layer = {
  content: RefObject<HTMLElement>;
  anchor?: RefObject<HTMLElement>;
  modal: boolean;
  dismissOnTab: boolean;
  escape: () => void;
  restore: HTMLElement | null;
};

// Every overlay shares one keyboard owner. A portaled picker is still part of the
// dialog that opened it; one Escape can never dismiss both layers.
const layers: Layer[] = [];
const focusable = (element: HTMLElement | null) => element
  ? Array.from(element.querySelectorAll<HTMLElement>(
    'button, input, select, textarea, a[href], [contenteditable="true"], [tabindex]'
  )).filter((node) => !node.matches(':disabled')
    && (!node.hasAttribute('tabindex') || node.tabIndex >= 0)
    && !node.hidden && !node.closest('[hidden], [aria-hidden="true"]'))
  : [];

const modalIndex = () => {
  for (let i = layers.length - 1; i >= 0; i -= 1) if (layers[i].modal) return i;
  return -1;
};

const onKeyDown = (event: KeyboardEvent) => {
  const top = layers.at(-1);
  if (!top) return;
  if (event.key === 'Escape') {
    event.preventDefault();
    event.stopImmediatePropagation();
    top.escape();
    return;
  }
  if (event.key !== 'Tab') return;
  if (!top.modal) {
    if (top.dismissOnTab) { top.escape(); top.restore?.focus(); }
    return;
  }
  const index = modalIndex();
  if (index < 0) return;
  const choices = layers.slice(index).flatMap((layer) => focusable(layer.content.current));
  const first = choices[0];
  const last = choices.at(-1);
  const current = document.activeElement;
  if (!first) {
    event.preventDefault();
    layers[index].content.current?.focus();
  } else if (event.shiftKey && (current === first || !choices.includes(current as HTMLElement))) {
    event.preventDefault();
    last?.focus();
  } else if (!event.shiftKey && (current === last || !choices.includes(current as HTMLElement))) {
    event.preventDefault();
    first.focus();
  }
};

const onFocus = (event: FocusEvent) => {
  const index = modalIndex();
  if (index < 0) return;
  const target = event.target as Node;
  if (layers.slice(index).some((layer) => layer.content.current?.contains(target) || layer.anchor?.current?.contains(target))) return;
  const dialog = layers[index].content.current;
  (focusable(dialog)[0] ?? dialog)?.focus();
};

/** Named dialogs and popups register here, independently of their portal position. */
export function useOverlayLayer({ open, content, anchor, modal = false, dismissOnTab = true, onEscape }: {
  open: boolean;
  content: RefObject<HTMLElement>;
  anchor?: RefObject<HTMLElement>;
  modal?: boolean;
  dismissOnTab?: boolean;
  onEscape: () => void;
}) {
  const callback = useRef(onEscape);
  callback.current = onEscape;
  useLayoutEffect(() => {
    if (!open) return;
    const layer: Layer = {
      content, anchor, modal, dismissOnTab, escape: () => callback.current(),
      restore: (anchor?.current?.matches('button, input, a[href], [tabindex]') ? anchor.current : anchor?.current?.querySelector<HTMLElement>('button')) ?? (document.activeElement instanceof HTMLElement ? document.activeElement : null),
    };
    layers.push(layer);
    if (layers.length === 1) {
      document.addEventListener('keydown', onKeyDown, true);
      document.addEventListener('focusin', onFocus);
    }
    if (modal) (focusable(content.current)[0] ?? content.current)?.focus();
    return () => {
      const wasTop = layers.at(-1) === layer;
      const index = layers.indexOf(layer);
      if (index !== -1) layers.splice(index, 1);
      if (!layers.length) {
        document.removeEventListener('keydown', onKeyDown, true);
        document.removeEventListener('focusin', onFocus);
      }
      if (wasTop && layer.restore?.isConnected) layer.restore.focus();
    };
  }, [open, content, anchor, modal, dismissOnTab]);
}
