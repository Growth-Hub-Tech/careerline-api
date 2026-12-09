import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import * as z from 'zod';
import { Alert } from '@careerline/ui/Alert';
import { Button, LINK_CLASS } from '@careerline/ui/Button';
import { ConfirmDialog } from '@careerline/ui/Dialog';
import { QueryState } from '@careerline/ui/PageState';
import { Checkbox } from '@careerline/ui/Checkbox';
import { Select } from '@careerline/ui/Select';
import { Textarea } from '@careerline/ui/Textarea';
import { TextField } from '@careerline/ui/TextField';
import type { Account, Profile } from '../lib/api';
import { ApiError } from '@careerline/shared';
import { describeError } from '@careerline/shared';
import {
  profileQueries,
  useAccount,
  useChangePassword,
  useUpdateAccount,
  useUpdateProfile,
} from '../lib/api/queries';
import { useCurrentUser, useSignOutEverywhere } from '../lib/user';
import { fullName, newPassword, phone } from '../lib/validation/auth';
import {
  BUDGET_OPTIONS,
  profileSchema,
  profileUpdate,
  profileValues,
  type ProfileValues,
} from '../lib/validation/profile';
import { Section } from '@careerline/ui/Section';

const detailsSchema = z.object({
  fullName: fullName.min(1, 'Enter your name'),
  phone,
});

type DetailsValues = z.infer<typeof detailsSchema>;

// A saved name shows everywhere at once: the account in the cache is replaced, and the signed-in
// user follows it
const Details = ({ account }: { account: Account }) => {
  const updateAccount = useUpdateAccount();
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string>();
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<DetailsValues>({
    resolver: zodResolver(detailsSchema),
    defaultValues: { fullName: account.full_name, phone: account.phone ?? '' },
  });

  const save = handleSubmit(async (values) => {
    setSaved(false);
    setError(undefined);
    try {
      await updateAccount.mutateAsync({
        full_name: values.fullName.trim(),
        phone: values.phone.trim() || null,
      });
      setSaved(true);
    } catch (saveError) {
      setError(describeError(saveError));
    }
  });

  return (
    <Section title="Your details">
      <div className="flex flex-col gap-2">
        <p className="text-[14px] font-medium text-slate-800">Email</p>
        <p className="text-[16px] break-all text-slate-900">{account.email}</p>
      </div>
      <form onSubmit={save} noValidate className="flex flex-col gap-4">
        {error && <Alert variant="error">{error}</Alert>}
        <TextField
          label="Full name"
          autoComplete="name"
          error={errors.fullName?.message}
          {...register('fullName')}
        />
        <TextField
          label="Phone"
          type="tel"
          autoComplete="tel"
          error={errors.phone?.message}
          {...register('phone')}
        />
        {saved && <Alert variant="success">Your details are saved.</Alert>}
        <Button type="submit" fullWidth={false} className="self-start" isLoading={isSubmitting}>
          Save details
        </Button>
      </form>
    </Section>
  );
};

const ProfileForm = ({ profile }: { profile: Profile }) => {
  const updateProfile = useUpdateProfile();
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string>();
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<ProfileValues>({
    resolver: zodResolver(profileSchema),
    defaultValues: profileValues(profile),
  });

  const save = handleSubmit(async (values) => {
    setSaved(false);
    setError(undefined);
    try {
      await updateProfile.mutateAsync(profileUpdate(values));
      setSaved(true);
    } catch (saveError) {
      setError(describeError(saveError));
    }
  });

  return (
    <Section title="Your profile">
      <p className="text-[14px] text-slate-600">
        Your profile shapes your career recommendations and what recruiters see if you let them find
        you. Leave a field empty to clear it.
      </p>
      <form onSubmit={save} noValidate className="flex flex-col gap-4">
        {error && <Alert variant="error">{error}</Alert>}
        <TextField
          label="Headline"
          placeholder="Self-taught frontend developer"
          error={errors.headline?.message}
          {...register('headline')}
        />
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField
            label="Current role"
            autoComplete="organization-title"
            error={errors.currentRole?.message}
            {...register('currentRole')}
          />
          <TextField
            label="Years of experience"
            inputMode="numeric"
            error={errors.yearsExperience?.message}
            {...register('yearsExperience')}
          />
          <TextField
            label="Location"
            autoComplete="address-level2"
            error={errors.location?.message}
            {...register('location')}
          />
          <TextField
            label="Hours a week for learning"
            inputMode="numeric"
            error={errors.weeklyHours?.message}
            {...register('weeklyHours')}
          />
        </div>
        <Select
          label="What you can spend on training"
          options={BUDGET_OPTIONS}
          error={errors.budget?.message}
          {...register('budget')}
        />
        <TextField
          label="LinkedIn profile"
          type="url"
          placeholder="https://www.linkedin.com/in/your-name"
          error={errors.linkedinUrl?.message}
          {...register('linkedinUrl')}
        />
        <Textarea
          label="Your goals"
          hint="One per line, up to 10."
          rows={4}
          error={errors.goals?.message}
          {...register('goals')}
        />
        <Checkbox
          label="Let recruiters find my profile and skill levels"
          hint="You can turn this off at any time, here or in the privacy centre."
          {...register('shareWithRecruiters')}
        />
        {saved && <Alert variant="success">Your profile is saved.</Alert>}
        <Button type="submit" fullWidth={false} className="self-start" isLoading={isSubmitting}>
          Save profile
        </Button>
      </form>
    </Section>
  );
};

