import { useEffect, useId, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { LuBell } from 'react-icons/lu';
import { formatDate } from '@careerline/shared';
import type { AppNotification } from '@careerline/shared';
import { notificationQueries, useMarkNotificationSeen } from '../../lib/api/queries';

const Notice = ({ notice, onOpen }: { notice: AppNotification; onOpen: () => void }) => {
  const seen = useMarkNotificationSeen();
  return (
    <li className="flex flex-col gap-1 border-b border-slate-100 px-4 py-3 last:border-b-0">
      <p
        className={`text-[14px] ${notice.seen_at ? 'text-slate-600' : 'font-semibold text-slate-950'}`}
      >
        {notice.title}
      </p>
      {notice.body && <p className="text-[13px] text-slate-600">{notice.body}</p>}
      <div className="flex flex-wrap items-center gap-3 text-[13px]">
        <span className="text-slate-500">{formatDate(notice.created_at)}</span>
        {notice.invitation_id !== null && (
          <Link
            to="/tasks"
            className="font-medium text-indigo-700 underline focus-ring"
            onClick={() => {
              if (!notice.seen_at) seen.mutate(notice.notification_id);
              onOpen();
            }}
          >
            Open in Tasks
          </Link>
        )}
        {!notice.seen_at && (
          <button
            type="button"
            className="cursor-pointer font-medium text-slate-700 underline focus-ring"
            disabled={seen.isPending}
            onClick={() => seen.mutate(notice.notification_id)}
          >
            Mark as seen
          </button>
        )}
      </div>
    </li>
  );
};

// The top bar's bell: the newest in-app notices, with the unseen ones counted
export const NotificationsBell = () => {
  const panelId = useId();
  const [open, setOpen] = useState(false);
  const notices = useQuery(notificationQueries.list());
  const unseen = (notices.data ?? []).filter((notice) => !notice.seen_at).length;

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setOpen(false);
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [open]);

  return (
    <div className="relative">
      <button
        type="button"
        aria-label={unseen > 0 ? `Notifications, ${unseen} new` : 'Notifications'}
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((value) => !value)}
        className="relative cursor-pointer rounded-full p-2 text-slate-700 transition-colors hover:bg-gray-50 focus-ring"
      >
        <LuBell size={20} aria-hidden="true" />
        {unseen > 0 && (
          <span
            aria-hidden="true"
            className="absolute -top-0.5 -right-0.5 flex min-w-5 items-center justify-center rounded-full bg-red-600 px-1 text-[11px] font-semibold text-white"
          >
            {unseen}
          </span>
        )}
      </button>
      {open && (
        <div
          id={panelId}
          className="absolute right-0 z-30 mt-2 w-[min(360px,calc(100vw-2rem))] rounded-xl border border-slate-200 bg-white shadow-lg"
        >
          <p className="border-b border-slate-100 px-4 py-3 text-[14px] font-semibold text-slate-950">
            Notifications
          </p>
          {notices.isError ? (
            <p className="px-4 py-3 text-[14px] text-red-700">Notifications could not load.</p>
          ) : (notices.data ?? []).length === 0 ? (
            <p className="px-4 py-3 text-[14px] text-slate-600">Nothing new.</p>
          ) : (
            <ul className="max-h-[60vh] overflow-y-auto">
              {(notices.data ?? []).map((notice) => (
                <Notice
                  key={notice.notification_id}
                  notice={notice}
                  onOpen={() => setOpen(false)}
                />
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
};
