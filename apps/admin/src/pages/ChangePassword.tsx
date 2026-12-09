import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { useQuery } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import { API_ROUTES, ApiError, describeError, type AdminAccount } from '@careerline/shared';
import {
  ADMIN_PASSWORD_MIN_LENGTH,
  adminPasswordChangeSchema,
  type AdminPasswordChangeValues,
} from '@careerline/validation';
import { Alert } from '@careerline/ui/Alert';
import { Button } from '@careerline/ui/Button';
import { TextField } from '@careerline/ui/TextField';
import { AuthCard } from '../components/AuthCard';
import { adminKeys, adminQueries, apiPost } from '../lib/api';
import { queryClient } from '../lib/queryClient';

// The first sign-in uses a temporary password; nothing else opens until it is replaced
export const ChangePassword = () => {
  const navigate = useNavigate();
  const { data: admin } = useQuery(adminQueries.me());
  const [error, setError] = useState<string>();
  const {
    register,
    handleSubmit,
    setError: setFieldError,
    formState: { errors, isSubmitting },
  } = useForm<AdminPasswordChangeValues>({
    resolver: zodResolver(adminPasswordChangeSchema),
    defaultValues: { currentPassword: '', newPassword: '', confirmPassword: '' },
  });

  const submit = handleSubmit(async ({ currentPassword, newPassword }) => {
    setError(undefined);
    try {
      const updated = await apiPost<AdminAccount>(API_ROUTES.admin.password, {
        current_password: currentPassword,
        new_password: newPassword,
      });
      queryClient.setQueryData(adminKeys.me, updated);
      navigate('/', { replace: true });
    } catch (changeError) {
      if (changeError instanceof ApiError && changeError.code === 'wrong_password') {
        setFieldError('currentPassword', { message: changeError.message });
      } else if (changeError instanceof ApiError && changeError.code === 'weak_password') {
        setFieldError('newPassword', { message: changeError.message });
      } else {
        setError(describeError(changeError));
      }
    }
  });

  return (
    <AuthCard title={admin?.must_change_password ? 'Choose your password' : 'Change your password'}>
      {admin?.must_change_password && (
        <p className="text-[14px] text-fg-muted">
          You signed in with a temporary password. Choose your own to continue.
        </p>
      )}
      <form onSubmit={submit} noValidate className="flex flex-col gap-4">
        {error && <Alert variant="error">{error}</Alert>}
        <TextField
          label="Current password"
          type="password"
          autoComplete="current-password"
          error={errors.currentPassword?.message}
          {...register('currentPassword')}
        />
        <TextField
          label="New password"
          type="password"
          autoComplete="new-password"
          hint={`At least ${ADMIN_PASSWORD_MIN_LENGTH} characters. A short phrase is easier to remember.`}
          error={errors.newPassword?.message}
          {...register('newPassword')}
        />
        <TextField
          label="Repeat the new password"
          type="password"
          autoComplete="new-password"
          error={errors.confirmPassword?.message}
          {...register('confirmPassword')}
        />
        <Button type="submit" isLoading={isSubmitting}>
          Save password
        </Button>
      </form>
    </AuthCard>
  );
};
