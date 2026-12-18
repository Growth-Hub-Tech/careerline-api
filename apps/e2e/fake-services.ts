/**
 * Stand-ins for Paystack and OpenAI, so the journeys run the API's real provider code without
 * reaching outside hosts. run.sh points the API at it: PAYSTACK_BASE_URL=<here>/paystack and
 * OPENAI_BASE_URL=<here>/v1 (read by the OpenAI SDK).
 *
 * Paystack: initialize returns a checkout page here, over HTTPS with run.sh's throwaway
 * certificate because the API only sends people to an https:// checkout. Paying on it sends the
 * signed charge.success webhook to the API, then returns the person to callback_url as Paystack
 * does; cancelling returns them with no webhook. verify answers from what was paid, "abandoned"
 * when nothing was. OpenAI: chat completions answer each task (the json_schema name) with a
 * fixed, valid answer; any other task is refused so a new AI call in a journey fails loudly.
 */
import { createHmac } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { createServer, type IncomingMessage, type ServerResponse } from 'node:http';
import { createServer as createSecureServer } from 'node:https';
import { AI_ANSWERS } from './fake-answers.ts';

const env = (name: string): string => {
  const value = process.env[name];
  if (!value) throw new Error(`${name} is not set: start the fakes with make e2e`);
  return value;
};

const PORT = Number(env('FAKE_SERVICES_PORT'));
const BASE_URL = `http://localhost:${PORT}`;
const CHECKOUT_PORT = Number(env('FAKE_CHECKOUT_PORT'));
const TLS = { key: readFileSync(env('FAKE_TLS_KEY')), cert: readFileSync(env('FAKE_TLS_CERT')) };
const SECRET_KEY = env('PAYSTACK_SECRET_KEY');
const WEBHOOK_URL = env('FAKE_PAYSTACK_WEBHOOK_URL');

interface Checkout {
  readonly transactionId: number;
  readonly reference: string;
  readonly amount: number;
  readonly currency: string;
  readonly email: string;
  readonly callbackUrl: string;
  paid: boolean;
}

const checkouts = new Map<string, Checkout>();

const readJson = async (request: IncomingMessage): Promise<Record<string, unknown>> => {
  const chunks: Buffer[] = [];
  for await (const chunk of request) chunks.push(chunk as Buffer);
  return chunks.length
    ? (JSON.parse(Buffer.concat(chunks).toString()) as Record<string, unknown>)
    : {};
};

const send = (response: ServerResponse, status: number, body: unknown) => {
  response.writeHead(status, { 'content-type': 'application/json' });
  response.end(JSON.stringify(body));
};

const transaction = (checkout: Checkout) => ({
  id: checkout.transactionId,
  status: checkout.paid ? 'success' : 'abandoned',
  reference: checkout.reference,
  amount: checkout.amount,
  currency: checkout.currency,
  channel: 'card',
  gateway_response: checkout.paid ? 'Approved' : 'Abandoned',
  customer: { email: checkout.email },
  authorization: { reusable: false },
});

const initialize = async (request: IncomingMessage, response: ServerResponse) => {
  const body = await readJson(request);
  const checkout: Checkout = {
    transactionId: checkouts.size + 1,
    reference: String(body.reference),
    amount: Number(body.amount),
    currency: String(body.currency),
    email: String(body.email),
    callbackUrl: String(body.callback_url),
    paid: false,
  };
  checkouts.set(checkout.reference, checkout);
  send(response, 200, {
    status: true,
    message: 'Authorization URL created',
    data: {
      authorization_url: `https://localhost:${CHECKOUT_PORT}/paystack/checkout/${checkout.reference}`,
      access_code: `access-${checkout.reference}`,
      reference: checkout.reference,
    },
  });
};

