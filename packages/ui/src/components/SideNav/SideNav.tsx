import { useId, type ReactNode } from 'react';
import { NavLink } from 'react-router-dom';

export interface SideNavItem {
  readonly to: string;
  readonly label: string;
  readonly icon?: ReactNode;
  /** Match the path exactly (for an index page such as "/") */
  readonly end?: boolean;
}

export interface SideNavGroup {
  readonly label?: string;
  readonly items: readonly SideNavItem[];
}

interface SideNavProps {
  /** The navigation's accessible name, for example "Admin" */
  readonly label: string;
  readonly groups: readonly SideNavGroup[];
  /** Called after a link is followed (closes a mobile drawer) */
  readonly onNavigate?: () => void;
  readonly className?: string;
}

const NavGroup = ({ group, onNavigate }: { group: SideNavGroup; onNavigate?: () => void }) => {
  const headingId = useId();
  return (
    <div className="flex flex-col gap-1">
      {group.label && (
        <p
          id={headingId}
          className="px-3 pt-3 pb-1 text-[11px] font-semibold tracking-wide text-fg-muted uppercase"
        >
          {group.label}
        </p>
      )}
      <ul aria-labelledby={group.label ? headingId : undefined} className="flex flex-col gap-0.5">
        {group.items.map((item) => (
          <li key={item.to}>
            <NavLink
              to={item.to}
              end={item.end}
              onClick={onNavigate}
              className={({ isActive }) =>
                `focus-ring flex items-center gap-3 rounded-lg px-3 py-2 text-[14px] font-medium ${
                  isActive
                    ? 'bg-surface-muted text-fg'
                    : 'text-fg-muted hover:bg-surface-muted hover:text-fg'
                }`
              }
            >
              {item.icon && (
                <span aria-hidden="true" className="flex size-5 items-center justify-center">
                  {item.icon}
                </span>
              )}
              {item.label}
            </NavLink>
          </li>
        ))}
      </ul>
    </div>
  );
};

// The current page's link gets aria-current="page" from NavLink
export const SideNav = ({ label, groups, onNavigate, className = '' }: SideNavProps) => (
  <nav aria-label={label} className={`flex flex-col gap-2 ${className}`}>
    {groups.map((group, index) => (
      <NavGroup key={group.label ?? index} group={group} onNavigate={onNavigate} />
    ))}
  </nav>
);
