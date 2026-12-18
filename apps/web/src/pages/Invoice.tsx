import { useQuery } from '@tanstack/react-query';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { Button, LINK_CLASS } from '@careerline/ui/Button';
import { QueryState } from '@careerline/ui/PageState';
import { StatusLabel } from '@careerline/ui/StatusLabel';
import { formatDate, formatMoney } from '@careerline/shared';
import { paymentQueries } from '../lib/api/queries';
import { PAYMENT_STATUS } from '../lib/payments/labels';

// One paid payment's invoice, ready to print. ?organisation=<id>: one of that organisation's
export const Invoice = () => {
  const { reference = '' } = useParams();
  const [search] = useSearchParams();
  const organisation = Number(search.get('organisation'));
  const organisationId =
    Number.isInteger(organisation) && organisation > 0 ? organisation : undefined;
  const invoice = useQuery(paymentQueries.invoice(reference, organisationId));
  const back = organisationId === undefined ? '/billing' : '/organisation/billing';

  return (
    <div className="flex w-full max-w-[800px] flex-col gap-6 px-5 py-10 sm:px-20">
      <Link to={back} className={`${LINK_CLASS} w-fit print:hidden`}>
        Back to billing
      </Link>
      <QueryState query={invoice} loadingTitle="Loading the invoice">
        {(data) => (
          <article className="flex flex-col gap-6 rounded-2xl border border-slate-200 bg-white p-6 sm:p-8">
            <header className="flex flex-wrap items-start justify-between gap-4">
              <div className="flex flex-col gap-1">
                <h1 className="page-title">Invoice {data.number}</h1>
                <p className="text-[15px] text-slate-600">Issued {formatDate(data.issued_at)}</p>
              </div>
              <StatusLabel status={PAYMENT_STATUS[data.status].tone}>
                {PAYMENT_STATUS[data.status].label}
              </StatusLabel>
            </header>
            <dl className="grid gap-4 text-[15px] sm:grid-cols-2">
              <div>
                <dt className="font-semibold text-slate-800">Billed to</dt>
                <dd className="text-slate-600">
                  {data.organisation_name && (
                    <span className="block">{data.organisation_name}</span>
                  )}
                  <span className="block">{data.customer_name}</span>
                  <span className="block break-all">{data.customer_email}</span>
                </dd>
              </div>
              <div>
                <dt className="font-semibold text-slate-800">Payment reference</dt>
                <dd className="break-all text-slate-600">{data.reference}</dd>
              </div>
            </dl>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-[15px]">
                <caption className="sr-only">What was bought</caption>
                <thead className="border-b border-slate-200 text-slate-600">
                  <tr>
                    <th scope="col" className="py-2 font-semibold">
                      Item
                    </th>
                    <th scope="col" className="py-2 text-right font-semibold">
                      Quantity
                    </th>
                    <th scope="col" className="py-2 text-right font-semibold">
                      Amount
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {data.lines.map((line) => (
                    <tr key={line.description} className="border-b border-slate-100">
                      <td className="py-2 text-slate-800">{line.description}</td>
                      <td className="py-2 text-right text-slate-800">{line.quantity}</td>
                      <td className="py-2 text-right text-slate-800">{formatMoney(line.amount)}</td>
                    </tr>
                  ))}
                </tbody>
                <tfoot>
                  <tr>
                    <th scope="row" colSpan={2} className="py-3 text-right font-semibold">
                      Total
                    </th>
                    <td className="py-3 text-right text-[18px] font-bold text-slate-950">
                      {formatMoney(data.total)}
                    </td>
                  </tr>
                </tfoot>
              </table>
            </div>
            <div className="print:hidden">
              <Button fullWidth={false} onClick={() => window.print()}>
                Print or save as PDF
              </Button>
            </div>
          </article>
        )}
      </QueryState>
    </div>
  );
};
