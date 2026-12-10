import type { ReactNode } from 'react';

interface TopBarProps {
  /** Usually the product name or the current area */
  readonly title?: ReactNode;
  /** Right-hand controls: account menu, theme switch */
  readonly actions?: ReactNode;
  /** Shows a menu button on small screens (opens the side navigation) */
  readonly onMenuClick?: () => void;
  readonly menuExpanded?: boolean;
  readonly menuControls?: string;
  readonly menuLabel?: string;
}

export const TopBar = ({
  title,
  actions,
  onMenuClick,
  menuExpanded = false,
  menuControls,
  menuLabel = 'Open navigation',
}: TopBarProps) => (
  <header className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b border-line bg-surface px-4">
    {onMenuClick && (
      <button
        type="button"
        aria-label={menuLabel}
        aria-expanded={menuExpanded}
        aria-controls={menuControls}
        onClick={onMenuClick}
        className="focus-ring -ml-1 rounded-lg p-2 text-fg hover:bg-surface-muted lg:hidden"
      >
        <svg aria-hidden="true" viewBox="0 0 20 20" className="size-5" fill="none">
          <path
            d="M3 5h14M3 10h14M3 15h14"
            stroke="currentColor"
            strokeWidth="1.75"
            strokeLinecap="round"
          />
        </svg>
      </button>
    )}
    <div className="min-w-0 flex-1 truncate text-[15px] font-semibold text-fg">{title}</div>
    {actions && <div className="flex items-center gap-2">{actions}</div>}
  </header>
);
