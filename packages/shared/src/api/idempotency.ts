import { hasStatus } from './ApiError';

// The API applies a request sent again with the same key only once and answers with the first
// result (answers and submits of a test): a retry after a lost reply cannot count twice
export const IDEMPOTENCY_HEADER = 'Idempotency-Key';

export const newRequestKey = () => crypto.randomUUID();

export const idempotencyHeaders = (key: string) => ({ [IDEMPOTENCY_HEADER]: key });

// For a mutation that sends a key: try again (with the same key) when the reply was lost
export const retryLostReply = (failures: number, error: unknown) =>
  failures < 2 && hasStatus(error, 0);
