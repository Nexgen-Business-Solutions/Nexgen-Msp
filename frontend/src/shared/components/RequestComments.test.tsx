import type { ComponentProps } from 'react';
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { Mentionable, RequestComment, RequestConversation } from '@/lib/api/portal';
import RequestComments from './RequestComments';
import Modal from './Modal';

// JSDOM has no text-range layout. Tiptap schedules scroll-to-selection after a
// mention is chosen; supply only the missing geometry APIs for these DOM tests.
const rangeGeometry = ['getBoundingClientRect', 'getClientRects'] as const;
const originalGeometry = rangeGeometry.map((method) => Object.getOwnPropertyDescriptor(Range.prototype, method));
beforeAll(() => {
  if (!Range.prototype.getBoundingClientRect) Object.defineProperty(Range.prototype, 'getBoundingClientRect', { configurable: true, value: () => new DOMRect() });
  if (!Range.prototype.getClientRects) Object.defineProperty(Range.prototype, 'getClientRects', { configurable: true, value: () => Object.assign([], { item: () => null }) });
});
afterAll(() => {
  rangeGeometry.forEach((method, index) => {
    const descriptor = originalGeometry[index];
    if (descriptor) Object.defineProperty(Range.prototype, method, descriptor);
    else Reflect.deleteProperty(Range.prototype, method);
  });
});

const comment = (over: Partial<RequestComment> = {}): RequestComment => ({
  name: 'CM-1',
  author: 'tech@example.invalid',
  author_name: 'Tess Technician',
  side: 'MSP',
  role: 'MSP Technician',
  body: 'We have started on this.',
  mentions: [],
  created_at: '2026-11-19 09:30:00',
  ...over,
});

const people: Mentionable[] = [
  { user: 'alex@example.invalid', full_name: 'Alex Martin', role: 'MSP Technician' },
  { user: 'alexa@example.invalid', full_name: 'Alexa Moreau', role: 'MSP Customer Manager' },
  { user: 'dana@example.invalid', full_name: 'Dana Osei', role: 'MSP Customer Operator' },
];

const conversation = (over: Partial<RequestConversation> = {}): RequestConversation => ({
  request: 'SR-0001',
  side: 'Customer',
  may_post: true,
  awaiting_customer_approval: false,
  held: over.comments?.length ?? 0,
  earlier: 0,
  comments: [],
  ...over,
});

type Api = ComponentProps<typeof RequestComments>['api'];

const editor = () =>
  (document.querySelector('.ProseMirror') as unknown as {
    editor: {
      commands: { clearContent: () => boolean; insertContent: (value: string) => boolean };
      getText: () => string;
    };
  }).editor;

const write = (value: string) =>
  act(() => {
    editor().commands.clearContent();
    editor().commands.insertContent(value);
  });

const show = (api: {
  list: ReturnType<typeof vi.fn>;
  post: ReturnType<typeof vi.fn>;
  mentionable?: ReturnType<typeof vi.fn>;
}, closeDialog?: () => void) => {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });

  return render(
    <QueryClientProvider client={client}>
      {closeDialog ? <Modal open title="Request discussion" onClose={closeDialog}><RequestComments requestName="SR-0001" api={api as unknown as Api} /></Modal>
        : <RequestComments requestName="SR-0001" api={api as unknown as Api} />}
    </QueryClientProvider>
  );
};

