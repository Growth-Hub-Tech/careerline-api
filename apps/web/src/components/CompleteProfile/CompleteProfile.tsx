import { useState } from 'react';
import { useForm, type Resolver } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { Navigate, useNavigate } from 'react-router-dom';
import { ApiError, describeAuthError } from '@careerline/shared';
import { applyFieldErrors } from '../../lib/forms/applyFieldErrors';
import {
  readPendingEmail,
  readPendingSignUp,
  useRegister,
  userNeedsType,
  useUserStore,
} from '../../lib/user';
import {
  EMPTY_ORGANISATION_PROFILE,
  completeOrganisationSignUpSchema,
  completeProfileSchema,
  toOrganisationProfile,
  type CompleteProfileValues,
  type OrganisationProfileValues,
} from '@careerline/validation';
import { OrganisationFields } from '../../features/organisation';
import { Alert } from '@careerline/ui/Alert';
import { AUTH_PATHS, AuthTitle, SplitAuthLayout, TextField } from '../Auth';
import { Button } from '@careerline/ui/Button';

type Values = CompleteProfileValues & { organisation?: OrganisationProfileValues };

export const CompleteProfile = () => {
  const [email] = useState(() => readPendingEmail() ?? '');
  const [{ accountType, referralCode }] = useState(readPendingSignUp);
  const forOrganisation = accountType === 'organisation';
  const navigate = useNavigate();
  const registerAccount = useRegister();
  const [formError, setFormError] = useState<string>();

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<Values>({
    resolver: (forOrganisation
      ? zodResolver(completeOrganisationSignUpSchema)
      : zodResolver(completeProfileSchema)) as Resolver<Values>,
    defaultValues: {
      fullName: '',
      phone: '',
      password: '',
      confirmPassword: '',
      ...(forOrganisation ? { organisation: EMPTY_ORGANISATION_PROFILE } : {}),
    },
  });

  const submit = handleSubmit(async (values) => {
    setFormError(undefined);

    try {
      const { fullName, phone, password, organisation } = values;
      await registerAccount.mutateAsync({
        email,
        fullName,
        phone,
        password,
        organisation: organisation ? toOrganisationProfile(organisation) : undefined,
        referralCode,
      });
      // An organisation's owner already has a type; anyone else picks one next
      const user = useUserStore.getState().user;
      navigate(user && userNeedsType(user) ? AUTH_PATHS.getStarted : '/dashboard', {
        replace: true,
      });
    } catch (error) {
      if (error instanceof ApiError && error.code === 'organisation_name_taken') {
        setError('organisation.name', {
          message: 'An organisation with this name already has an account. Choose another name.',
        });
        return;
      }
      if (!applyFieldErrors(error, ['fullName', 'phone', 'password'], setError)) {
        setFormError(describeAuthError(error));
      }
    }
  });

  if (!email) {
    return <Navigate to={AUTH_PATHS.signUp} replace />;
  }

  return (
    <SplitAuthLayout>
      <AuthTitle>
        {forOrganisation ? 'Set up your organisation' : 'Welcome to Careerline'}
      </AuthTitle>

      <form onSubmit={submit} noValidate className="mt-10 flex flex-col">
        {formError && (
          <Alert variant="error" className="mb-6">
            {formError}
          </Alert>
        )}

        <div className="flex flex-col gap-4">
          <TextField
            label="Email"
            type="email"
            defaultValue={email}
            placeholder="example@email.com"
            readOnly
          />
          <TextField
            label="Full name"
            autoComplete="name"
            placeholder="Enter your full name"
            error={errors.fullName?.message}
            {...register('fullName')}
          />
          <TextField
            label="Phone number"
            type="tel"
            autoComplete="tel"
            placeholder="Enter your phone number"
            error={errors.phone?.message}
            {...register('phone')}
          />
          <TextField
            label="Password"
            type="password"
            autoComplete="new-password"
            placeholder="Create a password"
            error={errors.password?.message}
            {...register('password')}
          />
          <TextField
            label="Confirm Password"
            type="password"
            autoComplete="new-password"
            placeholder="Re-enter your password"
            error={errors.confirmPassword?.message}
            {...register('confirmPassword')}
          />
        </div>

        {forOrganisation && (
          <fieldset className="mt-8 flex flex-col gap-4">
            <legend className="mb-4 font-heading text-lg font-semibold text-slate-900">
              Your organisation
            </legend>
            <OrganisationFields
              field={(name) => ({
                registration: register(`organisation.${name}`),
                error: errors.organisation?.[name]?.message,
              })}
            />
          </fieldset>
        )}

        <Button
          type="submit"
          fullWidth={false}
          isLoading={isSubmitting}
          className="mt-8 self-start"
        >
          Continue
        </Button>
      </form>
    </SplitAuthLayout>
  );
};
