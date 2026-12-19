import { useMutation } from '@tanstack/react-query';
import { adminKeys } from './api';
import { queryClient } from './queryClient';

// A change to a person, organisation or payment: every list, detail and the dashboard refresh
export const useAccountAction = <A, T>(run: (arg: A) => Promise<T>, onDone?: (result: T) => void) =>
  useMutation({
    mutationFn: run,
    onSuccess: (result) => {
      void queryClient.invalidateQueries({ queryKey: adminKeys.accounts });
      void queryClient.invalidateQueries({ queryKey: ['admin', 'dashboard'] });
      onDone?.(result);
    },
  });
