interface SkeletonProps {
  /** Size and shape, for example "h-8 w-32" */
  readonly className?: string;
  /** Draw this many text lines instead of one block (the last one shorter) */
  readonly lines?: number;
}

const BASE =
  'block animate-pulse rounded-md bg-slate-200 motion-reduce:animate-none dark:bg-slate-800';

// Decorative only: put aria-busy="true" on the region that is loading and a text status
// (PageLoader or a visually hidden "Loading…") for screen readers
export const Skeleton = ({ className = 'h-4 w-full', lines }: SkeletonProps) => {
  if (!lines)
    return <span aria-hidden="true" data-testid="skeleton" className={`${BASE} ${className}`} />;

  return (
    <span aria-hidden="true" data-testid="skeleton" className="flex flex-col gap-2">
      {Array.from({ length: lines }, (_, index) => (
        <span key={index} className={`${BASE} h-3 ${index === lines - 1 ? 'w-2/3' : 'w-full'}`} />
      ))}
    </span>
  );
};