// Only people who take tests themselves have a profile worth editing
const YourProfile = () => {
  const profile = useQuery(profileQueries.detail());

  return (
    <QueryState query={profile} loadingTitle="Loading your profile">
      {(data) => <ProfileForm profile={data} />}
    </QueryState>
  );
};

const passwordSchema = z
  .object({
    current: z.string().min(1, 'Enter your current password'),
    next: newPassword,
    repeat: z.string(),
  })
  .refine((values) => values.next === values.repeat, {
    message: 'The passwords do not match',
    path: ['repeat'],
  });

type PasswordValues = z.infer<typeof passwordSchema>;

const ChangePassword = () => {
  const changePassword = useChangePassword();
  const [changed, setChanged] = useState(false);
  const [error, setError] = useState<string>();
  const {
    register,
    handleSubmit,
    reset,
    setError: setFieldError,
    formState: { errors, isSubmitting },
  } = useForm<PasswordValues>({
    resolver: zodResolver(passwordSchema),
    defaultValues: { current: '', next: '', repeat: '' },
  });

  const change = handleSubmit(async (values) => {
    setChanged(false);
    setError(undefined);
    try {
      await changePassword.mutateAsync({
        current_password: values.current,
        new_password: values.next,
      });
      reset();
      setChanged(true);
    } catch (changeError) {
      if (changeError instanceof ApiError && changeError.code === 'wrong_password') {
        setFieldError('current', { message: 'That is not your current password' });
      } else {
        setError(describeError(changeError));
      }
    }
  });

  return (
    <Section title="Change password">
      <form onSubmit={change} noValidate className="flex flex-col gap-4">
        {error && <Alert variant="error">{error}</Alert>}
        <TextField
          label="Current password"
          type="password"
          autoComplete="current-password"
          error={errors.current?.message}
          {...register('current')}
        />
        <TextField
          label="New password"
          type="password"
          autoComplete="new-password"
          error={errors.next?.message}
          {...register('next')}
        />
        <TextField
          label="Repeat new password"
          type="password"
          autoComplete="new-password"
          error={errors.repeat?.message}
          {...register('repeat')}
        />
        {changed && (
          <Alert variant="success">
            Your password was changed. Your other devices were signed out.
          </Alert>
        )}
        <Button type="submit" fullWidth={false} className="self-start" isLoading={isSubmitting}>
          Change password
        </Button>
      </form>
    </Section>
  );
};

const SignOutEverywhere = () => {
  const signOutEverywhere = useSignOutEverywhere();
  const [isAsking, setIsAsking] = useState(false);

  return (
    <Section title="Devices">
      <p className="text-[15px] text-slate-600">
        Signed in on a shared or lost device? Sign out of every device, including this one.
      </p>
      <Button
        variant="transparent"
        border="solid"
        fullWidth={false}
        className="self-start"
        onClick={() => setIsAsking(true)}
      >
        Sign out everywhere
      </Button>
      <ConfirmDialog
        open={isAsking}
        title="Sign out of every device?"
        description="You will be signed out here too and need your password to sign in again."
        confirmLabel="Sign out everywhere"
        isPending={signOutEverywhere.isPending || signOutEverywhere.isSuccess}
        error={signOutEverywhere.error}
        onConfirm={() => signOutEverywhere.mutate()}
        onClose={() => setIsAsking(false)}
      />
    </Section>
  );
};

export const Settings = () => {
  const account = useAccount();
  const { userType } = useCurrentUser();
  const takesTests = userType === 'beginner' || userType === 'self-test';

  return (
    <div className="flex w-full max-w-[760px] flex-col gap-8 px-5 py-10 sm:px-20">
      <header className="flex flex-col gap-2">
        <h1 className="page-title">Settings</h1>
        <p className="text-[15px] text-slate-600">
          {takesTests
            ? 'Your account details, profile and password.'
            : 'Your account details and password.'}
        </p>
      </header>
      <QueryState query={account} loadingTitle="Loading your account">
        {(details) => (
          <>
            <Details account={details} />
            {takesTests && <YourProfile />}
            <ChangePassword />
            <SignOutEverywhere />
            <p className="flex flex-wrap gap-x-6 gap-y-2 text-[15px]">
              <Link to="/settings/privacy" className={LINK_CLASS}>
                Privacy centre
              </Link>
              <Link to="/billing" className={LINK_CLASS}>
                Billing
              </Link>
            </p>
          </>
        )}
      </QueryState>
    </div>
  );
};