const checkoutPage = (checkout: Checkout, response: ServerResponse) => {
  response.writeHead(200, { 'content-type': 'text/html' });
  response.end(`<!doctype html><title>Fake Paystack</title><h1>Fake Paystack</h1>
<p>${checkout.currency} ${checkout.amount / 100}</p>
<form method="post" action="/paystack/checkout/${checkout.reference}/pay"><button>Pay now</button></form>
<form method="post" action="/paystack/checkout/${checkout.reference}/cancel"><button>Cancel payment</button></form>`);
};

const sendBack = (checkout: Checkout, response: ServerResponse) => {
  const back = new URL(checkout.callbackUrl);
  back.searchParams.set('reference', checkout.reference);
  response.writeHead(303, { location: back.toString() });
  response.end();
};

/** Paystack's order: the webhook reaches the API, then the person is sent back. */
const pay = async (checkout: Checkout, response: ServerResponse) => {
  checkout.paid = true;
  const body = JSON.stringify({ event: 'charge.success', data: transaction(checkout) });
  const signature = createHmac('sha512', SECRET_KEY).update(body).digest('hex');
  const webhook = await fetch(WEBHOOK_URL, {
    method: 'POST',
    headers: { 'content-type': 'application/json', 'x-paystack-signature': signature },
    body,
  });
  if (!webhook.ok) {
    send(response, 502, { error: `The API answered the webhook with ${webhook.status}` });
    return;
  }
  sendBack(checkout, response);
};

const chat = async (request: IncomingMessage, response: ServerResponse) => {
  const body = await readJson(request);
  const format = body.response_format as { json_schema?: { name?: string } } | undefined;
  const task = format?.json_schema?.name ?? '';
  const answer = AI_ANSWERS[task];
  if (answer === undefined) {
    send(response, 400, {
      error: { message: `No fake answer for task "${task}"`, type: 'invalid_request_error' },
    });
    return;
  }
  send(response, 200, {
    id: `chatcmpl-${Date.now()}`,
    object: 'chat.completion',
    created: Math.floor(Date.now() / 1000),
    model: body.model,
    choices: [
      {
        index: 0,
        message: { role: 'assistant', content: JSON.stringify(answer) },
        finish_reason: 'stop',
      },
    ],
    usage: { prompt_tokens: 100, completion_tokens: 50, total_tokens: 150 },
  });
};

const route = async (request: IncomingMessage, response: ServerResponse) => {
  const { pathname } = new URL(request.url ?? '/', BASE_URL);
  const checkoutMatch = /^\/paystack\/(?:checkout|transaction\/verify)\/([^/]+)/.exec(pathname);
  const checkout = checkoutMatch ? checkouts.get(checkoutMatch[1]) : undefined;

  if (request.method === 'GET' && pathname === '/health') return send(response, 200, { ok: true });
  if (request.method === 'POST' && pathname === '/paystack/transaction/initialize') {
    return initialize(request, response);
  }
  if (
    checkout &&
    request.method === 'GET' &&
    pathname.startsWith('/paystack/transaction/verify/')
  ) {
    return send(response, 200, {
      status: true,
      message: 'Verification successful',
      data: transaction(checkout),
    });
  }
  if (checkout && request.method === 'GET' && pathname.endsWith(checkout.reference)) {
    return checkoutPage(checkout, response);
  }
  if (checkout && request.method === 'POST' && pathname.endsWith('/pay'))
    return pay(checkout, response);
  if (checkout && request.method === 'POST' && pathname.endsWith('/cancel'))
    return sendBack(checkout, response);
  if (request.method === 'POST' && pathname === '/v1/chat/completions')
    return chat(request, response);
  send(response, 404, {
    status: false,
    message: `The fake services have no ${request.method} ${pathname}`,
  });
};

const handle = (request: IncomingMessage, response: ServerResponse) => {
  route(request, response).catch((error: unknown) => {
    console.error(error);
    send(response, 500, { status: false, message: String(error) });
  });
};

createServer(handle).listen(PORT);
createSecureServer(TLS, handle).listen(CHECKOUT_PORT);
