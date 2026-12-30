import React, { useEffect, useRef, useState } from 'react';
import { EditorContent, useEditor } from '@tiptap/react';
import type { JSONContent } from '@tiptap/core';
import Document from '@tiptap/extension-document';
import Paragraph from '@tiptap/extension-paragraph';
import Text from '@tiptap/extension-text';
import Mention from '@tiptap/extension-mention';
import { UndoRedo } from '@tiptap/extensions';
import type { Mentionable } from '@/lib/api/portal';
import { useOverlayLayer } from '@/shared/hooks/useOverlayLayer';

export type Written = { text: string; mentions: string[] };

type Props = {
  find: (query: string) => Promise<Mentionable[]>;
  disabled?: boolean;
  placeholder: string;
  label: string;
  onChange: (written: Written) => void;
  onSubmit: () => void;
};

type Menu = {
  items: Mentionable[];
  command: (attrs: { id: string; label: string }) => void;
};

const named = (node: JSONContent | undefined, found: string[] = []): string[] => {
  if (!node) return found;

  if (node.type === 'mention' && node.attrs?.id && !found.includes(node.attrs.id)) {
    found.push(node.attrs.id);
  }

  node.content?.forEach((child) => named(child, found));

  return found;
};

/** The composer's field: a name taken from the list is one object, removed in one stroke. */
const MentionEditor: React.FC<Props> = ({
  find,
  disabled,
  placeholder,
  label,
  onChange,
  onSubmit,
}) => {
  const [menu, setMenu] = useState<Menu | null>(null);
  const [cursor, setCursor] = useState(0);
  const [empty, setEmpty] = useState(true);
  // the editor is built once; what it reads is whatever is current when the author types
  const look = useRef(find);
  const choose = useRef<(row: Mentionable) => void>(() => undefined);
  const held = useRef<{ menu: Menu | null; cursor: number }>({ menu: null, cursor: 0 });
  const changed = useRef(onChange);
  const submit = useRef(onSubmit);

  look.current = find;
  changed.current = onChange;
  submit.current = onSubmit;
  held.current = { menu, cursor };

  const editor = useEditor({
    extensions: [
      Document,
      Paragraph,
      Text,
      UndoRedo,
      Mention.configure({
        HTMLAttributes: {
          class: 'rounded bg-blue-100 px-0.5 font-semibold text-blue-700',
        },
        renderText: ({ node }) => `@${node.attrs.label ?? node.attrs.id}`,
        renderHTML: ({ node, options }) => [
          'span',
          { ...options.HTMLAttributes, 'data-id': node.attrs.id },
          `@${node.attrs.label ?? node.attrs.id}`,
        ],
        suggestion: {
          char: '@',
          allowSpaces: true,
          // the server is asked for what was typed, so a person is found by name however
          // many others the request could also name
          debounce: 150,
          items: ({ query }) => look.current(query.trim()),
          render: () => ({
            onStart: (props) => {
              setCursor(0);
              setMenu({ items: props.items, command: props.command });
              choose.current = (row) => props.command({ id: row.user, label: row.full_name });
            },
            onUpdate: (props) => {
              setCursor(0);
              setMenu({ items: props.items, command: props.command });
              choose.current = (row) => props.command({ id: row.user, label: row.full_name });
            },
            onKeyDown: ({ event }) => {
              const { menu: open, cursor: at } = held.current;

              if (!open?.items.length) return false;

              if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
                const step = event.key === 'ArrowDown' ? 1 : open.items.length - 1;

                setCursor((at + step) % open.items.length);

                return true;
              }

              if (event.key === 'Enter' || event.key === 'Tab') {
                choose.current(open.items[Math.min(at, open.items.length - 1)]);

                return true;
              }

              if (event.key === 'Escape') {
                setMenu(null);

                return true;
              }

              return false;
            },
            onExit: () => setMenu(null),
          }),
        },
      }),
    ],
    editorProps: {
      attributes: {
        role: 'textbox',
        'aria-multiline': 'true',
        'aria-label': label,
        class: 'min-h-[5.5rem] outline-none whitespace-pre-wrap break-words',
      },
      // asked before the list's own keys, so an open list keeps Enter for choosing a name
      handleKeyDown: (view, event) => {
        if (event.key !== 'Enter' || event.isComposing || held.current.menu?.items.length) {
          return false;
        }

        event.preventDefault();

        if (event.shiftKey || event.ctrlKey || event.metaKey) {
          const { state, dispatch } = view;

          dispatch(state.tr.split(state.selection.from).scrollIntoView());
        } else {
          submit.current();
        }

        return true;
      },
    },
    onUpdate: ({ editor: current }) => {
      setEmpty(current.isEmpty);
      changed.current({
        text: current.getText({ blockSeparator: '\n' }),
        mentions: named(current.getJSON()),
      });
    },
  });

  useEffect(() => {
    editor?.setEditable(!disabled);
  }, [editor, disabled]);

  const open = Boolean(menu?.items.length);
  const suggestionRef = useRef<HTMLUListElement>(null);
  const editorRef = useRef<HTMLDivElement>(null);
  useOverlayLayer({ open, content: suggestionRef, anchor: editorRef, dismissOnTab: false, onEscape: () => setMenu(null) });
  const active = menu ? Math.min(cursor, menu.items.length - 1) : 0;

  return (
    <div className="relative">
      <div ref={editorRef} className="relative rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-xs leading-relaxed focus-within:border-blue-500 focus-within:ring-4 focus-within:ring-blue-100">
        {empty && (
          <span className="pointer-events-none absolute left-3 top-2.5 text-slate-400">
            {placeholder}
          </span>
        )}
        <EditorContent editor={editor} />
      </div>
      {open && menu && (
        <ul
          ref={suggestionRef}
          id="mentionable-people"
          role="listbox"
          aria-label="People you can mention"
          className="absolute inset-x-0 bottom-full z-10 mb-1 max-h-52 list-none overflow-y-auto rounded-lg border border-slate-200 bg-white py-1 shadow-lg"
        >
          {menu.items.map((row, index) => (
            <li key={row.user}>
              <button
                type="button"
                role="option"
                aria-selected={index === active}
                // the editor loses focus before a click lands, and a closed list has
                // nothing left to choose from
                onMouseDown={(event) => event.preventDefault()}
                onClick={() => choose.current(row)}
                onMouseEnter={() => setCursor(index)}
                className={`flex w-full items-baseline justify-between gap-3 px-3 py-1.5 text-left text-xs ${
                  index === active ? 'bg-blue-50 text-blue-900' : 'text-slate-700'
                }`}
              >
                <span className="truncate font-semibold">{row.full_name}</span>
                <span className="shrink-0 text-[10px] text-slate-500">{row.role ?? row.user}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
};

export default MentionEditor;
