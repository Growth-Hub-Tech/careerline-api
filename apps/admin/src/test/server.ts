// A stand-in for the admin API: answers fetch() from a table of handlers, in the API's envelope
type Handler = (body: unknown) => {
  status?: number;
  data?: unknown;
  error?: { code: string; message: string };
};

export const fakeApi = (handlers: Record<string, Handler>) => {
  const calls: { method: string; path: string; query: Record<string, string>; body: unknown }[] =
    [];
  vi.stubGlobal(
    'fetch',
    vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(String(input), 'http://admin.test');
      const method = init?.method ?? 'GET';
      const path = url.pathname.replace('/api/v1', '');
      const body: unknown = typeof init?.body === 'string' ? JSON.parse(init.body) : undefined;
      calls.push({ method, path, query: Object.fromEntries(url.searchParams), body });
      const handler = handlers[`${method} ${path}`];
      const reply = handler
        ? handler(body)
        : { status: 404, error: { code: 'not_found', message: 'Not found' } };
      const status = reply.status ?? 200;
      const payload =
        status < 400
          ? { success: true, data: reply.data ?? null, message: null }
          : { success: false, error: reply.error ?? { code: 'error', message: 'Failed' } };
      return Promise.resolve(
        new Response(JSON.stringify(payload), {
          status,
          headers: { 'Content-Type': 'application/json' },
        }),
      );
    }),
  );
  return calls;
};
