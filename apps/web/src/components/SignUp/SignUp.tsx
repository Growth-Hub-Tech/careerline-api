import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { LuBuilding2, LuUser } from 'react-icons/lu';
import { rememberPendingEmail, type AccountType } from '../../lib/user';
import { signUpSchema, type SignUpValues } from '@careerline/validation';
import { AUTH_PATHS, AuthTitle, DashedLink, SplitAuthLayout, TextField } from '../Auth';
import { Button } from '@careerline/ui/Button';

const ACCOUNT_TYPES: readonly { value: AccountType; title: string; description: string }[] = [
  { value: 'individual', title: 'Just me', description: 'Test your skills and plan your path.' },
  {
    value: 'organisation',
    title: 'My organisation',
    description: 'Test your team or candidates. You become its owner.',
  },
];

// The email, account type and any referral code are kept for the next step (Complete
// profile), which creates the account. An invitation link sends ?email=: the invited email is
// fixed (only that account can accept) and the account is an individual one. Get started sends
// ?account=organisation to open on the organisation option.
export const SignUp = () => {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const referralCode = params.get('ref')?.trim() || undefined;
  const invitedEmail = params.get('email')?.trim() || undefined;
  const invitationToken = (invitedEmail && params.get('invitation')?.trim()) || undefined;
  // back to the invitation once signed up
  const location = useLocation();
  const accountType: AccountType =
    !invitedEmail && params.get('account') === 'organisation' ? 'organisation' : 'individual';

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<SignUpValues>({
    resolver: zodResolver(signUpSchema),
    defaultValues: { email: invitedEmail ?? '', accountType },
  });

  const submit = handleSubmit((values) => {
    rememberPendingEmail(values.email, {
      accountType: values.accountType,
      referralCode,
      invitationToken,
    });
    navigate(AUTH_PATHS.completeProfile, { state: location.state });
  });

  return (
    <SplitAuthLayout>
      <AuthTitle>Create your free account</AuthTitle>

      <form onSubmit={submit} noValidate className="mt-10 flex flex-col gap-8">
        <fieldset className={`flex flex-col gap-3 ${invitedEmail ? 'hidden' : ''}`}>
          <legend className="mb-3 text-sm font-medium text-slate-800">
            Who is this account for?
          </legend>
          {ACCOUNT_TYPES.map(({ value, title, description }) => (
            <label
              key={value}
              className="flex cursor-pointer items-center gap-4 rounded-xl border border-slate-200 p-4 transition-colors hover:border-indigo-300 has-[:checked]:border-indigo-600 has-[:checked]:bg-indigo-50 has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-indigo-600"
            >
              <input type="radio" value={value} className="sr-only" {...register('accountType')} />
              <span className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-slate-700">
                {value === 'organisation' ? (
                  <LuBuilding2 size={20} aria-hidden="true" />
                ) : (
                  <LuUser size={20} aria-hidden="true" />
                )}
              </span>
              <span className="flex flex-col">
                <span className="text-[15px] font-semibold text-slate-900">{title}</span>
                <span className="text-sm text-slate-600">{description}</span>
              </span>
            </label>
          ))}
        </fieldset>
        <TextField
          label="Email"
          type="email"
          autoComplete="email"
          placeholder="Enter your email"
          error={errors.email?.message}
          readOnly={invitedEmail !== undefined}
          hint={invitedEmail ? 'Your invitation is for this email.' : undefined}
          {...register('email')}
        />
        <Button type="submit" isLoading={isSubmitting}>
          Continue with email
        </Button>
      </form>

      <div className="mt-10">
        <DashedLink to={AUTH_PATHS.signIn}>Log in to an existing account</DashedLink>
      </div>
    </SplitAuthLayout>
  );
};
