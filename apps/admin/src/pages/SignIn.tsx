import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { useQuery } from '@tanstack/react-query';
import { Navigate, useLocation, useNavigate } from 'react-router-dom';
import { API_ROUTES, describeError, type AdminAccount } from '@careerline/shared';
import { adminSignInSchema, type AdminSignInValues } from '@careerline/validation';
import { Alert } from '@careerline/ui/Alert';
import { Button } from '@careerline/ui/Button';
import { TextField } from '@careerline/ui/TextField';
import { AuthCard } from '../components/AuthCard';
import { adminKeys, adminQueries, apiPost } from '../lib/api';
import { queryClient } from '../lib/queryClient';

const destination = (state: unknown) => {
  const from = (state as { from?: unknown } | null)?.from;
  return typeof from === 'string' && from.startsWith('/') && !from.startsWith('//') ? from : '/';
};

export const SignIn = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const me = useQuery(adminQueries.me());
  const [error, setError] = useState<string>();
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<AdminSignInValues>({
    resolver: zodResolver(adminSignInSchema),
    defaultValues: { email: '', password: '' },
  });

  if (me.data) return <Navigate to={destination(location.state)} replace />;

  const submit = handleSubmit(async (values) => {
    setError(undefined);
    try {
      const admin = await apiPost<AdminAccount>(API_ROUTES.admin.login, values, { auth: false });
      queryClient.setQueryData(adminKeys.me, admin);
      navigate(destination(location.state), { replace: true });
    } catch (signInError) {
      setError(describeError(signInError));
    }
  });

  return (
    <AuthCard title="Sign in">
      <form onSubmit={submit} noValidate className="flex flex-col gap-4">
        {error && <Alert variant="error">{error}</Alert>}
        <TextField
          label="Email"
          type="email"
          autoComplete="username"
          error={errors.email?.message}
          {...register('email')}
        />
        <TextField
          label="Password"
          type="password"
          autoComplete="current-password"
          error={errors.password?.message}
          {...register('password')}
        />
        <Button type="submit" isLoading={isSubmitting}>
          Sign in
        </Button>
      </form>
    </AuthCard>
  );
};
