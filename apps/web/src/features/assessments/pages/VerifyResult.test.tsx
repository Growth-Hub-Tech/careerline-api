import { render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import type { ResultVerification } from '@careerline/shared';
import { apiGet } from '../../../lib/api';
import { VerifyResult } from './VerifyResult';

vi.mock('../../../lib/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../../lib/api')>()),
  apiGet: vi.fn(),
}));

const NUMBER = 'SKL-2026-000042';

const answer = (data: Partial<ResultVerification>) =>
  vi.mocked(apiGet).mockResolvedValue({
    result_number: NUMBER,
    issued_by: 'CareerLine',
    skills: [],
    ...data,
  });

const setup = () =>
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={[`/verify/${NUMBER}`]}>
        <Routes>
          <Route path="/verify/:resultNumber" element={<VerifyResult />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );

describe('VerifyResult', () => {
  beforeEach(() => vi.mocked(apiGet).mockReset());

  it('shows a valid result with its signature check', async () => {
    answer({
      status: 'valid',
      holder_name: 'Ada Lovelace',
      assessment_title: 'Data analyst screen',
      version_no: 2,
      skills: ['SQL', 'Python'],
      assessed_level: 'MID',
      percentage_score: null,
      completed_at: '2026-12-01T10:00:00Z',
      integrity: {
        signature_valid: true,
        algorithm: 'HMAC-SHA256',
        scheme: 'v2',
        issued_at: '2026-12-01T10:00:00Z',
      },
    });
    setup();
    expect(await screen.findByText('Verified by CareerLine')).toBeInTheDocument();
    expect(screen.getByText('Data analyst screen (version 2)')).toBeInTheDocument();
    expect(screen.getByText('SQL, Python')).toBeInTheDocument();
    expect(screen.queryByText('Score')).not.toBeInTheDocument();
  });

  it('warns when the record no longer matches its signature', async () => {
    answer({
      status: 'valid',
      holder_name: 'Ada Lovelace',
      integrity: {
        signature_valid: false,
        algorithm: 'HMAC-SHA256',
        scheme: 'v1',
        issued_at: '2026-12-01T10:00:00Z',
      },
    });
    setup();
    expect(await screen.findByText(/no longer matches what was issued/)).toBeInTheDocument();
  });

  it('says a withdrawn result was withdrawn, with no details', async () => {
    answer({ status: 'revoked', revoked_at: '2026-12-10T10:00:00Z' });
    setup();
    expect(await screen.findByText('This result was withdrawn')).toBeInTheDocument();
    expect(screen.queryByText('Verified by CareerLine')).not.toBeInTheDocument();
  });

  it('never confirms a number that is not public', async () => {
    answer({ status: 'not_found' });
    setup();
    expect(await screen.findByText('No public result has this number')).toBeInTheDocument();
  });
});
