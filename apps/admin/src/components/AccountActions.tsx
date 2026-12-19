import { useState } from 'react';
import type { AdminUser } from '@careerline/shared';
import { Button } from '@careerline/ui/Button';
import { ConfirmDialog } from '@careerline/ui/Dialog';
import { useAccountAction } from '../lib/accountActions';

export type AccountAction = 'suspend' | 'unsuspend' | 'delete';

export interface ActionCopy {
  readonly title: string;
  readonly description: string;
  readonly label: string;
}

interface AccountActionsProps<T> {
  readonly state: AdminUser['state'];
  readonly copy: Record<AccountAction, ActionCopy>;
  readonly run: (action: AccountAction) => Promise<T>;
  readonly onDone?: (result: T) => void;
}

// Suspend, lift or delete, each behind a confirm step; a deleted account offers nothing
export const AccountActions = <T,>({ state, copy, run, onDone }: AccountActionsProps<T>) => {
  const [asking, setAsking] = useState<AccountAction | null>(null);
  const action = useAccountAction(
    (name: AccountAction) => run(name),
    (result) => {
      onDone?.(result);
      setAsking(null);
    },
  );
  if (state === 'deleted') return null;
  const offered: AccountAction[] = [state === 'suspended' ? 'unsuspend' : 'suspend', 'delete'];
  return (
    <div className="flex flex-wrap gap-3">
      {offered.map((name) => (
        <Button
          key={name}
          variant="transparent"
          border="solid"
          fullWidth={false}
          onClick={() => {
            action.reset();
            setAsking(name);
          }}
        >
          {copy[name].label}
        </Button>
      ))}
      {asking && (
        <ConfirmDialog
          open
          title={copy[asking].title}
          description={copy[asking].description}
          confirmLabel={copy[asking].label}
          isPending={action.isPending}
          error={action.error}
          onConfirm={() => action.mutate(asking)}
          onClose={() => setAsking(null)}
        />
      )}
    </div>
  );
};
