import { cloneElement, useEffect, useId, useState, type ReactElement, type ReactNode } from 'react';

interface TooltipProps {
  readonly content: ReactNode;
  /** One focusable element (a button or link); it is described by the tooltip */
  readonly children: ReactElement<{ 'aria-describedby'?: string }>;
  readonly placement?: 'top' | 'bottom';
}

// Shows on hover and keyboard focus, hides on Escape. The text describes the trigger even when
// hidden, so screen readers always get it. Never put the only copy of important text here.
export const Tooltip = ({ content, children, placement = 'top' }: TooltipProps) => {
  const id = useId();
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (event: globalThis.KeyboardEvent) => {
      if (event.key === 'Escape') setOpen(false);
    };
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [open]);

  return (
    <span
      className="relative inline-flex"
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
      onFocus={() => setOpen(true)}
      onBlur={() => setOpen(false)}
    >
      {cloneElement(children, { 'aria-describedby': id })}
      <span
        role="tooltip"
        id={id}
        hidden={!open}
        className={`pointer-events-none absolute left-1/2 z-40 w-max max-w-64 -translate-x-1/2 rounded-lg bg-slate-950 px-2.5 py-1.5 text-[12px] leading-snug text-white shadow-popover dark:bg-slate-100 dark:text-slate-950 ${
          placement === 'top' ? 'bottom-full mb-2' : 'top-full mt-2'
        }`}
      >
        {content}
      </span>
    </span>
  );
};