const api = (over: Partial<RequestConversation> = {}) => ({
  list: vi.fn().mockResolvedValue(conversation(over)),
  post: vi.fn().mockResolvedValue(comment({ name: 'CM-9' })),
  mentionable: vi.fn((_request: string, search?: string) => {
    const needle = (search ?? '').toLowerCase();

    return Promise.resolve(
      people.filter(
        (row) => !needle || row.full_name.toLowerCase().includes(needle) || row.user.includes(needle)
      )
    );
  }),
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe('the conversation on a request', () => {
  it('reads the thread oldest first, naming each author and side', async () => {
    show(
      api({
        comments: [
          comment({
            name: 'CM-1',
            body: 'Before the handover.',
            side: 'Customer',
            author_name: 'Carla Customer',
            role: 'MSP Customer Manager',
          }),
          comment({ name: 'CM-2', body: 'We have it now.', side: 'MSP' }),
        ],
      })
    );

    const thread = await screen.findByRole('log', { name: 'Comments on this request' });
    const rows = within(thread).getAllByRole('listitem');

    expect(rows).toHaveLength(2);
    expect(within(rows[0]).getByText('Before the handover.')).toBeTruthy();
    expect(within(rows[0]).getByText('MSP Customer Manager')).toBeTruthy();
    expect(within(rows[1]).getByText('We have it now.')).toBeTruthy();
    expect(within(rows[1]).getByText('MSP Technician')).toBeTruthy();
    expect(screen.getByText('2')).toBeTruthy();
  });

  it('says no role at all where none was recorded', async () => {
    show(api({ comments: [comment({ role: null })] }));

    const thread = await screen.findByRole('log', { name: 'Comments on this request' });

    expect(within(thread).getByText('We have started on this.')).toBeTruthy();
    expect(within(thread).queryByText('Nexgen MSP')).toBeNull();
    expect(within(thread).queryByText('MSP Technician')).toBeNull();
  });

  it('says so when nothing has been written yet', async () => {
    show(api());

    expect(await screen.findByText(/No comments yet/)).toBeTruthy();
  });

  it('warns that a preapproval conversation will be read by us later', async () => {
    show(api({ awaiting_customer_approval: true }));

    expect(await screen.findByText(/visible to Nexgen MSP after approval/)).toBeTruthy();
    cleanup();

    show(api());
    await screen.findByText(/No comments yet/);
    expect(screen.queryByText(/visible to Nexgen MSP after approval/)).toBeNull();
  });

  it('posts what was typed, with a key, and clears the box', async () => {
    const calls = api();
    show(calls);
    await screen.findByText(/No comments yet/);

    write('  Please confirm the date.  ');
    fireEvent.click(screen.getByRole('button', { name: /Post comment/ }));

    await waitFor(() => expect(calls.post).toHaveBeenCalledTimes(1));
    expect(calls.post.mock.calls[0][0]).toMatchObject({
      request: 'SR-0001',
      body: 'Please confirm the date.',
    });
    expect(calls.post.mock.calls[0][0].idempotency_key).toBeTruthy();
    await waitFor(() => expect(editor().getText()).toBe(''));
    expect(calls.list).toHaveBeenCalledTimes(2);
  });

  it('keeps the text and the same key when the post fails, and answers again', async () => {
    const calls = api();
    calls.post.mockRejectedValueOnce(new Error('The mail queue is down.'));
    show(calls);
    await screen.findByText(/No comments yet/);

    write('Second try please.');
    fireEvent.click(screen.getByRole('button', { name: /Post comment/ }));

    expect(await screen.findByRole('alert')).toHaveTextContent('The mail queue is down.');
    expect(editor().getText()).toBe('Second try please.');

    fireEvent.click(screen.getByRole('button', { name: /Post comment/ }));

    await waitFor(() => expect(calls.post).toHaveBeenCalledTimes(2));
    expect(calls.post.mock.calls[1][0].idempotency_key).toBe(
      calls.post.mock.calls[0][0].idempotency_key
    );
  });

  it('writes nothing while the box is empty', async () => {
    const calls = api();
    show(calls);
    await screen.findByText(/No comments yet/);

    expect(screen.getByRole('button', { name: /Post comment/ })).toBeDisabled();

    write('   ');

    expect(screen.getByRole('button', { name: /Post comment/ })).toBeDisabled();
    expect(calls.post).not.toHaveBeenCalled();
  });

  it('offers no composer where this reader may not post', async () => {
    show(api({ may_post: false, comments: [comment()] }));

    await screen.findByRole('log', { name: 'Comments on this request' });

    expect(screen.queryByRole('textbox', { name: 'New comment' })).toBeNull();
  });

  it('asks for the page before the oldest it holds, and only when there is one', async () => {
    const calls = api({ comments: [comment({ name: 'CM-9' })], held: 3, earlier: 2 });
    calls.list.mockResolvedValueOnce(
      conversation({ comments: [comment({ name: 'CM-9' })], held: 3, earlier: 2 })
    );
    calls.list.mockResolvedValueOnce(
      conversation({ comments: [comment({ name: 'CM-1', body: 'Older.' })], held: 3 })
    );
    show(calls);

    fireEvent.click(await screen.findByRole('button', { name: /Show 2 earlier comments/ }));

    await waitFor(() => expect(screen.getByText('Older.')).toBeTruthy());
    expect(calls.list.mock.calls.at(-1)?.slice(0, 3)).toEqual(['SR-0001', 50, 'CM-9']);
    cleanup();

    show(api({ comments: [comment()], held: 1 }));
    await screen.findByRole('log', { name: 'Comments on this request' });
    expect(screen.queryByRole('button', { name: /earlier/ })).toBeNull();
  });

  it('keeps every message readable when one is written after earlier pages were read', async () => {
    const window = 5;
    const held: RequestComment[] = Array.from({ length: 7 }, (_unused, index) =>
      comment({ name: `CM-${index + 1}`, body: `Message ${index + 1}.` })
    );
    const page = (before?: string) => {
      const end = before ? held.findIndex((row) => row.name === before) : held.length;
      const start = Math.max(end - window, 0);

      return conversation({ comments: held.slice(start, end), held: held.length, earlier: start });
    };
    const calls = {
      list: vi.fn((_request: string, _limit?: number, before?: string) =>
        Promise.resolve(page(before))
      ),
      post: vi.fn(() => {
        held.push(comment({ name: 'CM-8', body: 'The latest word.' }));

        return Promise.resolve(comment({ name: 'CM-8' }));
      }),
      mentionable: vi.fn().mockResolvedValue([]),
    };
    show(calls as unknown as Parameters<typeof show>[0]);

    fireEvent.click(await screen.findByRole('button', { name: /Show 2 earlier comments/ }));
    await waitFor(() => expect(screen.getByText('Message 1.')).toBeTruthy());

    write('The latest word.');
    fireEvent.click(screen.getByRole('button', { name: /Post comment/ }));

    await waitFor(() => expect(screen.getByText('The latest word.')).toBeTruthy());

    const thread = screen.getByRole('log', { name: 'Comments on this request' });
    const rows = within(thread).getAllByRole('listitem');

    expect(rows).toHaveLength(8);
    expect(rows.map((row) => row.textContent?.includes('Message 3.'))).toContain(true);
    expect(within(rows[0]).getByText('Message 1.')).toBeTruthy();
    expect(within(rows[7]).getByText('The latest word.')).toBeTruthy();
    expect(screen.queryByRole('button', { name: /earlier/ })).toBeNull();
  });
});

describe('naming somebody in a comment', () => {
  const handle = editor;
  const typed = write;

  const field = () => screen.getByRole('textbox', { name: 'New comment' });

  const compose = async (over: Partial<RequestConversation> = {}) => {
    const doors = api(over);

    show(doors);
    await screen.findByRole('textbox', { name: 'New comment' });

    return doors;
  };

  it('closes mention suggestions before their parent dialog on Escape', async () => {
    const closeDialog = vi.fn();
    show(api(), closeDialog);
    await screen.findByRole('textbox', { name: 'New comment' });
    field().focus();
    typed('@Alex');
    await screen.findByRole('listbox', { name: 'People you can mention' });
    fireEvent.keyDown(field(), { key: 'Escape' });
    expect(screen.queryByRole('listbox')).not.toBeInTheDocument();
    expect(closeDialog).not.toHaveBeenCalled();
    expect(field()).toHaveFocus();
    fireEvent.keyDown(field(), { key: 'Escape' });
    expect(closeDialog).toHaveBeenCalledTimes(1);
  });

  it('offers only the people this request may name, and filters as the author types', async () => {
    const doors = await compose();

    typed('Could you look at this @');

    expect(await screen.findByRole('listbox', { name: 'People you can mention' })).toBeInTheDocument();
    expect(screen.getByRole('option', { name: /Alex Martin/ })).toBeInTheDocument();
    expect(screen.getByRole('option', { name: /Dana Osei/ })).toBeInTheDocument();

    typed('Could you look at this @Alex');

    expect(await screen.findByRole('option', { name: /Alex Martin/ })).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.queryByRole('option', { name: /Dana Osei/ })).not.toBeInTheDocument()
    );
    // what was typed goes to the server, which is the one that knows everybody
    expect(doors.mentionable).toHaveBeenCalledWith('SR-0001', 'Alex');
  });

  it('tells similar names apart by what each person is', async () => {
    await compose();

    typed('@Alex');

    expect(await screen.findByRole('option', { name: /Alex Martin/ })).toHaveTextContent(
      'MSP Technician'
    );
    expect(screen.getByRole('option', { name: /Alexa Moreau/ })).toHaveTextContent(
      'MSP Customer Manager'
    );
  });

  it('takes a name from the keyboard and posts the account behind it', async () => {
    const doors = await compose();

    typed('@Alex');
    await screen.findByRole('listbox', { name: 'People you can mention' });
    fireEvent.keyDown(field(), { key: 'ArrowDown' });
    fireEvent.keyDown(field(), { key: 'Enter' });

    await waitFor(() => expect(handle().getText()).toBe('@Alexa Moreau '));

    fireEvent.click(screen.getByRole('button', { name: 'Post comment' }));

    await waitFor(() =>
      expect(doors.post).toHaveBeenCalledWith(
        expect.objectContaining({
          body: '@Alexa Moreau',
          mentions: ['alexa@example.invalid'],
        })
      )
    );
  });

  it('takes a name from the mouse as well, as one object in the text', async () => {
    const doors = await compose();

    typed('@');
    fireEvent.click(await screen.findByRole('option', { name: /Dana Osei/ }));

    const pill = await waitFor(() => {
      const found = document.querySelector('.ProseMirror [data-id="dana@example.invalid"]');

      expect(found).not.toBeNull();

      return found as HTMLElement;
    });

    expect(pill).toHaveTextContent('@Dana Osei');

    fireEvent.click(screen.getByRole('button', { name: 'Post comment' }));

    await waitFor(() =>
      expect(doors.post).toHaveBeenCalledWith(
        expect.objectContaining({ mentions: ['dana@example.invalid'] })
      )
    );
  });

  it('sends nothing for a name removed from the text before the comment is posted', async () => {
    const doors = await compose();

    typed('@');
    fireEvent.click(await screen.findByRole('option', { name: /Dana Osei/ }));
    await waitFor(() =>
      expect(document.querySelector('.ProseMirror [data-id]')).not.toBeNull()
    );

    typed('never mind');
    fireEvent.click(screen.getByRole('button', { name: 'Post comment' }));

    await waitFor(() =>
      expect(doors.post).toHaveBeenCalledWith(expect.objectContaining({ mentions: [] }))
    );
  });

  it('sends on Enter and starts a new line on Shift+Enter or Ctrl+Enter', async () => {
    const doors = await compose();

    typed('First line');
    fireEvent.keyDown(field(), { key: 'Enter', shiftKey: true });
    fireEvent.keyDown(field(), { key: 'Enter', ctrlKey: true });

    expect(doors.post).not.toHaveBeenCalled();
    await waitFor(() => expect(document.querySelectorAll('.ProseMirror p').length).toBe(3));

    fireEvent.keyDown(field(), { key: 'Enter' });

    await waitFor(() => expect(doors.post).toHaveBeenCalledTimes(1));
  });

  it('keeps Enter for choosing a name while the list is open', async () => {
    const doors = await compose();

    typed('@Dana');
    await screen.findByRole('listbox', { name: 'People you can mention' });
    fireEvent.keyDown(field(), { key: 'Enter' });

    await waitFor(() => expect(handle().getText()).toBe('@Dana Osei '));
    expect(doors.post).not.toHaveBeenCalled();
  });

  it('sends nothing on Enter while the box is empty', async () => {
    const doors = await compose();

    fireEvent.keyDown(field(), { key: 'Enter' });

    expect(doors.post).not.toHaveBeenCalled();
  });

  it('makes a name stand out in the message it was written in', async () => {
    show(
      api({
        comments: [
          comment({
            body: 'Please confirm @Dana Osei, thanks.',
            mentions: [{ user: 'dana@example.invalid', full_name: 'Dana Osei' }],
          }),
        ],
      })
    );

    const named = await screen.findByText('@Dana Osei');

    expect(named.tagName).toBe('STRONG');
  });
});
