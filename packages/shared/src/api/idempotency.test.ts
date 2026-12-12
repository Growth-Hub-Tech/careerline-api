import { describe, expect, it } from 'vitest';
import { ApiError } from './ApiError';
import { idempotencyHeaders, newRequestKey, retryLostReply } from './idempotency';

describe('idempotency', () => {
  it('makes a fresh key the API accepts', () => {
    const key = newRequestKey();
    expect(key).toMatch(/^[A-Za-z0-9_\-:.]{8,100}$/);
    expect(newRequestKey()).not.toBe(key);
    expect(idempotencyHeaders(key)).toEqual({ 'Idempotency-Key': key });
  });

  it('retries only a lost reply, twice at most', () => {
    const lost = new ApiError({ status: 0, message: 'offline', code: 'network' });
    const refused = new ApiError({ status: 409, message: 'no', code: 'conflict' });
    expect(retryLostReply(0, lost)).toBe(true);
    expect(retryLostReply(2, lost)).toBe(false);
    expect(retryLostReply(0, refused)).toBe(false);
  });
});
