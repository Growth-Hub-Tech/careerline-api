import { Button } from '@careerline/ui/Button';

interface PagerProps {
  readonly offset: number;
  readonly total: number;
  readonly pageSize: number;
  readonly onChange: (offset: number) => void;
}

// Earlier and later pages of a list; nothing when it fits on one page
export const Pager = ({ offset, total, pageSize, onChange }: PagerProps) => {
  if (total <= pageSize) return null;
  return (
    <nav aria-label="Pages" className="flex items-center gap-3">
      <Button
        variant="transparent"
        border="solid"
        fullWidth={false}
        disabled={offset === 0}
        onClick={() => onChange(Math.max(0, offset - pageSize))}
      >
        Previous
      </Button>
      <span className="text-[14px] text-fg-muted">
        {offset + 1}–{Math.min(offset + pageSize, total)} of {total}
      </span>
      <Button
        variant="transparent"
        border="solid"
        fullWidth={false}
        disabled={offset + pageSize >= total}
        onClick={() => onChange(offset + pageSize)}
      >
        Next
      </Button>
    </nav>
  );
};
