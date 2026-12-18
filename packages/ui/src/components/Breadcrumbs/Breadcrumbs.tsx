import { Link } from 'react-router-dom';

export interface Crumb {
  readonly label: string;
  /** Leave out for the current page (the last crumb) */
  readonly to?: string;
}

export const Breadcrumbs = ({ items }: { readonly items: readonly Crumb[] }) => (
  <nav aria-label="Breadcrumb">
    <ol className="flex flex-wrap items-center gap-1.5 text-caption text-fg-muted">
      {items.map((crumb, index) => {
        const isLast = index === items.length - 1;
        return (
          <li key={`${index}-${crumb.label}`} className="flex items-center gap-1.5">
            {index > 0 && <span aria-hidden="true">/</span>}
            {isLast || !crumb.to ? (
              <span
                aria-current={isLast ? 'page' : undefined}
                className={isLast ? 'font-medium text-fg' : undefined}
              >
                {crumb.label}
              </span>
            ) : (
              <Link to={crumb.to} className="focus-ring rounded hover:text-fg hover:underline">
                {crumb.label}
              </Link>
            )}
          </li>
        );
      })}
    </ol>
  </nav>
);
